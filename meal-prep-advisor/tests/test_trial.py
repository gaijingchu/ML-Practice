import csv
import io
import json
from itertools import product

import pytest
from test_app import LUNA, PLAN, RECIPE, SETTINGS, SHOPPING, TERRA
from test_app import client as client  # noqa: PLC0414 - expose the shared pytest fixture

from app import main
from app.agent import DEEPSEEK_SEARCH_MODEL


def research_rows():
    result = main.app.test_cli_runner().invoke(args=["export-trial-csv"])
    assert result.exit_code == 0, result.exception
    return list(csv.DictReader(io.StringIO(result.output)))


def test_trial_draws_and_saved_assignment(client, monkeypatch):
    client.post("/api/settings", json=SETTINGS)
    combinations = [
        *product((LUNA, TERRA), ("deepseek", "codex")),
        (DEEPSEEK_SEARCH_MODEL, "deepseek"),
    ]
    sequence = [combinations[0], *combinations, *combinations]
    draws = iter(sequence)

    def draw(options):
        assert sorted(options) == sorted(combinations)
        return next(draws)

    monkeypatch.setattr(main.secrets, "choice", draw)
    for i, (model, harness) in enumerate(sequence):
        live = i >= len(combinations) + 1
        sid = client.post(
            "/api/recommend",
            data=dict(
                PLAN,
                trial_mode="true",
                model="ignored",
                harness="ignored",
                lookup_method="webpage",
                live_prices=str(live).lower(),
                n_recipes="2",
            ),
        ).json["id"]
        path = f"/api/sessions/{sid}"
        for index in (0, 1):
            chosen = client.post(path + "/choose", json={"index": index})
            assert chosen.json["chosen"] == index
            private = client.seen["shopping_request"]
            assert (private["model"], private["harness"]) == (model, harness)
            assert private["lookup_method"] == ("curl" if live else "estimated")

        for response in (
            chosen,
            client.get(path + "?trial_mode=false"),
            client.post(path, json={"tastiness": 4}),
            client.post(
                path + "/receipt", data={"receipt": (io.BytesIO(b"x"), "x.jpg")}
            ),
        ):
            req = response.json["request"]
            assert req["trial_mode"] is True
            assert set(req).isdisjoint((*main.ASSIGNMENT_FIELDS, "trial_id"))

    manual = client.post("/api/recommend", data=PLAN).json["id"]
    client.post(f"/api/sessions/{manual}/choose", json={"index": 0})
    public = list(csv.DictReader(io.StringIO(client.get("/api/export.csv").text)))
    assert len(public) == len(sequence) + 1
    for row in public[:-1]:
        assert row["trial_mode"] == "True"
        assert all(row[f] == "" for f in main.ASSIGNMENT_FIELDS)
    assert public[-1]["trial_mode"] == "False" and public[-1]["model"] == LUNA
    def method(model, harness):
        if model == DEEPSEEK_SEARCH_MODEL:
            return "DeepSeek Search"
        return f"Meal Prep Advisor with {harness} and {model}"

    baselines = client.get("/api/export_baselines.tsv").text
    cells = list(csv.reader(io.StringIO(baselines), delimiter="\t"))
    assert all(len(row) == 16 for row in cells)
    assert [row[3] for row in cells] == [
        method(model, harness) for model, harness in [*sequence, (LUNA, "deepseek")]
    ]
    rows = research_rows()
    assert [(r["model"], r["harness"]) for r in rows] == sequence
    assert [r["session_id"] for r in rows] == [r["session_id"] for r in public[:-1]]
    assert all(
        r["generation_status"] == "succeeded"
        and r["tastiness"] == "4"
        and r["user_id"] == SETTINGS["user_id"]
        for r in rows
    )


def test_trial_failures_interruptions_and_abandoned_plans(client, monkeypatch, caplog):
    client.post("/api/settings", json=SETTINGS)
    form = {k: v for k, v in PLAN.items() if k not in main.ASSIGNMENT_FIELDS}
    form["trial_mode"] = "true"
    attempts = iter(["interrupt", "fail", "succeed", "succeed"])

    class Interrupted(BaseException):
        pass

    def recommend(settings, req, photos):
        # A second connection sees the assignment before the first model call.
        with main.db() as con:
            row = con.execute(
                "SELECT * FROM sessions ORDER BY id DESC LIMIT 1"
            ).fetchone()
        assert row["generation_status"] == "started"
        assert json.loads(row["request"]) == req
        outcome = next(attempts)
        if outcome == "interrupt":
            raise Interrupted()
        if outcome == "fail":
            raise RuntimeError("private recipe error on " + req["model"])
        return [RECIPE]

    monkeypatch.setattr(main.MealAgent, "recommend", recommend)
    with pytest.raises(Interrupted):
        client.post("/api/recommend", data=form)
    failed = client.post("/api/recommend", data=form)
    assert failed.status_code == 500
    assert failed.json == {"error": "Unable to complete this request."}
    assert "private recipe error" in caplog.text
    assert client.get("/api/sessions").json == []
    for r in research_rows():
        path = "/api/sessions/" + r["session_id"]
        assert client.get(path).status_code == 404
        assert client.post(path + "/choose", json={"index": 0}).status_code == 404
        assert client.post(path, json={"tastiness": 4}).status_code == 404

    abandoned = client.post("/api/recommend", data=form).json["id"]
    sid = client.post("/api/recommend", data=form).json["id"]
    path = f"/api/sessions/{sid}/choose"

    def fail_shopping(settings, recipe, req):
        raise RuntimeError("private shopping error on " + req["harness"])

    with monkeypatch.context() as patch:
        patch.setattr(main.MealAgent, "shopping_list", fail_shopping)
        failure = client.post(path, json={"index": 0, "trial_mode": False})
    assert failure.status_code == 500 and failure.json == failed.json
    assert "private shopping error" in caplog.text
    assert client.post(path, json={"index": 0}).json["shopping"] == SHOPPING
    rows = research_rows()
    assert [r["generation_status"] for r in rows] == [
        "started",
        "failed",
        "succeeded",
        "succeeded",
    ]
    assert rows[2]["session_id"] == str(abandoned) and rows[3]["session_id"] == str(sid)
    assert all(
        r["recipe"] == r["decision_seconds"] == r["chosen_at"] == "" for r in rows[:3]
    )
    assert rows[3]["recipe"] == RECIPE["name"] and rows[3]["decision_seconds"]
    assert [s["id"] for s in client.get("/api/sessions").json] == [sid, abandoned]
