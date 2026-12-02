# Meal Prep Advisor

A small web app that suggests meal-prep recipes, builds a shopping list for
Aldi and Giant Eagle, and records how long shopping and cooking actually took.

## Run it

1. Put your OpenRouter key in `.env`

   ```
   OPENROUTER_KEY=sk-or-...
   ```

2. Start the app

   ```sh
   docker compose up --build
   ```

3. Open http://localhost:8000

## How to use it

1. Open **Settings** and fill in your user ID, how often you cook, how many
   meals you need, budget, time, diet and zip code.
2. The plan then goes through five screens, shown in the step bar at the top.
   - **Plan**: say what you are craving, add photos of your fridge and
     cupboards (or type what you have), and pick how many recipes you want.
     Choose a harness and model, or turn on **Trial mode** for a blinded
     assignment. Click **Suggest**. Both GPT models use your paid OpenRouter
     balance.
   - **Pick**: compare the recipes and click **Cook this** on one.
   - **Shop**: follow the shopping list store by store, time your trip, and
     add the receipt total or a photo.
   - **Cook**: follow the steps and time your cooking.
   - **Rate**: rate how complex the cooking was and, once you have eaten it,
     how much you enjoyed it.
     Find the plan later in the menu at the top right.
   - Under **Stages** on the Plan screen, Shop, Cook and Rate can be turned
     off to test only part of the flow. Turning Shop off also skips building
     the shopping list.
   - **Fetch live store prices** defaults to off. In manual mode, turning it on
     uses curl with DeepSeek Harness. Codex offers a headless browser or curl. Store
     prices link to the product page. Unconfirmed prices are labeled estimated.
     The shopping list uses the same configuration as the recipe suggestions.
3. Click **Copy CSV** to copy chosen recipes and measurements. The `trial_mode`
   column identifies trial rows, whose model, harness and lookup fields are blank.
   Manual rows show all three fields. Recipe and shopping-list generation have
   separate timing and output-limit columns.
4. At the end of the study, click **Copy Baselines rows** and paste the rows
   into the Main sheet of `context/Baselines.xlsx`. Column D identifies the
   saved assignment for each chosen recipe, including trial plans, as
   `Meal Prep Advisor with {harness} and {model}`.

## Run a blinded trial

Turn on **Trial mode** beside **Suggest**. It starts off on a new browser and the
browser remembers your choice. Each trial Suggest independently selects GPT-6
Luna or GPT-6.1 Terra paired with DeepSeek Harness or Codex. Each of the four
combinations has a 25% chance, so consecutive plans can receive the same one.
Both harnesses use curl for live prices and estimates when live prices are off.

Starting another Suggest after a failure makes a fresh draw. Reopening a plan,
changing the chosen recipe, and retrying its shopping list all reuse the saved
assignment. A trial plan stays blinded in the app after the switch is turned off.

For analysis, run this command on the host with the app container running:

```sh
docker compose exec -T app uv run --no-dev flask --app app.main export-trial-csv > trial-results.csv
```

The file contains one row per trial assignment, including the model and harness.
`generation_status` refers to recipe generation. A record stays `started` while
the call runs or if the process was interrupted. Completed calls are `succeeded`
or `failed`. A successful plan with a blank `chosen_at` has no saved recipe
choice. The session ID links each assignment to its available measurements.

## Preferences

`PREFERENCES.md` is added to every agent prompt. Edit it to steer the agent,
for example to shop at a single store. Changes apply on the next request,
no restart needed.

## How it works

- `app/main.py` is the Flask server. Data lives in `data/app.db` (SQLite).
- Each agent call starts in a fresh temporary folder inside Docker. The two
  GPT models use OpenRouter Responses with medium reasoning and a default limit of
  32,768 output tokens per model call, shared between reasoning and visible output.
  Set `MEAL_MAX_OUTPUT_TOKENS` in `.env` and run `docker compose up -d` to change
  it for both harnesses. OpenRouter must have sufficient credit for the request.
- The historical baseline is DeepSeek Harness with
  `thinkingmachines/inkling:free`. Saved sessions keep that model, including
  when continuing an unfinished shopping step. To try a GPT model with the
  same meal settings, reopen the Plan screen, choose the model and click Suggest.
- `static/index.html` is the whole frontend.

## Development

```sh
make test     # run tests (the agent is stubbed)
make format   # format and lint
```
