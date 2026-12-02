import csv
import io
import json
import secrets
import sqlite3
import sys
import uuid
from datetime import datetime
from itertools import product
from time import monotonic

from flask import Flask, Response, abort, g, request, send_from_directory
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename

from app.agent import (
    BASELINE_MODEL,
    DATA,
    DEEPSEEK_SEARCH_MODEL,
    GPT_MODELS,
    ROOT,
    MealAgent,
)
from app.openrouter import MAX_OUTPUT_TOKENS

DB_PATH = DATA / "app.db"
UPLOADS = DATA / "uploads"
HARNESSES = ("deepseek", "codex")
# The GPT model/harness configurations under test, plus the naive DeepSeek
# baseline arm, drawn uniformly by the blinded trial.
TRIAL_COMBINATIONS = (
    *product(GPT_MODELS, HARNESSES),
    (DEEPSEEK_SEARCH_MODEL, "deepseek"),
)
ASSIGNMENT_FIELDS = ("model", "harness", "lookup_method")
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
    generation_status TEXT NOT NULL DEFAULT 'succeeded',
    chosen INTEGER,
    shopping TEXT,
    receipt_path TEXT,
    suggested_at TEXT,
    chosen_at TEXT,
    recipe_generation_seconds REAL,
    shopping_generation_seconds REAL,
    recipe_max_output_tokens INTEGER,
    shopping_max_output_tokens INTEGER,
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


def saved_request(raw: str) -> dict:
    req = json.loads(raw)
    if "model" not in req:
        req.update(
            model=BASELINE_MODEL,
            harness="deepseek",
            lookup_method="curl" if req.get("live_prices") else "estimated",
        )
    return req


@app.errorhandler(Exception)
def show_error(e: Exception):
    if g.get("blinded"):
        app.logger.exception(e)
        return {"error": "Unable to complete this request."}, (
            e.code if isinstance(e, HTTPException) else 500
        )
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
    mode = request.form.get("trial_mode", "false")
    if mode not in ("true", "false"):
        return {"error": "trial_mode must be true or false."}, 400
    g.blinded = mode == "true"
    if not g.blinded:
        req["model"] = request.form.get("model")
        req["harness"] = request.form.get("harness", "deepseek")
        if req["model"] not in GPT_MODELS:
            return {"error": "Choose GPT-6 Luna or GPT-6.1 Terra for this plan."}, 400
        if req["harness"] not in HARNESSES:
            return {"error": "Choose DeepSeek Harness or Codex."}, 400
        methods = ("estimated",)
        if req["live_prices"]:
            methods = ("webpage", "curl") if req["harness"] == "codex" else ("curl",)
        req["lookup_method"] = request.form.get("lookup_method", methods[0])
        if req["lookup_method"] not in methods:
            return {
                "error": "Invalid price lookup method for the selected harness."
            }, 400
    # Fridge and cupboard photos, already shrunk to JPEG by the page.
    photos = request.files.getlist("photos")
    stamp = uuid.uuid4().hex
    paths = []
    sid = None
    with db() as con:
        user_settings = load_settings(con)
    try:
        for i, photo in enumerate(photos):
            path = UPLOADS / f"pantry_{stamp}_{i}.jpg"
            paths.append(path)
            photo.save(path)
        req["pantry_photos"] = [str(path.relative_to(DATA)) for path in paths]
        if g.blinded:
            req["trial_id"] = stamp
            req["model"], req["harness"] = secrets.choice(TRIAL_COMBINATIONS)
            req["lookup_method"] = "curl" if req["live_prices"] else "estimated"
            with db() as con:
                sid = con.execute(
                    "INSERT INTO sessions (created_at, suggested_at, settings,"
                    " request, recipes, generation_status)"
                    " VALUES (?, ?, ?, ?, '[]', 'started')",
                    [
                        suggested_at,
                        suggested_at,
                        json.dumps(user_settings),
                        json.dumps(req),
                    ],
                ).lastrowid
        start = monotonic()
        recipes = MealAgent.recommend(user_settings, req, [str(p) for p in paths])
        seconds = round(monotonic() - start, 3)
        with db() as con:
            if g.blinded:
                updated = con.execute(
                    "UPDATE sessions SET recipes=?, recipe_generation_seconds=?,"
                    " recipe_max_output_tokens=?, generation_status='succeeded'"
                    " WHERE id=? AND json_extract(request, '$.trial_id')=?",
                    [json.dumps(recipes), seconds, MAX_OUTPUT_TOKENS, sid, stamp],
                )
                if not updated.rowcount:
                    abort(404)
            else:
                sid = con.execute(
                    "INSERT INTO sessions (created_at, suggested_at, settings, request,"
                    " recipes, recipe_generation_seconds, recipe_max_output_tokens)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [
                        datetime.now().isoformat(timespec="seconds"),
                        suggested_at,
                        json.dumps(user_settings),
                        json.dumps(req),
                        json.dumps(recipes),
                        seconds,
                        MAX_OUTPUT_TOKENS,
                    ],
                ).lastrowid
    except Exception:
        if g.blinded and sid is not None:
            with db() as con:
                con.execute(
                    "UPDATE sessions SET generation_status='failed',"
                    " request=json_set(request, '$.pantry_photos', json('[]'))"
                    " WHERE id=? AND json_extract(request, '$.trial_id')=?",
                    [sid, stamp],
                )
        for path in paths:
            path.unlink(missing_ok=True)
        raise
    return {"id": sid, "recipes": recipes}


@app.get("/api/sessions")
def list_sessions():
    with db() as con:
        rows = con.execute(
            "SELECT id, created_at, recipes, chosen FROM sessions"
            " WHERE generation_status='succeeded' ORDER BY id DESC"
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


def load_session(sid: int) -> dict:
    with db() as con:
        row = con.execute(
            "SELECT * FROM sessions WHERE id=? AND generation_status='succeeded'",
            [sid],
        ).fetchone()
    if row is None:
        abort(404)
    row = dict(row)
    row["request"] = saved_request(row["request"])
    g.blinded = "trial_id" in row["request"]
    for key in ["settings", "recipes", "shopping"]:
        row[key] = json.loads(row[key]) if row[key] else None
    return row


@app.get("/api/sessions/<int:sid>")
def get_session(sid: int):
    row = load_session(sid)
    if g.blinded:
        req = row["request"]
        for field in (*ASSIGNMENT_FIELDS, "trial_id"):
            del req[field]
        req["trial_mode"] = True
    return row


@app.post("/api/sessions/<int:sid>/choose")
def choose(sid: int):
    index = int(request.json["index"])
    chosen_at = datetime.now().isoformat(timespec="seconds")
    row = load_session(sid)
    recipes = row["recipes"]
    if not 0 <= index < len(recipes):
        abort(400, description="recipe index out of range")
    recipe = recipes[index]
    req = row["request"]
    shopping = seconds = token_limit = None
    if "shop" in req["stages"]:
        start = monotonic()
        shopping = MealAgent.shopping_list(row["settings"], recipe, req)
        seconds = round(monotonic() - start, 3)
        if req["model"] in GPT_MODELS:
            token_limit = MAX_OUTPUT_TOKENS
    with db() as con:
        updated = con.execute(
            "UPDATE sessions SET chosen = ?, shopping = ?, chosen_at = ?,"
            " shopping_generation_seconds = ?, shopping_max_output_tokens = ?"
            " WHERE id = ? AND json_extract(request, '$.trial_id') IS ?",
            [
                index,
                json.dumps(shopping),
                chosen_at,
                seconds,
                token_limit,
                sid,
                req.get("trial_id"),
            ],
        )
        if not updated.rowcount:
            abort(404)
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


def write_session_csv(out, *, research: bool):
    selection = (
        "json_extract(request, '$.trial_id') IS NOT NULL"
        if research
        else "chosen IS NOT NULL"
    )
    with db() as con:
        rows = con.execute(
            f"SELECT * FROM sessions WHERE {selection} ORDER BY id"
        ).fetchall()
    writer = csv.writer(out)
    writer.writerow(
        ["session_id", "created_at", *SETTINGS_FIELDS, "craving", "have",
         "experience", "pantry_photos", "n_recipes", "live_prices", "recipe",
         "portions", "est_cook_min", "est_shop_min", "est_cost_usd",
         "shopping_list_total_usd",
         "shop_min", "cook_min", "receipt_total", "receipt_path", "complexity",
         "tastiness", "diet_violation", "stages", "recipe_json",
         *ASSIGNMENT_FIELDS, "recipe_generation_seconds",
         "shopping_generation_seconds", "recipe_max_output_tokens",
         "shopping_max_output_tokens", "trial_mode"]
        + (["generation_status", "chosen_at", "decision_seconds"] if research else [])
    )  # fmt: skip
    for r in rows:
        s, req = json.loads(r["settings"]), saved_request(r["request"])
        trial = "trial_id" in req
        recipe = (
            json.loads(r["recipes"])[r["chosen"]] if r["chosen"] is not None else {}
        )
        shopping = json.loads(r["shopping"]) if r["shopping"] else None
        assignment = (
            [req[f] for f in ASSIGNMENT_FIELDS] if research or not trial else [None] * 3
        )
        extra = []
        if research:
            elapsed = None
            if r["chosen_at"]:
                elapsed = (
                    datetime.fromisoformat(r["chosen_at"])
                    - datetime.fromisoformat(r["suggested_at"])
                ).total_seconds()
            extra = [r["generation_status"], r["chosen_at"], elapsed]
        writer.writerow(
            [r["id"], r["created_at"], *[s[f] for f in SETTINGS_FIELDS],
             req["craving"], req["have"], req["experience"],
             ";".join(req["pantry_photos"]), req["n_recipes"],
             req["live_prices"], recipe.get("name"), recipe.get("portions"),
             recipe.get("cook_time_min"), recipe.get("shop_time_min"),
             recipe.get("cost_usd"), shopping["total_usd"] if shopping else None,
             minutes(r["shop_start"], r["shop_stop"]),
             minutes(r["cook_start"], r["cook_stop"]), r["receipt_total"],
             r["receipt_path"], r["complexity"], r["tastiness"],
             r["diet_violation"], ";".join(req["stages"]),
             json.dumps(recipe) if recipe else None, *assignment,
             r["recipe_generation_seconds"], r["shopping_generation_seconds"],
             r["recipe_max_output_tokens"], r["shopping_max_output_tokens"], trial,
             *extra]
        )  # fmt: skip


@app.cli.command("export-trial-csv")
def export_trial_csv():
    """Write all trial assignments and available outcomes to stdout."""
    write_session_csv(sys.stdout, research=True)


@app.get("/api/export.csv")
def export_csv():
    out = io.StringIO()
    write_session_csv(out, research=False)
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
        s, req = json.loads(r["settings"]), saved_request(r["request"])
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
        method = (
            "DeepSeek Search"
            if req["model"] == DEEPSEEK_SEARCH_MODEL
            else f"Meal Prep Advisor with {req['harness']} and {req['model']}"
        )
        writer.writerow(
            [s["name"], s["user_id"], " ".join(req["craving"].split()),
             method,
             " ".join(food.split()),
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
    if "generation_status" not in _have:
        _con.execute(
            "ALTER TABLE sessions ADD COLUMN generation_status TEXT"
            " NOT NULL DEFAULT 'succeeded'"
        )
    for _col in ["suggested_at", "chosen_at", *SESSION_FIELDS]:
        if _col not in _have:
            _con.execute(f"ALTER TABLE sessions ADD COLUMN {_col} TEXT")
    for _col in ["recipe_generation_seconds", "shopping_generation_seconds"]:
        if _col not in _have:
            _con.execute(f"ALTER TABLE sessions ADD COLUMN {_col} REAL")
    # GPT stages completed by the previous release used a fixed 4096-token cap.
    for _stage in ["recipe", "shopping"]:
        _col = f"{_stage}_max_output_tokens"
        if _col not in _have:
            _con.execute(f"ALTER TABLE sessions ADD COLUMN {_col} INTEGER")
            _con.execute(
                f"UPDATE sessions SET {_col} = 4096"
                f" WHERE {_stage}_generation_seconds IS NOT NULL"
                " AND json_extract(request, '$.model') IN (?, ?)",
                GPT_MODELS,
            )
