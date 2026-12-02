"""Ask an LLM judge to rate the tastiness of every recipe we rated ourselves, from the same text we saw.

Each of the 128 rated runs (rows 3-42 baselines, 45-84 offline advisor runs, 90-137 the blinded trial) is sent once:
the user's request and the chosen recipe, with the 0-5 scale of our sheet. The judge does not see the method.
Answers are cached in ../../results_judge/llm_tastiness.csv; rows already there are not sent again.

Needs OPENROUTER_KEY in the environment or in ../../meal-prep-advisor/.env.

Usage:
    python judge_tastiness.py
"""
import csv
import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[2]
XLSX = ROOT / "Baselines_final.xlsx"
CACHE = ROOT / "results_judge" / "llm_tastiness.csv"
JUDGE = "anthropic/claude-sonnet-5.5"
ROWS = list(range(3, 43)) + list(range(45, 85)) + list(range(90, 138))
MAX_CHARS = 6000   # long web pages are cut; the recipe itself comes first in every one we checked
PROMPT = """You are helping to evaluate meal-prep recipes. Someone asked for a recipe with this request:

"{request}"

This is the recipe they were given:

<recipe>
{recipe}
</recipe>

From the recipe text alone, rate how much this person would enjoy eating it, on this scale:
0 inedible, 1 bad, 2 neutral, 3 okay but they would not keep cooking it, 4 they would cook it again, 5 amazing.

Reply with JSON only: {{"tastiness": <integer 0-5>}}"""


def key():
    if "OPENROUTER_KEY" in os.environ:
        return os.environ["OPENROUTER_KEY"]
    env = (ROOT / "meal-prep-advisor" / ".env").read_text()
    return re.search(r"^OPENROUTER_KEY=(\S+)", env, re.M).group(1)


def runs():
    ws = openpyxl.load_workbook(XLSX)["Main"]
    out = []
    for r in ROWS:
        out.append(dict(row=r, request=" ".join(str(ws.cell(r, 4).value or "").split()).strip('"“” '),
                        recipe=" ".join(str(ws.cell(r, 6).value).split())[:MAX_CHARS]))
    return out


def ask(run, api_key):
    body = json.dumps({"model": JUDGE, "temperature": 0, "max_tokens": 600,
                       "messages": [{"role": "user", "content": PROMPT.format(**run)}]}).encode()
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=body,
                                 headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            choice = json.load(resp)["choices"][0]
    except OSError as exc:   # network or HTTP error: leave the row unrated, the next run asks again
        return {"row": run["row"], "judge": JUDGE, "llm_tastiness": "", "raw": f"error: {exc}"}
    text = choice["message"]["content"] or f"empty reply, finish_reason={choice['finish_reason']}"
    found = re.findall(r'"tastiness"\s*:\s*"?([0-5])', text)   # the judge sometimes explains first: take the last rating
    m = found[-1] if found else None
    return {"row": run["row"], "judge": JUDGE, "llm_tastiness": int(m) if m else "", "raw": text.strip()}


def main():
    done = {}
    if CACHE.exists():
        with open(CACHE, newline="", encoding="utf-8") as fh:
            done = {int(r["row"]): r for r in csv.DictReader(fh) if r["llm_tastiness"] != ""}
    todo = [r for r in runs() if r["row"] not in done]
    print(f"{len(done)} cached, {len(todo)} to ask {JUDGE}")
    api_key = key()
    CACHE.parent.mkdir(parents=True, exist_ok=True)

    def save():
        with open(CACHE, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["row", "judge", "llm_tastiness", "raw"])
            w.writeheader()
            for r in sorted(done):
                w.writerow({k: done[r][k] for k in w.fieldnames})

    with ThreadPoolExecutor(8) as ex:
        futures = [ex.submit(ask, r, api_key) for r in todo]
        for f in as_completed(futures):
            res = f.result()
            done[res["row"]] = res
            save()
    bad = [r for r in done.values() if r["llm_tastiness"] == ""]
    print(f"wrote {CACHE} ({len(done)} rows, {len(bad)} without a rating)")
    for r in bad:
        print("  row", r["row"], "->", r["raw"][:200])


if __name__ == "__main__":
    main()
