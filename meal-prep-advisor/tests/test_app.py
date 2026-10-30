import io
from datetime import datetime
from pathlib import Path

import pytest

from app import agent, main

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


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "app.db")
    monkeypatch.setattr(main, "DATA", tmp_path)
    monkeypatch.setattr(main, "UPLOADS", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()
    seen = {}

    def recommend(settings, req, photos, n, live):
        seen["live"] = live
        seen["photos"] = photos
        return [RECIPE] * n

    monkeypatch.setattr(main.MealAgent, "recommend", recommend)
    monkeypatch.setattr(main.MealAgent, "shopping_list", lambda s, r, live: SHOPPING)
    with main.db() as con:
        con.executescript(main.SCHEMA)
    main.app.testing = True
    client = main.app.test_client()
    client.seen = seen
    return client


def test_full_session_exports_csv(client):
    assert client.post("/api/settings", json=SETTINGS).json == SETTINGS
    req = {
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
    assert client.get("/api/export.csv").status_code == 200
    assert client.get("/api/export_baselines.tsv").status_code == 200


def test_reset_deletes_all_data(client):
    client.post("/api/settings", json=SETTINGS)
    client.post(
        "/api/recommend",
        data={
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
    assert cells[:4] == ["User 1", "koala", "spicy tofu", "Meal Prep Advisor"]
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

    def ask(prompt, photos):
        seen["prompt"] = prompt
        return {"recipes": [RECIPE]}

    monkeypatch.setattr(main.MealAgent, "ask", ask)
    settings = dict(SETTINGS, budget_min="", time_max="")
    req = {"craving": "tofu", "have": "", "experience": ""}
    main.MealAgent.recommend(settings, req, [], 1, False)
    prompt = seen["prompt"]
    assert "once every 7 days" in prompt and "exactly 5 portions" in prompt
    assert "Budget per prep: up to $40" in prompt
    assert "Cooking time per prep: at least 30 min" in prompt
    assert "Do not browse" in prompt


def test_each_run_gets_its_own_folder(tmp_path, monkeypatch):
    """The agent only sees this run's photos, and the folder is gone afterwards."""
    monkeypatch.setattr(agent, "WORKSPACE", tmp_path)
    photo = tmp_path / "fridge.jpg"
    photo.write_bytes(b"jpeg")
    seen = {}

    class FakeHarness:
        def run(self, prompt):
            run = next(tmp_path.glob("run_*"))
            seen["files"] = sorted(f.name for f in run.iterdir())
            seen["prompt"] = prompt
            (run / "out.json").write_text('{"ok": true}')

    monkeypatch.setattr(main.MealAgent, "harness", None)
    monkeypatch.setattr(agent, "DeepSeekHarness", lambda **kwargs: FakeHarness())
    (tmp_path / "run_stale").mkdir()
    assert main.MealAgent.ask("Hi", [str(photo)]) == {"ok": True}
    assert seen["files"] == ["photo_0.jpg"]
    assert "photo_0.jpg" in seen["prompt"] and "Work only inside" in seen["prompt"]
    assert list(tmp_path.glob("run_*")) == []
