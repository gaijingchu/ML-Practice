import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from deepseek_harness import DeepSeekHarness

from app.openrouter import MAX_OUTPUT_TOKENS, codex_responses_url
from app.prices import check_prices, observed_pages

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BASELINE_MODEL = "thinkingmachines/inkling:free"
GPT_MODELS = ("openai/gpt-6-luna", "openai/gpt-6.1-terra")
# Naive baseline arm: the user's craving alone, no advisor prompt or
# preferences, routed through the free DeepSeek chat UI's own model.
DEEPSEEK_SEARCH_MODEL = "deepseek/deepseek-v4.1-flash-1017"
STORES = "Aldi and Giant Eagle"
PREFERENCES = ROOT / "PREFERENCES.md"
TRIAL_IDENTITY = re.compile(
    r"\b(?:gpt[\s_-]*6|codex\b|deep[\s_-]*seek\b|openai\b|openrouter\b)",
    re.IGNORECASE,
)
# Put at the top of every prompt, since the SDK has no system prompt option.
SYSTEM_PROMPT = """You are the planner inside a meal-prep app. Users cook one
batch, portion it and eat it over the next days. Your plans are compared with
what a plain chatbot suggests, and a plan wins only when it is at least as
good on every one of these at once.

1. Decision time. The user should pick a recipe within a minute. Make the
   options clearly different (protein, cuisine, method) and easy to judge at a
   glance.
2. Shopping time. Plan for one store. Every extra store is a whole extra trip,
   so add one only if the recipe is impossible otherwise. Few items, all common,
   nothing likely to be out of stock.
3. Prep time. One batch, few pots, steps that overlap. Times must be realistic
   for a home cook.
4. Price. Cheap staples and store brands, little left over after cooking.
5. Taste. Food the user would happily cook again, that still tastes good on the
   last day and after reheating.
6. Nutrition. We score with the UK Ofcom nutrient profiling model. Favour
   vegetables, legumes, whole grains, fibre and lean protein, and keep energy
   density, saturated fat, sugar and salt low.
7. Diet. Never break the user's diet. One violation fails the whole plan.

Report times and costs honestly. An underestimate is worse than a plan that
looks less impressive.

"""
OUTPUT_INSTRUCTIONS = """

Work only inside the folder {run}. Do not open or list any other files or
folders. For a long list, write individual recipes or stores in separate tool
calls and assemble them into {run}/out.json with Python. The final file must
contain only the requested JSON object. For estimated prices you may omit
the null evidence fields. Validate the complete file with
`python3 -m json.tool {run}/out.json > /dev/null`, fixing any errors first.
Once it validates, reply with the single word DONE."""
PHOTO_INSTRUCTIONS = """

Photos of the user's fridge and cupboards are in {run}: {names}. Open each one
first, treat the usable ingredients as already owned,
and prefer recipes that use them."""
PRICE_INSTRUCTIONS = {
    "curl": """Fetch the retailers' own product pages with curl. Use only curl
for price lookup. For every candidate product, save the returned page and final URL
with curl -fsSL --max-time 20 -o lookup-N.html -w '%{{url_effective}}' URL > lookup-N.url
using a distinct number for N.""",
    "webpage": """Use the store_browser tools to open the retailers' websites,
dismiss any cookie banner, select a pickup store near the ZIP code and read
the rendered product page. Call browser_snapshot on the selected product page.
Use only this browser for price lookup.""",
    "estimated": """Do not browse or run curl. Estimate typical current prices at
{stores} near zip {zip} from your own knowledge and mark price_source as
"estimated" with source_url and price_evidence both null.""",
}
LIVE_EVIDENCE = """
Check {stores} near ZIP {zip}. Mark a price "scraped" only if you see the
matching package and price on the retailer's product page for the selected
local store. Save its product URL in source_url and quote the package and
displayed dollar price in price_evidence. Copy the exact displayed package size
into package_size and the selected store label (address or location) shown on
the product page into store_context. Report the cost of the packages needed.
If blocked or unconfirmed after a brief attempt, estimate the price and set
price_source to "estimated", source_url and price_evidence to null.
Do not use search snippets or assume a price from an earlier step is current."""

RECOMMEND_PROMPT = """You are a meal-prep advisor. Recommend exactly {n} meal-prep
recipes for this user.

The user:
- Cooks once every {frequency_days} days and eats {n_meals} meals from each
  prep. Every recipe must make exactly {n_meals} portions that keep well for
  {frequency_days} days. If that is longer than 4 days, say in the steps which
  portions to freeze.
- Budget per prep: {budget}
- Cooking time per prep: {time}
- Diet: {diet}

This prep session:
- Craving: {craving}
- Already has: {have}
- Cooking experience: {experience}

{prices}

Keep it short: a one sentence summary and at most 8 concise steps. Size
quantities, cost and cook time for the whole batch. Respect the diet
strictly, stay within the budget and time, and do not buy what the user already
has.

Produce a JSON object in this format:
{{"recipes": [{{
  "name": str,
  "summary": str,
  "portions": int,
  "ingredients_to_buy": [{{"item": str, "quantity": str, "store": str,
                          "price_usd": float, "price_source": "scraped"|"estimated",
                          "source_url": str|null, "price_evidence": str|null,
                          "package_size": str|null, "store_context": str|null}}],
  "steps": [str],
  "cook_time_min": int,
  "shop_time_min": int,
  "cost_usd": float,
  "nutrition_per_meal": {{"calories": int, "protein_g": int, "carbs_g": int,
                          "fat_g": int}},
  "diet_fit": str
}}]}}"""

# The naive baseline arm: just the user's one-line craving, no settings or
# preferences, like typing straight into a chat model.
NAIVE_RECOMMEND_PROMPT = """{craving}

Recommend exactly {n} meal-prep recipes.

{prices}

Produce a JSON object in this format:
{{"recipes": [{{
  "name": str,
  "summary": str,
  "portions": int,
  "ingredients_to_buy": [{{"item": str, "quantity": str, "store": str,
                          "price_usd": float, "price_source": "scraped"|"estimated",
                          "source_url": str|null, "price_evidence": str|null,
                          "package_size": str|null, "store_context": str|null}}],
  "steps": [str],
  "cook_time_min": int,
  "shop_time_min": int,
  "cost_usd": float,
  "nutrition_per_meal": {{"calories": int, "protein_g": int, "carbs_g": int,
                          "fat_g": int}},
  "diet_fit": str
}}]}}"""

SHOPPING_PROMPT = """The user chose this meal-prep recipe:
{recipe}

The user shops at {stores} near zip {zip}. Build a shopping list split by
store. Order the stores in the sequence the user should visit them to minimize
total shopping time.

{prices}

Produce a JSON object in this format:
{{"stores": [{{"store": str, "address": str,
             "items": [{{"item": str, "quantity": str, "price_usd": float,
                       "price_source": "scraped"|"estimated", "source_url": str|null,
                       "price_evidence": str|null,
                       "package_size": str|null, "store_context": str|null}}],
             "subtotal_usd": float}}],
 "total_usd": float,
 "route_note": str}}"""


def provider_error(model: str, harness: str, message: str, key: str) -> str:
    detail = message.replace(key, "[redacted]")
    if "in_flight_budget" in detail or "in-flight requests" in detail:
        detail = (
            "OpenRouter's in-flight credit limit is busy. "
            "Retry after the other requests settle."
        )
    elif "402" in detail or "more credits" in detail.lower():
        detail = (
            "OpenRouter rejected the token reservation. "
            "Check the API key's available credits."
        )
    elif "No endpoints found" in detail:
        detail = "OpenRouter currently has no available endpoint for this model."
    elif "reason: max_output_tokens" in detail or detail == "max-tokens":
        detail = (
            f"The model reached its {MAX_OUTPUT_TOKENS:,}-token output limit. "
            "Try fewer recipes or raise MEAL_MAX_OUTPUT_TOKENS in .env and "
            "recreate the app container."
        )
    return f"{model} on {harness}: {detail[:500]}"


class MealAgent:
    @staticmethod
    def ask(prompt: str, photos: list[str], request: dict) -> dict:
        model, harness = request["model"], request["harness"]
        key = os.environ.get("OPENROUTER_KEY")
        if not key:
            raise RuntimeError("Set OPENROUTER_KEY in .env and restart the app.")
        with TemporaryDirectory(prefix="meal-agent-") as directory:
            run = Path(directory) / "work"
            home = Path(directory) / "runtime"
            run.mkdir()
            home.mkdir()
            naive = model == DEEPSEEK_SEARCH_MODEL
            names = []
            for i, photo in enumerate([] if naive else photos):
                name = f"photo_{i}.jpg"
                shutil.copyfile(photo, run / name)
                names.append(name)
            if not naive:
                prompt = SYSTEM_PROMPT + prompt
                if names:
                    prompt += PHOTO_INSTRUCTIONS.format(run=run, names=", ".join(names))
                prompt += (
                    "\n\nUser preferences, these take priority:\n"
                    + PREFERENCES.read_text()
                )
            if "trial_id" in request:
                prompt += (
                    "\nThis is a blinded trial. Omit all model, provider and harness"
                    " names from every field of the meal plan and shopping list."
                )
            if harness == "deepseek":
                prompt += "\nEvery bash call needs a command and a short description."
            prompt += OUTPUT_INSTRUCTIONS.format(run=run)
            if harness == "deepseek":
                baseline = model in (BASELINE_MODEL, DEEPSEEK_SEARCH_MODEL)
                with DeepSeekHarness(
                    provider="openrouter" if baseline else "openrouter-responses",
                    model=model,
                    reasoning_effort=None if baseline else "medium",
                    max_tokens=None if baseline else MAX_OUTPUT_TOKENS,
                    cwd=str(run),
                    dsh_home=str(home),
                    patches=(str(ROOT / "harness" / "cordis.patch.yml"),),
                ) as agent:
                    result = agent.run(prompt)
                if not baseline and result.finish_reason == "max-tokens":
                    raise RuntimeError(
                        provider_error(model, harness, "max-tokens", key)
                    )
                if result.finish_reason == "error":
                    reason = next(
                        e["data"]["reason"]
                        for e in reversed(result.events)
                        if e["type"] == "turn/end"
                    )
                    message = reason.get("error", {}).get("message") or reason["kind"]
                    raise RuntimeError(provider_error(model, harness, message, key))
            elif harness == "codex":
                shutil.copyfile(ROOT / "harness" / "codex.toml", home / "config.toml")
                cmd = [
                    "codex",
                    "exec",
                    "--ephemeral",
                    "--skip-git-repo-check",
                    "--json",
                    "--model",
                    model,
                ]
                if Path("/.dockerenv").is_file():
                    cmd += ["--sandbox", "danger-full-access"]
                if request["lookup_method"] == "webpage":
                    cmd += ["-c", "mcp_servers.store_browser.enabled=true"]
                for name in names:
                    cmd += ["--image", str(run / name)]
                with codex_responses_url(model) as url:
                    cmd += ["-c", f'model_providers.openrouter.base_url="{url}"', "-"]
                    result = subprocess.run(
                        cmd,
                        cwd=run,
                        input=prompt,
                        capture_output=True,
                        text=True,
                        check=False,
                        env={**os.environ, "CODEX_HOME": str(home)},
                    )
                if result.returncode:
                    message = result.stderr.strip().splitlines()[-1:] or [
                        "Codex exited"
                    ]
                    for line in result.stdout.splitlines():
                        event = json.loads(line)
                        if event["type"] == "turn.failed":
                            message = [event["error"]["message"]]
                    raise RuntimeError(provider_error(model, harness, message[0], key))
            else:
                raise ValueError(f"Unknown harness: {harness}")
            if not (run / "out.json").is_file():
                raise RuntimeError(f"{harness} with {model} produced no out.json.")
            answer = json.loads((run / "out.json").read_text())
            if "trial_id" in request and TRIAL_IDENTITY.search(json.dumps(answer)):
                raise ValueError("Generated text mentioned a trial model or harness.")
            pages = observed_pages(run, request["lookup_method"])
            for recipe in answer.get("recipes", []):
                check_prices(recipe["ingredients_to_buy"], pages)
            for store in answer.get("stores", []):
                check_prices(store["items"], pages, store["store"])
            return answer

    @staticmethod
    def price_prompt(settings: dict, method: str) -> str:
        instructions = PRICE_INSTRUCTIONS[method]
        if method != "estimated":
            instructions += LIVE_EVIDENCE
        return instructions.format(stores=STORES, zip=settings["zip"])

    @staticmethod
    def span(low: str, high: str, unit: str) -> str:
        """Describe an optional settings range, e.g. "$20 to $40" or "no limit"."""
        fmt = (lambda v: f"${v}") if unit == "$" else (lambda v: f"{v} {unit}")
        if low and high:
            return f"{fmt(low)} to {fmt(high)}"
        if high:
            return f"up to {fmt(high)}"
        if low:
            return f"at least {fmt(low)}"
        return "no limit"

    @classmethod
    def recommend(cls, settings: dict, request: dict, photos: list[str]) -> list[dict]:
        """`photos` are paths of fridge and cupboard photos."""
        if request["model"] == DEEPSEEK_SEARCH_MODEL:
            prompt = NAIVE_RECOMMEND_PROMPT.format(
                craving=request["craving"] or "not given",
                n=request["n_recipes"],
                prices=cls.price_prompt(settings, request["lookup_method"]),
            )
            photos = []
        else:
            prompt = RECOMMEND_PROMPT.format(
                n=request["n_recipes"],
                frequency_days=settings["frequency_days"],
                n_meals=settings["n_meals"],
                budget=cls.span(settings["budget_min"], settings["budget_max"], "$"),
                time=cls.span(settings["time_min"], settings["time_max"], "min"),
                diet=settings["diet"] or "none",
                craving=request["craving"] or "not given",
                have=request["have"] or "not given, see photos if any",
                experience=request["experience"] or "not given",
                prices=cls.price_prompt(settings, request["lookup_method"]),
            )
        recipes = cls.ask(prompt, photos, request)["recipes"]
        n = request["n_recipes"]
        assert len(recipes) == n, f"expected {n} recipes, got {len(recipes)}"
        return recipes

    @classmethod
    def shopping_list(cls, settings: dict, recipe: dict, request: dict) -> dict:
        prompt = SHOPPING_PROMPT.format(
            recipe=json.dumps(recipe, indent=2),
            stores=STORES,
            zip=settings["zip"],
            prices=cls.price_prompt(settings, request["lookup_method"]),
        )
        return cls.ask(prompt, [], request)
