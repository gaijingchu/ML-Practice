import csv
import io
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import agent, main
from app.prices import check_prices, observed_pages

SETTINGS = {
    "name": "User 1",
    "user_id": "koala",
    "frequency_days": 7,
    "n_meals": 5,
    "budget_min": 20,
    "budget_max": 40,
    "time_min": 30,
    "time_max": 90,
    "diet": "vegetarian",
    "zip": "15213",
}
RECIPE = {
    "name": "Tofu bowls",
    "summary": "Soy glazed tofu with rice",
    "portions": 5,
    "ingredients_to_buy": [],
    "steps": ["Cook"],
    "cook_time_min": 40,
    "shop_time_min": 30,
    "cost_usd": 25.0,
    "nutrition_per_meal": {
        "calories": 500,
        "protein_g": 30,
        "carbs_g": 60,
        "fat_g": 15,
    },
    "diet_fit": "vegetarian",
}
SHOPPING = {"stores": [], "total_usd": 24.5, "route_note": "Aldi only"}
LUNA = "openai/gpt-6-luna"
TERRA = "openai/gpt-6.1-terra"
PLAN = {
    "model": LUNA,
    "harness": "deepseek",
    "n_recipes": "1",
    "live_prices": "false",
    "craving": "tofu",
    "have": "",
    "experience": "",
    "stages": '["shop"]',
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "app.db")
    monkeypatch.setattr(main, "DATA", tmp_path)
    monkeypatch.setattr(main, "UPLOADS", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    seen = {}

    def recommend(settings, req, photos):
        seen["live"] = req["live_prices"]
        seen["photos"] = photos
        return [RECIPE] * req["n_recipes"]

    def shopping(settings, recipe, req):
        seen["shopping_request"] = req
        return SHOPPING

    monkeypatch.setattr(main.MealAgent, "recommend", recommend)
    monkeypatch.setattr(main.MealAgent, "shopping_list", shopping)
    with main.db() as con:
        con.executescript(main.SCHEMA)
    main.app.testing = True
    client = main.app.test_client()
    client.seen = seen
    return client


def test_full_session_exports_csv(client):
    assert client.post("/api/settings", json=SETTINGS).json == SETTINGS
    req = {
        "model": LUNA,
        "craving": "tofu",
        "have": "",
        "experience": "beginner",
        "n_recipes": "2",
        "live_prices": "false",
        "stages": '["shop", "cook", "rate"]',
    }
    req["photos"] = (io.BytesIO(b"jpegbytes"), "fridge.jpg")
    res = client.post("/api/recommend", data=req).json
    assert len(res["recipes"]) == 2
    sid = res["id"]
    assert client.seen["live"] is False
    assert client.seen["photos"][0].endswith("_0.jpg")
    assert (
        client.post(f"/api/sessions/{sid}/choose", json={"index": 1}).json["chosen"]
        == 1
    )
    client.post(
        f"/api/sessions/{sid}",
        json={
            "shop_start": "2026-10-27T10:00:00Z",
            "shop_stop": "2026-10-27T10:45:30Z",
            "tastiness": 4,
        },
    )
    rows = client.get("/api/export.csv").text.strip().splitlines()
    assert len(rows) == 2
    assert "Tofu bowls" in rows[1] and ",45.5," in rows[1]
    assert ",uploads/pantry_" in rows[1]


def test_skipping_shop_skips_shopping_list(client, monkeypatch):
    def no_shopping(*args):
        raise AssertionError("shopping list built although shop is skipped")

    monkeypatch.setattr(main.MealAgent, "shopping_list", no_shopping)
    client.post("/api/settings", json=SETTINGS)
    sid = client.post(
        "/api/recommend",
        data={
            "model": LUNA,
            "craving": "tofu",
            "have": "",
            "experience": "",
            "n_recipes": "1",
            "live_prices": "false",
            "stages": '["rate"]',
        },
    ).json["id"]
    res = client.post(f"/api/sessions/{sid}/choose", json={"index": 0}).json
    assert res["shopping"] is None and res["request"]["stages"] == ["rate"]
    assert res["shopping_generation_seconds"] is None
    assert res["shopping_max_output_tokens"] is None
    assert client.get("/api/export.csv").status_code == 200
    assert client.get("/api/export_baselines.tsv").status_code == 200


def test_reset_deletes_all_data(client):
    client.post("/api/settings", json=SETTINGS)
    client.post(
        "/api/recommend",
        data={
            "model": LUNA,
            "craving": "tofu",
            "have": "",
            "experience": "beginner",
            "n_recipes": "1",
            "live_prices": "false",
            "stages": '["shop", "cook", "rate"]',
            "photos": (io.BytesIO(b"jpeg"), "fridge.jpg"),
        },
    )
    assert client.post("/api/reset", json={}).status_code == 200
    assert client.get("/api/settings").json == {}
    assert client.get("/api/sessions").json == []
    assert list(main.UPLOADS.iterdir()) == []


def test_baselines_rows_match_main_sheet(client, monkeypatch):
    client.post("/api/settings", json=SETTINGS)
    # Suggest clicked, recipes saved, Cook this clicked.
    times = iter(
        [datetime(2026, 10, 29, 12, 0, 0), datetime(2026, 10, 29, 12, 1, 0),
         datetime(2026, 10, 29, 12, 2, 5)]
    )  # fmt: skip

    class Clock:
        @staticmethod
        def now():
            return next(times)

        fromisoformat = datetime.fromisoformat

    monkeypatch.setattr(main, "datetime", Clock)
    sid = client.post(
        "/api/recommend",
        data={
            "model": LUNA,
            "craving": "spicy\ttofu",
            "have": "",
            "experience": "",
            "n_recipes": "1",
            "live_prices": "false",
            "stages": '["shop", "cook", "rate"]',
        },
    ).json["id"]
    client.post(f"/api/sessions/{sid}/choose", json={"index": 0})
    client.post(f"/api/sessions/{sid}", json={"tastiness": 4, "diet_violation": 0})
    rows = client.get("/api/export_baselines.tsv").text.splitlines()
    cells = rows[0].split("\t")
    assert len(rows) == 1 and len(cells) == 16
    assert cells[:4] == [
        "User 1",
        "koala",
        "spicy tofu",
        f"Meal Prep Advisor with deepseek and {LUNA}",
    ]
    assert cells[4].startswith("Tofu bowls. Soy glazed tofu with rice")
    assert cells[5:12] == ["2:05", "", "", "", "4", "", "0"]


def test_errors_reach_the_page(client):
    client.post("/api/settings", json=SETTINGS)
    req = {
        "craving": "",
        "have": "",
        "experience": "",
        "n_recipes": "9",
        "live_prices": "true",
        "stages": '["shop", "cook", "rate"]',
    }
    res = client.post("/api/recommend", data=req)
    assert res.status_code == 500
    assert "between 1 and 5" in res.json["error"]
    assert client.get("/api/nope").status_code == 404


def test_photo_uploads_in_same_second_stay_distinct(client, monkeypatch):
    class FixedTime:
        @staticmethod
        def now():
            return datetime(2026, 10, 27, 12, 0, 0)

    monkeypatch.setattr(main, "datetime", FixedTime)
    client.post("/api/settings", json=SETTINGS)
    paths = []
    for content in [b"first photo", b"second photo"]:
        response = client.post(
            "/api/recommend",
            data={
                "model": LUNA,
                "craving": "tofu",
                "have": "",
                "experience": "beginner",
                "n_recipes": "1",
                "live_prices": "false",
                "stages": '["shop", "cook", "rate"]',
                "photos": (io.BytesIO(content), "fridge.jpg"),
            },
        )
        assert response.status_code == 200
        paths.append(Path(client.seen["photos"][0]))
    assert paths[0] != paths[1]
    assert [path.read_bytes() for path in paths] == [b"first photo", b"second photo"]


def test_prompt_states_settings(monkeypatch):
    seen = {}

    def ask(prompt, photos, req):
        seen["prompt"] = prompt
        return {"recipes": [RECIPE]}

    monkeypatch.setattr(main.MealAgent, "ask", ask)
    settings = dict(SETTINGS, budget_min="", time_max="")
    req = dict(PLAN, n_recipes=1, lookup_method="estimated")
    main.MealAgent.recommend(settings, req, [])
    prompt = seen["prompt"]
    assert "once every 7 days" in prompt and "exactly 5 portions" in prompt
    assert "Budget per prep: up to $40" in prompt
    assert "Cooking time per prep: at least 30 min" in prompt
    assert "Do not browse" in prompt


@pytest.mark.parametrize("trial", [False, True])
def test_each_run_gets_its_own_folder(tmp_path, monkeypatch, trial):
    """The agent only sees this run's photos, and the folder is gone afterwards."""
    monkeypatch.setenv("OPENROUTER_KEY", "dummy-key")
    photo = tmp_path / "fridge.jpg"
    photo.write_bytes(b"jpeg")
    seen = {}

    class FakeHarness:
        def __init__(self, **kwargs):
            seen.update(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def run(self, prompt):
            run = Path(seen["cwd"])
            seen["files"] = sorted(f.name for f in run.iterdir())
            seen["prompt"] = prompt
            (run / "out.json").write_text(json.dumps(output))
            return SimpleNamespace(finish_reason="stop")

    monkeypatch.setattr(agent, "DeepSeekHarness", FakeHarness)
    output = {"ok": True}
    req = dict(PLAN, lookup_method="estimated")
    if trial:
        req["trial_id"] = "test"
    assert main.MealAgent.ask("Hi", [str(photo)], req) == output
    assert ("blinded trial" in seen["prompt"]) == trial
    assert seen["files"] == ["photo_0.jpg"]
    assert "photo_0.jpg" in seen["prompt"] and "Work only inside" in seen["prompt"]
    assert not Path(seen["cwd"]).exists() and not Path(seen["dsh_home"]).exists()
    assert seen["model"] == LUNA and seen["reasoning_effort"] == "medium"
    assert seen["max_tokens"] == main.MAX_OUTPUT_TOKENS
    if trial:
        output = {"route_note": "Made with DeepSeek Harness"}
        with pytest.raises(ValueError, match="mentioned a trial model or harness"):
            main.MealAgent.ask("Plan shopping", [], req)


def test_experiment_settings_timings_and_legacy_export(client, monkeypatch):
    client.post("/api/settings", json=SETTINGS)
    ticks = iter([10, 12.5, 14, 15, 16, 20.25, 23, 25])
    monkeypatch.setattr(main, "monotonic", lambda: next(ticks))
    first = client.post(
        "/api/recommend",
        data=dict(PLAN, model=TERRA, harness="codex", live_prices="true"),
    ).json["id"]
    second = client.post("/api/recommend", data=PLAN).json["id"]
    saved = client.post(
        f"/api/sessions/{first}/choose",
        json={"index": 0, "model": LUNA, "harness": "deepseek"},
    ).json
    assert client.seen["shopping_request"] == saved["request"]
    assert saved["request"]["lookup_method"] == "webpage"
    assert saved["recipe_generation_seconds"] == 2.5
    assert saved["shopping_generation_seconds"] == 4.25
    assert saved["recipe_max_output_tokens"] == main.MAX_OUTPUT_TOKENS
    assert saved["shopping_max_output_tokens"] == main.MAX_OUTPUT_TOKENS
    client.post(f"/api/sessions/{second}/choose", json={"index": 0})
    with main.db() as con:
        old_req = dict(saved["request"])
        for key in ["model", "harness", "lookup_method"]:
            del old_req[key]
        con.execute(
            "UPDATE sessions SET request=?, recipe_generation_seconds=NULL,"
            " shopping_generation_seconds=NULL, recipe_max_output_tokens=NULL,"
            " shopping_max_output_tokens=NULL WHERE id=?",
            [json.dumps(old_req), second],
        )
    old = client.get(f"/api/sessions/{second}").json["request"]
    assert old["model"] == agent.BASELINE_MODEL and old["lookup_method"] == "curl"
    baselines = client.get("/api/export_baselines.tsv").text
    assert [row[3] for row in csv.reader(io.StringIO(baselines), delimiter="\t")] == [
        f"Meal Prep Advisor with codex and {TERRA}",
        f"Meal Prep Advisor with deepseek and {agent.BASELINE_MODEL}",
    ]
    rows = list(csv.DictReader(io.StringIO(client.get("/api/export.csv").text)))
    assert [r["model"] for r in rows] == [TERRA, agent.BASELINE_MODEL]
    assert [r["harness"] for r in rows] == ["codex", "deepseek"]
    assert rows[0]["recipe_max_output_tokens"] == str(main.MAX_OUTPUT_TOKENS)
    assert rows[0]["shopping_max_output_tokens"] == str(main.MAX_OUTPUT_TOKENS)
    assert (
        rows[1]["recipe_max_output_tokens"]
        == rows[1]["shopping_max_output_tokens"]
        == ""
    )
    assert [r["recipe_generation_seconds"] for r in rows] == ["2.5", ""]
    assert [r["shopping_generation_seconds"] for r in rows] == ["4.25", ""]


@pytest.mark.parametrize(
    "overrides",
    [
        {"model": ""},
        {"model": agent.BASELINE_MODEL},
        {"harness": "other"},
        {"lookup_method": "webpage"},
        {"live_prices": "true", "lookup_method": "webpage"},
    ],
)
def test_reject_invalid_configuration(client, overrides):
    assert client.post("/api/recommend", data={**PLAN, **overrides}).status_code == 400
    assert client.get("/api/sessions").json == []


def test_missing_key_and_price_provenance(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENROUTER_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENROUTER_KEY"):
        agent.MealAgent.ask("test", [], PLAN)
    item = {
        "store": "ALDI",
        "price_source": "scraped",
        "price_evidence": "12 oz · $2.99",
        "store_context": "Oakland",
        "package_size": "12 oz",
        "source_url": "https://www.aldi.us/product/oats",
    }
    (tmp_path / "lookup-1.url").write_text(item["source_url"])
    (tmp_path / "lookup-1.html").write_text(
        "Pickup in Oakland. Oats 12 oz. Price $2.99"
    )
    for method, url, expected in [
        ("curl", item["source_url"], "scraped"),
        ("webpage", item["source_url"], "estimated"),
        ("curl", "https://aldi.us.example.com/product/oats", "estimated"),
        ("webpage", None, "estimated"),
        ("estimated", item["source_url"], "estimated"),
    ]:
        checked = dict(item, source_url=url)
        check_prices([checked], observed_pages(tmp_path, method))
        assert checked["price_source"] == expected
        assert checked["source_url"] == (url if expected == "scraped" else None)
    for change in [
        {"price_evidence": "12 oz · $12.99"},
        {"package_size": "24 oz"},
        {"store_context": "Downtown"},
    ]:
        checked = {**item, **change}
        check_prices([checked], observed_pages(tmp_path, "curl"))
        assert checked["price_source"] == "estimated"


@pytest.mark.parametrize(
    ("provider_message", "shown"),
    [
        ("No endpoints found", "currently has no available endpoint"),
        (
            "Incomplete response returned, reason: max_output_tokens",
            f"{main.MAX_OUTPUT_TOKENS:,}-token output limit",
        ),
    ],
)
def test_codex_failure_keeps_request_and_error(
    monkeypatch, tmp_path, provider_message, shown
):
    monkeypatch.setenv("OPENROUTER_KEY", "local-test")
    calls = []

    def unavailable(cmd, *, cwd, input, env, **kwargs):
        calls.append(cmd)
        assert Path(cwd, "photo_0.jpg").read_bytes() == b"synthetic"
        assert "photo_0.jpg" in input
        assert "mcp_servers.store_browser.enabled=true" in cmd
        return SimpleNamespace(
            returncode=1,
            stdout=json.dumps(
                {"type": "turn.failed", "error": {"message": provider_message}}
            ),
            stderr="",
        )

    monkeypatch.setattr(agent.subprocess, "run", unavailable)
    photo = tmp_path / "pantry.jpg"
    photo.write_bytes(b"synthetic")
    with pytest.raises(RuntimeError, match=shown):
        agent.MealAgent.ask(
            "Plan",
            [str(photo)],
            dict(PLAN, model=TERRA, harness="codex", lookup_method="webpage"),
        )
    assert len(calls) == 1 and calls[0][calls[0].index("--model") + 1] == TERRA
