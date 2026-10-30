"""Read all 60 runs (20 scenarios x 3 methods) from Baselines_10_29.xlsx and turn every metric into a number.

Cleaning rules (the same as for the baseline writeup):
  * Time to decision is typed as minutes:seconds but stored by the spreadsheet as hours:minutes,
    so 04:48 means 4 min 48 s.
  * A value recorded as a range ("20-25") becomes its midpoint.
  * Price cells of the form "$33-53 (whole bag) / $3-4.25 per-person amount" use the whole-bag amount.
  * Nutritional value is the Ofcom score computed by code/nutrition (output/nutrition_scores.csv),
    since the sheet's own column is empty.
  * Runs are matched by position: each user's five rows per method are in the same scenario order
    (checked against the scenario text).

Each user's preference weights come from the Preferences sheet (Very high 4, High 3, Medium 2, Low 1, No 0).
"""
import csv
import datetime
import re
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[2]
XLSX = ROOT / "Baselines_10_29.xlsx"
NUTRITION = ROOT / "code" / "nutrition" / "output" / "nutrition_scores.csv"
ROWS = {"google": range(3, 43), "deepseek": range(3, 43), "advisor": range(45, 65)}
METHODS = ["google", "deepseek", "advisor"]
NAME = {"google": "Google Search", "deepseek": "DeepSeek", "advisor": "Meal Prep Advisor"}

# key, column in the sheet, label, unit, +1 if higher is better / -1 if lower is better
METRICS = [
    ("shop_min", 7, "Grocery shopping time", "min", -1),
    ("prep_min", 8, "Meal preparation time", "min", -1),
    ("price_usd", 9, "Price", "US$", -1),
    ("tastiness", 10, "Tastiness", "0-5", +1),
    ("nutrition", 11, "Nutritional value", "Ofcom score", -1),
    ("diet_violation", 12, "Diet violation", "0/1", -1),
    ("decide_min", 6, "Time to decision", "min", -1),
]
# Preferences sheet column -> metric key
PREF_COLUMNS = {"Time-to-decision": "decide_min", "Grocery shopping time (min)": "shop_min",
                "Meal prep time (min)": "prep_min", "Price": "price_usd", "Tastiness": "tastiness",
                "Nutritional value": "nutrition", "Diet violation": "diet_violation"}
IMPORTANCE = {"very high": 4, "high": 3, "medium": 2, "low": 1, "no": 0}
USERS = {"koala": "User 1", "lion": "User 2", "kangaroo": "User 3", "hamster": "User 4"}
SHORT = {      # short labels for tables; the full scenario texts are in the writeup's appendix
    "koala": ["Asian", "Italian", "Green onion and ginger", "Fish", "Tasty and filling"],
    "lion": ["American, no beef", "Body building", "Bengali, healthy", "North Indian, high protein",
             "South Indian, high protein"],
    "kangaroo": ["Northern Chinese", "Southeast Chinese", "Chinese, more vegetables", "U.S.-style Chinese, tasty",
                 "Taiwanese"],
    "hamster": ["Mexican, high protein", "Korean vegetarian, kimchi", "Tofu and soy sauce", "Broccoli-based vegetarian",
                "Gnocchi"],
}
NUM = r"\d+(?:\.\d+)?"


def midpoint(text):
    """'20-25' -> 22.5, '30' -> 30.0"""
    nums = [float(x) for x in re.findall(NUM, text)]
    assert 1 <= len(nums) <= 2, text
    return sum(nums) / len(nums)


def to_number(key, value):
    if key == "decide_min":
        assert isinstance(value, datetime.time), value
        return value.hour + value.minute / 60          # stored h:m, meant min:s
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value)
    if key == "price_usd" and "whole bag" in text:
        text = text.split("(whole bag)")[0]
    return midpoint(text.replace("$", ""))


def method_of(cell):
    text = str(cell)
    return "google" if text.startswith("Google") else "advisor" if text.startswith("Meal Prep") else "deepseek"


def plain(text):
    return re.sub(r"\s+", " ", (text or "")).strip().strip('"“” ').lower()


def load():
    wb = openpyxl.load_workbook(XLSX)
    ws = wb["Main"]
    with open(NUTRITION, newline="", encoding="utf-8") as fh:
        npm = {int(r["sheet_row"]): float(r["npm_score"]) for r in csv.DictReader(fh)}

    runs = []
    for r in sorted({r for rows in ROWS.values() for r in rows}):
        method = method_of(ws.cell(r, 4).value)
        assert r in ROWS[method], (r, method)
        rec = dict(row=r, user=ws.cell(r, 2).value, method=method, scenario_text=plain(ws.cell(r, 3).value),
                   recipe_text=re.sub(r"\s+", " ", ws.cell(r, 5).value or "").strip(), recorded={})
        for key, col, *_ in METRICS:
            if key == "nutrition":
                assert ws.cell(r, col).value is None, f"row {r}: the sheet now has its own nutrition value"
                rec[key] = npm[r]
                rec["recorded"][key] = f"{npm[r]:g} (computed)"
                continue
            value = ws.cell(r, col).value
            rec[key] = to_number(key, value)
            rec["recorded"][key] = f"{value.hour}:{value.minute:02d}" if isinstance(value, datetime.time) else str(value)
        runs.append(rec)

    # preference weights, keyed by the anonymous user id
    anon_of = {ws.cell(r, 1).value: ws.cell(r, 2).value for r in ROWS["google"]}
    ps = wb["Preferences"]
    header = [ps.cell(1, c).value for c in range(1, 9)]
    weights = {}
    for r in range(2, 6):
        anon = anon_of[ps.cell(r, 1).value]
        weights[anon] = {PREF_COLUMNS[header[c - 1]]: IMPORTANCE[str(ps.cell(r, c).value).strip().lower()]
                         for c in range(2, 9)}
    assert set(weights) == set(USERS)

    scenarios = []
    for user in USERS:
        by_method = {m: [x for x in runs if x["user"] == user and x["method"] == m] for m in METHODS}
        assert all(len(v) == 5 for v in by_method.values()), user
        for i in range(5):
            trio = {m: by_method[m][i] for m in METHODS}
            texts = {t["scenario_text"] for t in trio.values() if t["scenario_text"]}
            assert len(texts) == 1, (user, i, texts)
            scenarios.append(dict(user=user, user_id=USERS[user], index=i + 1, label=SHORT[user][i],
                                  text=texts.pop(), **trio))
    assert len(scenarios) == 20
    return runs, scenarios, weights


if __name__ == "__main__":
    runs, scenarios, weights = load()
    for s in scenarios:
        print(s["user_id"], s["index"], s["label"])
        for m in METHODS:
            print("   ", m.ljust(8), {k: round(s[m][k], 2) for k, *_ in METRICS})
    print(weights)
