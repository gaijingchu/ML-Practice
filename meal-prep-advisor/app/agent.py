import json
import shutil
import threading
import uuid
from pathlib import Path

from deepseek_harness import DeepSeekHarness

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WORKSPACE = DATA / "agent_workspace"
PROVIDER = "openrouter"
MODEL = "thinkingmachines/inkling:free"
STORES = "Aldi and Giant Eagle"
PREFERENCES = ROOT / "PREFERENCES.md"
# Put at the top of every prompt, since the SDK has no system prompt option.
SYSTEM_PROMPT = """You are the planner inside a meal-prep app. Users cook one
batch, portion it and eat it over the next days. Your plans are compared with
what people find through Google Search or a plain chatbot, and a plan wins only
when it is at least as good on every one of these at once.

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

Every bash tool call needs two arguments, "command" and a short "description".
Calls without "description" are rejected.

Work only inside the folder {run}. Do not open or list any other files or
folders. Write ONLY that JSON object to the file {run}/out.json, once. Then run
`python3 -m json.tool {run}/out.json > /dev/null`. If it fails, fix only the
broken part with the edit tool, never rewrite the whole file. When the command
succeeds, reply with the single word DONE."""
PHOTO_INSTRUCTIONS = """

Photos of the user's fridge and cupboards are in {run}: {names}. Open each one
with the read_image tool first, treat the usable ingredients as already owned,
and prefer recipes that use them."""
# How the agent gets prices, keyed by the user's "fetch live prices" toggle.
PRICE_INSTRUCTIONS = {
    True: """Look up current prices and store locations at {stores} near zip {zip}
by fetching their websites with curl. If a price cannot be fetched, estimate it
and mark price_source as "estimated".""",
    False: """Do not browse or run curl. Estimate typical current prices at
{stores} near zip {zip} from your own knowledge and mark price_source as
"estimated".""",
}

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
                          "price_usd": float, "price_source": "scraped"|"estimated"}}],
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
             "items": [{{"item": str, "quantity": str, "price_usd": float}}],
             "subtotal_usd": float}}],
 "total_usd": float,
 "route_note": str}}"""


class MealAgent:
    """Owns one DeepSeek Harness runtime running inkling via OpenRouter."""

    harness: DeepSeekHarness | None = None
    lock = threading.Lock()

    @classmethod
    def ask(cls, prompt: str, photos: list[str]) -> dict:
        """Run one agent turn and return the JSON object it wrote.

        Each run gets a fresh folder holding only its own photos and output, so
        the agent cannot pick up another request's answer or photos.
        """
        run = WORKSPACE / f"run_{uuid.uuid4().hex}"
        names = [f"photo_{i}.jpg" for i in range(len(photos))]
        prompt = SYSTEM_PROMPT + prompt
        if names:
            prompt += PHOTO_INSTRUCTIONS.format(run=run, names=", ".join(names))
        prompt += "\n\nUser preferences, these take priority:\n"
        prompt += PREFERENCES.read_text()
        # The agent writes and validates the JSON itself, since long JSON typed
        # straight into a reply often has syntax slips.
        prompt += OUTPUT_INSTRUCTIONS.format(run=run)
        try:
            with cls.lock:
                if cls.harness is None:
                    # Folders left behind by a killed process. This must run before
                    # this run's folder exists.
                    for stale in WORKSPACE.glob("run_*"):
                        shutil.rmtree(stale)
                    cls.harness = DeepSeekHarness(
                        provider=PROVIDER,
                        model=MODEL,
                        cwd=str(WORKSPACE),
                        dsh_home=str(DATA / "dsh_home"),
                        patches=(str(ROOT / "harness" / "cordis.patch.yml"),),
                    )
                run.mkdir(parents=True)
                for photo, name in zip(photos, names):
                    shutil.copy(photo, run / name)
                cls.harness.run(prompt)
            return json.loads((run / "out.json").read_text())
        finally:
            if run.exists():
                shutil.rmtree(run)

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
    def recommend(
        cls, settings: dict, request: dict, photos: list[str], n: int, live: bool
    ) -> list[dict]:
        """`photos` are paths of fridge and cupboard photos."""
        prompt = RECOMMEND_PROMPT.format(
            n=n,
            frequency_days=settings["frequency_days"],
            n_meals=settings["n_meals"],
            budget=cls.span(settings["budget_min"], settings["budget_max"], "$"),
            time=cls.span(settings["time_min"], settings["time_max"], "min"),
            diet=settings["diet"] or "none",
            craving=request["craving"] or "not given",
            have=request["have"] or "not given, see photos if any",
            experience=request["experience"] or "not given",
            prices=PRICE_INSTRUCTIONS[live].format(stores=STORES, zip=settings["zip"]),
        )
        recipes = cls.ask(prompt, photos)["recipes"]
        assert len(recipes) == n, f"expected {n} recipes, got {len(recipes)}"
        return recipes

    @classmethod
    def shopping_list(cls, settings: dict, recipe: dict, live: bool) -> dict:
        prompt = SHOPPING_PROMPT.format(
            recipe=json.dumps(recipe, indent=2),
            stores=STORES,
            zip=settings["zip"],
            prices=PRICE_INSTRUCTIONS[live].format(stores=STORES, zip=settings["zip"]),
        )
        return cls.ask(prompt, [])
