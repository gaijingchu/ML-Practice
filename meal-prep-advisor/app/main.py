import csv
import io
import json
import sqlite3
import uuid
from datetime import datetime

from flask import Flask, Response, abort, request, send_from_directory
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename

from app.agent import DATA, ROOT, MealAgent

DB_PATH = DATA / "app.db"
UPLOADS = DATA / "uploads"
SETTINGS_FIELDS = [
    "name",
    "user_id",
    "frequency_days",
    "n_meals",
    "budget_min",
    "budget_max",
    "time_min",
    "time_max",
    "diet",
    "zip",
]
# Fields the page may set directly on a session.
SESSION_FIELDS = [
    "shop_start",
    "shop_stop",
    "cook_start",
    "cook_stop",
    "receipt_total",
    "complexity",
    "tastiness",
    "diet_violation",
]
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK (id = 1),
                                     data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    settings TEXT NOT NULL,
    request TEXT NOT NULL,
    recipes TEXT NOT NULL,
    chosen INTEGER,
    shopping TEXT,
    receipt_path TEXT,
    suggested_at TEXT,
    chosen_at TEXT,
    {", ".join(f"{f} TEXT" for f in SESSION_FIELDS)}
);
"""

app = Flask(__name__, static_folder=None)


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def load_settings(con: sqlite3.Connection) -> dict:
    row = con.execute("SELECT data FROM settings WHERE id = 1").fetchone()
    assert row is not None, "save settings before generating a plan"
    return json.loads(row["data"])


@app.errorhandler(Exception)
def show_error(e: Exception):
    if isinstance(e, HTTPException):
        return e
    # Still logged with the traceback, but the page also gets the message.
    app.logger.exception(e)
    return {"error": f"{type(e).__name__}: {e}"}, 500


@app.get("/")
def index():
    return send_from_directory(ROOT / "static", "index.html")


@app.route("/api/settings", methods=["GET", "POST"])
def settings():
    with db() as con:
        if request.method == "POST":
            data = {f: request.json[f] for f in SETTINGS_FIELDS}
            con.execute(
                "INSERT OR REPLACE INTO settings VALUES (1, ?)", [json.dumps(data)]
            )
        row = con.execute("SELECT data FROM settings WHERE id = 1").fetchone()
    return json.loads(row["data"]) if row else {}


@app.post("/api/recommend")
def recommend():
    # Time-to-decision runs from clicking Suggest to clicking Cook this.
    suggested_at = datetime.now().isoformat(timespec="seconds")
    req = {f: request.form[f] for f in ["craving", "have", "experience"]}
    req["n_recipes"] = int(request.form["n_recipes"])
    assert 1 <= req["n_recipes"] <= 5, "n_recipes must be between 1 and 5"
    req["live_prices"] = {"true": True, "false": False}[request.form["live_prices"]]
    # Stages after pick the user goes through. Plan and pick always run.
    req["stages"] = json.loads(request.form["stages"])
    assert set(req["stages"]) <= {"shop", "cook", "rate"}, f"bad {req['stages']}"
    # Fridge and cupboard photos, already shrunk to JPEG by the page.
    photos = request.files.getlist("photos")
    stamp = uuid.uuid4().hex
    paths = []
    for i, photo in enumerate(photos):
        path = UPLOADS / f"pantry_{stamp}_{i}.jpg"
        photo.save(path)
        paths.append(path)
    with db() as con:
        user_settings = load_settings(con)
    recipes = MealAgent.recommend(
        user_settings,
        req,
        [str(path) for path in paths],
        req["n_recipes"],
        req["live_prices"],
    )
    req["pantry_photos"] = [str(path.relative_to(DATA)) for path in paths]
    with db() as con:
        cur = con.execute(
            "INSERT INTO sessions"
            " (created_at, suggested_at, settings, request, recipes)"
            " VALUES (?, ?, ?, ?, ?)",
            [
                datetime.now().isoformat(timespec="seconds"),
                suggested_at,
                json.dumps(user_settings),
                json.dumps(req),
                json.dumps(recipes),
            ],
        )
    return {"id": cur.lastrowid, "recipes": recipes}


@app.get("/api/sessions")
def list_sessions():
    with db() as con:
        rows = con.execute(
            "SELECT id, created_at, recipes, chosen FROM sessions ORDER BY id DESC"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "created_at": r["created_at"],
            "name": json.loads(r["recipes"])[r["chosen"]]["name"]
            if r["chosen"] is not None
            else "(no recipe chosen)",
        }
        for r in rows
    ]


@app.get("/api/sessions/<int:sid>")
def get_session(sid: int):
    with db() as con:
        row = con.execute("SELECT * FROM sessions WHERE id = ?", [sid]).fetchone()
    if row is None:
        abort(404)
    row = dict(row)
    for key in ["settings", "request", "recipes", "shopping"]:
        row[key] = json.loads(row[key]) if row[key] else None
    return row


@app.post("/api/sessions/<int:sid>/choose")
def choose(sid: int):
    index = int(request.json["index"])
    chosen_at = datetime.now().isoformat(timespec="seconds")
    with db() as con:
        row = con.execute("SELECT * FROM sessions WHERE id = ?", [sid]).fetchone()
    if row is None:
        abort(404)
    recipes = json.loads(row["recipes"])
    if not 0 <= index < len(recipes):
        abort(400, description="recipe index out of range")
    recipe = recipes[index]
    req = json.loads(row["request"])
    shopping = (
        MealAgent.shopping_list(json.loads(row["settings"]), recipe, req["live_prices"])
        if "shop" in req["stages"]
        else None
    )
    with db() as con:
        con.execute(
            "UPDATE sessions SET chosen = ?, shopping = ?, chosen_at = ? WHERE id = ?",
            [index, json.dumps(shopping), chosen_at, sid],
        )
    return get_session(sid)


@app.post("/api/sessions/<int:sid>")
def update_session(sid: int):
    get_session(sid)
    fields = dict(request.json)
    if not fields:
        abort(400, description="no session fields supplied")
    assert set(fields) <= set(SESSION_FIELDS), f"unknown fields {fields}"
    with db() as con:
        con.execute(
            f"UPDATE sessions SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
            [*fields.values(), sid],
        )
    return get_session(sid)


@app.post("/api/sessions/<int:sid>/receipt")
def upload_receipt(sid: int):
    get_session(sid)
    file = request.files["receipt"]
    path = UPLOADS / f"session{sid}_{uuid.uuid4().hex}_{secure_filename(file.filename)}"
    file.save(path)
    with db() as con:
        con.execute(
            "UPDATE sessions SET receipt_path = ? WHERE id = ?",
            [str(path.relative_to(DATA)), sid],
        )
    return get_session(sid)


@app.post("/api/reset")
def reset():
    with db() as con:
        con.execute("DELETE FROM sessions")
        con.execute("DELETE FROM settings")
    for path in UPLOADS.iterdir():
        path.unlink()
    return {}


@app.get("/api/export.csv")
def export_csv():
    with db() as con:
        rows = con.execute("SELECT * FROM sessions ORDER BY id").fetchall()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        ["session_id", "created_at", *SETTINGS_FIELDS, "craving", "have",
         "experience", "pantry_photos", "n_recipes", "live_prices", "recipe",
         "portions", "est_cook_min", "est_shop_min", "est_cost_usd",
         "shopping_list_total_usd",
         "shop_min", "cook_min", "receipt_total", "receipt_path", "complexity",
         "tastiness", "diet_violation", "stages", "recipe_json"]
    )  # fmt: skip
    for r in rows:
        if r["chosen"] is None:
            continue
        s, req = json.loads(r["settings"]), json.loads(r["request"])
        recipe = json.loads(r["recipes"])[r["chosen"]]
        shopping = json.loads(r["shopping"])
        writer.writerow(
            [r["id"], r["created_at"], *[s[f] for f in SETTINGS_FIELDS],
             req["craving"], req["have"], req["experience"],
             ";".join(req["pantry_photos"]), req["n_recipes"],
             req["live_prices"], recipe["name"], recipe["portions"],
             recipe["cook_time_min"], recipe["shop_time_min"],
             recipe["cost_usd"], shopping["total_usd"] if shopping else None,
             minutes(r["shop_start"], r["shop_stop"]),
             minutes(r["cook_start"], r["cook_stop"]), r["receipt_total"],
             r["receipt_path"], r["complexity"], r["tastiness"],
             r["diet_violation"], ";".join(req["stages"]), json.dumps(recipe)]
        )  # fmt: skip
    return Response(out.getvalue(), mimetype="text/csv")


@app.get("/api/export_baselines.tsv")
def export_baselines():
    """Rows for the Main sheet of context/Baselines.xlsx, ready to paste.

    Columns A to L follow the sheet. Shopping time, prep time, price and
    nutritional value are left blank and filled post hoc like for the baselines.
    Extra columns M to P are session_id, measured shop_min and cook_min and
    receipt_total.
    """
    with db() as con:
        rows = con.execute(
            "SELECT * FROM sessions WHERE chosen IS NOT NULL ORDER BY id"
        ).fetchall()
    out = io.StringIO()
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    for r in rows:
        s, req = json.loads(r["settings"]), json.loads(r["request"])
        recipe = json.loads(r["recipes"])[r["chosen"]]
        food = (
            f"{recipe['name']}. {recipe['summary']} Portions: {recipe['portions']}."
            " Ingredients to buy: "
            + "; ".join(f"{i['item']} ({i['quantity']})"
                        for i in recipe["ingredients_to_buy"])
            + ". Steps: "
            + " ".join(f"{n}. {step}" for n, step in enumerate(recipe["steps"], 1))
        )  # fmt: skip
        decision = datetime.fromisoformat(r["chosen_at"]) - datetime.fromisoformat(
            r["suggested_at"]
        )
        mins, secs = divmod(int(decision.total_seconds()), 60)
        writer.writerow(
            [s["name"], s["user_id"], " ".join(req["craving"].split()),
             "Meal Prep Advisor", " ".join(food.split()),
             # M:SS, which the sheet reads as h:mm like the baseline rows.
             f"{mins}:{secs:02d}", "", "", "", r["tastiness"], "",
             r["diet_violation"], r["id"],
             minutes(r["shop_start"], r["shop_stop"]),
             minutes(r["cook_start"], r["cook_stop"]), r["receipt_total"]]
        )  # fmt: skip
    return Response(out.getvalue(), mimetype="text/tab-separated-values")


def minutes(start: str | None, stop: str | None) -> float | None:
    if start is None or stop is None:
        return None
    delta = datetime.fromisoformat(stop) - datetime.fromisoformat(start)
    return round(delta.total_seconds() / 60, 1)


UPLOADS.mkdir(parents=True, exist_ok=True)
with db() as _con:
    _con.executescript(SCHEMA)
    # Columns added after a database was first created.
    _have = {c["name"] for c in _con.execute("PRAGMA table_info(sessions)")}
    for _col in ["suggested_at", "chosen_at", *SESSION_FIELDS]:
        if _col not in _have:
            _con.execute(f"ALTER TABLE sessions ADD COLUMN {_col} TEXT")
