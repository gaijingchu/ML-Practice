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
     cupboards (or type what you have), pick how many recipes you want, and
     click **Suggest**. A progress bar shows roughly how long is left.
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
3. Click **Copy CSV** to copy all collected data to the clipboard.
4. Click **Copy Baselines rows** to copy one tab separated row per chosen
   recipe, in the column order of the Main sheet in `context/Baselines.xlsx`.
   Paste them below the baseline rows.

## Preferences

`PREFERENCES.md` is added to every agent prompt. Edit it to steer the agent,
for example to shop at a single store. Changes apply on the next request,
no restart needed.

## How it works

- `app/main.py` is the Flask server. Data lives in `data/app.db` (SQLite).
- `app/agent.py` runs the DeepSeek Harness agent with the
  `thinkingmachines/inkling:free` model through OpenRouter. The agent can use
  `curl` inside the container to look up store prices.
- `harness/cordis.patch.yml` tells the harness how to reach OpenRouter.
- `static/index.html` is the whole frontend.

## Development

```sh
make test     # run tests (the agent is stubbed)
make format   # format and lint
```
