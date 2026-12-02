"""Read every offline run in Baselines_final.xlsx: the two baselines and three Meal Prep Advisor configurations.

Rows used (others are scratch copies):
    3-42    Google Search and zero-shot DeepSeek, 4 users x 5 scenarios
    45-64   Advisor, DeepSeek Harness + Inkling, 4 users x 5 scenarios
    65-74   Advisor, Codex Harness / DeepSeek Harness + GPT-6-Luna, User 1
    75-84   Advisor, DeepSeek Harness / Codex Harness + GPT-6-Luna, User 4
    (rows 90-137 are the blinded trial, read by code/trial)

Cleaning follows code/evaluation/load_runs.py (minutes:seconds stored as hours:minutes, ranges become
midpoints, whole-bag prices). A blank cell stays missing (None). Runs are matched to a scenario by text,
since the new rows are not in scenario order. Also reads the field pilot (sheet Nov19_IRL_Evals).
"""
import csv
import datetime
import re
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[2]
XLSX = ROOT / "Baselines_final.xlsx"
NUTRITION = ROOT / "code" / "nutrition" / "output" / "nutrition_scores.csv"
ROWS = list(range(3, 43)) + list(range(45, 85))
METHODS = ["google", "deepseek", "inkling", "dsh_luna", "codex_luna"]
ADVISORS = ["inkling", "dsh_luna", "codex_luna"]
NAME = {"google": "Google Search", "deepseek": "Zero-shot DeepSeek",
        "inkling": "DeepSeek Harness + Inkling", "dsh_luna": "DeepSeek Harness + GPT-6-Luna",
        "codex_luna": "Codex Harness + GPT-6-Luna"}

# key, column in the Main sheet, label, +1 if higher is better / -1 if lower is better
METRICS = [
    ("shop_min", 8, "Grocery shopping time", -1),
    ("prep_min", 9, "Meal preparation time", -1),
    ("price_usd", 10, "Price", -1),
    ("tastiness", 11, "Tastiness", +1),
    ("nutrition", 12, "Nutritional value", -1),
    ("diet_violation", 13, "Diet violation", -1),
    ("decide_min", 7, "Time to decision", -1),
]
PREF_COLUMNS = {"Time-to-decision": "decide_min", "Grocery shopping time (min)": "shop_min",
                "Meal prep time (min)": "prep_min", "Price": "price_usd", "Tastiness": "tastiness",
                "Nutritional value": "nutrition", "Diet violation": "diet_violation"}
IMPORTANCE = {"very high": 4, "high": 3, "medium": 2, "low": 1, "no": 0}
USERS = {"koala": "User 1", "lion": "User 2", "kangaroo": "User 3", "hamster": "User 4"}
SHORT = {
    "koala": ["Asian", "Italian", "Green onion and ginger", "Fish", "Tasty and filling"],
    "lion": ["American, no beef", "Body building", "Bengali, healthy", "North Indian, high protein",
             "South Indian, high protein"],
    "kangaroo": ["Northern Chinese", "Southeast Chinese", "Chinese, more vegetables", "U.S.-style Chinese, tasty",
                 "Taiwanese"],
    "hamster": ["Mexican, high protein", "Korean vegetarian, kimchi", "Tofu and soy sauce", "Broccoli-based vegetarian",
                "Gnocchi"],
}
# The pilot sheet's Recipe IDs (12, 58) do not point at the dishes that were cooked; the two cooks confirmed them.
PILOT_ROWS = {"lion": 52, "kangaroo": 31}
NUM = r"\d+(?:\.\d+)?"


def midpoint(text):
    nums = [float(x) for x in re.findall(NUM, text)]
    assert 1 <= len(nums) <= 2, text
    return sum(nums) / len(nums)


def to_number(key, value):
    if value is None or value == "":
        return None
    if key == "decide_min":
        assert isinstance(value, datetime.time), value
        return value.hour + value.minute / 60          # stored h:m, meant min:s
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value)
    if key == "price_usd" and "whole bag" in text:
        text = text.split("(whole bag)")[0]
    return midpoint(text.replace("$", ""))


def method_of(text):
    text = str(text).strip()
    if text.startswith("Google"):
        return "google"
    if text.startswith("LLM Web UI"):
        return "deepseek"
    return {"Meal Prep Advisor with DeepSeek Harness and Inkling": "inkling",
            "Meal Prep Advisor with DeepSeek Harness and GPT-6-Luna": "dsh_luna",
            "Meal Prep Advisor with Codex Harness and GPT-6-Luna": "codex_luna"}[text]


def plain(text):
    return re.sub(r"\s+", " ", (text or "")).strip().strip('"“” ').lower()


def minutes(value):
    """Field times: '90 min', or minutes:seconds typed into a time cell (34:06 -> stored as 34 h 6 min)."""
    if isinstance(value, str):
        return float(re.match(NUM, value).group())
    if isinstance(value, datetime.timedelta):
        h, rem = divmod(value.total_seconds(), 3600)
        return h + rem / 3600
    if isinstance(value, datetime.time):
        return value.hour + value.minute / 60
    return float(value)


def load():
    wb = openpyxl.load_workbook(XLSX)
    ws = wb["Main"]
    npm = {}
    with open(NUTRITION, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            npm[int(r["sheet_row"])] = float(r["npm_score"])

    # scenario index by text, from the Google rows
    scenario_of = {}
    for user in USERS:
        rows = [r for r in range(3, 43) if ws.cell(r, 3).value == user and method_of(ws.cell(r, 5).value) == "google"]
        for i, r in enumerate(rows, 1):
            scenario_of[(user, plain(ws.cell(r, 4).value))] = i

    # User 4's GPT-6-Luna rows carry a second anonymous ID ("macaw"); key every run by the real ID's first one
    anon_of = {ws.cell(r, 2).value: ws.cell(r, 3).value for r in range(3, 43)}
    runs = []
    for r in ROWS:
        user = anon_of[ws.cell(r, 2).value]
        text = plain(ws.cell(r, 4).value)
        idx = scenario_of.get((user, text))
        if idx is None:      # one baseline row has an empty scenario cell: same scenario as its Google pair by position
            same = [x for x in runs if x["user"] == user and x["method"] == "google"]
            idx = [x["index"] for x in same][len([x for x in runs if x["user"] == user and x["method"] == "deepseek"])]
        rec = dict(row=r, user=user, user_id=USERS[user], index=idx, label=SHORT[user][idx - 1],
                   method=method_of(ws.cell(r, 5).value), recipe=re.sub(r"\s+", " ", ws.cell(r, 6).value or "").strip())
        for key, col, *_ in METRICS:
            rec[key] = npm.get(r) if key == "nutrition" else to_number(key, ws.cell(r, col).value)
        runs.append(rec)

    ps = wb["Preferences"]
    header = [ps.cell(1, c).value for c in range(1, 9)]
    weights = {}
    for r in range(2, 6):
        weights[anon_of[ps.cell(r, 1).value]] = {PREF_COLUMNS[header[c - 1]]: IMPORTANCE[str(ps.cell(r, c).value).strip().lower()]
                                                 for c in range(2, 9)}

    pilot = []
    fs = wb["Nov19_IRL_Evals"]
    for r in range(2, fs.max_row + 1):
        if fs.cell(r, 1).value is None:
            continue
        user = anon_of[fs.cell(r, 6).value]
        run = next(x for x in runs if x["row"] == PILOT_ROWS[user])
        pilot.append(dict(user=user, user_id=USERS[user], run=run, tastiness=float(fs.cell(r, 2).value),
                          prep_min=minutes(fs.cell(r, 3).value), shop_min=minutes(fs.cell(r, 4).value),
                          price_usd=float(fs.cell(r, 5).value)))
    return runs, weights, pilot


if __name__ == "__main__":
    runs, weights, pilot = load()
    from collections import Counter
    print(Counter((r["user_id"], r["method"]) for r in runs))
    print('missing values:', Counter((r["method"], k) for r in runs for k, *_ in METRICS if r[k] is None))
    for p in pilot:
        print(p["user_id"], p["run"]["method"], p["run"]["recipe"][:50], {k: p[k] for k in ("tastiness", "prep_min", "shop_min", "price_usd")})
