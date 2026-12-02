"""Read the blinded trial: Main rows 90-137 of Baselines_final.xlsx, 12 runs per user.

In trial mode the app draws one of five arms for every Suggest, uniformly and with replacement, and hides it from the
user until the rows are exported: four advisor configurations (Codex or DeepSeek Harness, with GPT-6-Luna or
GPT-6.1-Terra) and a naive arm (DeepSeek V4.1 Flash given only the request, through the same harness and output
format). The user then chooses a recipe and rates it before seeing the arm. Cells are cleaned like the offline runs
(code/field/load_field.py). The trial recipes have no Ofcom score, so nutrition is missing (None) for every trial run.
"""
import sys
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "field"))
from load_field import METRICS, USERS, XLSX, to_number  # noqa: E402
from load_field import load as load_offline  # noqa: E402

TRIAL_ROWS = range(90, 138)
ARM_OF = {"Meal Prep Advisor with codex and openai/gpt-6-luna": "codex_luna",
          "Meal Prep Advisor with deepseek and openai/gpt-6-luna": "dsh_luna",
          "Meal Prep Advisor with codex and openai/gpt-6.1-terra": "codex_terra",
          "Meal Prep Advisor with deepseek and openai/gpt-6.1-terra": "dsh_terra",
          "DeepSeek Search": "naive"}
ARMS = ["codex_luna", "dsh_luna", "codex_terra", "dsh_terra", "naive"]
ARM_NAME = {"codex_luna": "Codex + GPT-6-Luna", "dsh_luna": "DeepSeek Harness + GPT-6-Luna",
            "codex_terra": "Codex + GPT-6.1-Terra", "dsh_terra": "DeepSeek Harness + GPT-6.1-Terra",
            "naive": "Naive DeepSeek (request only)"}


def load():
    """Trial runs, plus the offline runs (for the anchors) and the users' weights from code/field."""
    offline, weights, _ = load_offline()
    ws = openpyxl.load_workbook(XLSX)["Main"]
    anon_of = {ws.cell(r, 2).value: ws.cell(r, 3).value for r in range(3, 43)}
    trial = []
    for r in TRIAL_ROWS:
        user = anon_of[ws.cell(r, 2).value]
        rec = dict(row=r, user=user, user_id=USERS[user], arm=ARM_OF[ws.cell(r, 5).value],
                   scenario=" ".join(str(ws.cell(r, 4).value).split()).strip('"“” '),
                   recipe=" ".join(str(ws.cell(r, 6).value).split()))
        for key, col, *_ in METRICS:
            rec[key] = None if key == "nutrition" else to_number(key, ws.cell(r, col).value)
        trial.append(rec)
    return trial, offline, weights


if __name__ == "__main__":
    from collections import Counter
    trial, offline, weights = load()
    print(len(trial), "trial runs;", Counter((t["user_id"], t["arm"]) for t in trial))
    print("missing:", Counter(k for t in trial for k, *_ in METRICS if t[k] is None))
