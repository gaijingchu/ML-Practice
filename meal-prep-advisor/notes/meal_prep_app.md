# Meal prep app, first version

Implements the advisor flow from DESIGN.md. Baselines and the A/B evaluation
tab are out of scope for now.

## Decisions

- Flask + SQLite + one static HTML page. No build step.
- Agent is the DeepSeek Harness Python SDK (`deepseek-harness-sdk==0.2.1rc2`).
  It spawns `dsh` as a subprocess and keeps it alive. One run per request,
  serialized with a lock.
- Model is `thinkingmachines/inkling:free` on OpenRouter, added as a custom
  provider in `harness/cordis.patch.yml`. The free tier logs prompts.
- The container runs the harness with `DSH_PERMISSION_MODE=danger-full-access`
  so bash tool calls need no approval. The container is the sandbox.
- Prices come from the agent itself using `curl`. No dedicated scraper.
- Only sessions with a chosen recipe are exported to CSV.
- The agent writes its JSON answer to `data/agent_workspace/out_<id>.json` and
  validates it with `python3 -m json.tool` before finishing. Typing long JSON
  straight into the reply broke twice in real use (a stray `]}` and a missing
  comma). A file that still fails to parse raises and the page shows the error.
- The number of recipes (1 to 5, default 3) is chosen with a slider and saved
  as `n_recipes`.
- "Fetch live store prices" toggle (default off) is saved as `live_prices` and
  also drives the shopping list step. Off tells the agent not to run curl and
  to estimate prices, which is faster.
- The harness bash tool rejects calls without a `description` argument, and
  inkling tends to omit it. The prompt now says so explicitly. Before that, the
  JSON validation and many curl calls were silently rejected.
- Fridge and cupboard photos are shrunk to JPEG (max 1600px) in the browser,
  saved to `data/uploads/pantry_*.jpg`, and sent to the agent as image blocks.
  The SDK wire format is `{"type": "image", "mimeType": ..., "data": base64}`
  (`mediaType` is rejected). The model entry in the patch needs
  `input: [text, image]`.
- Settings are written into the prompt in plain words (cook every N days, M
  portions that keep that long, budget and time ranges with "no limit" when
  empty). Before, they were a raw JSON dump and the model ignored them.
- Recipes report `portions`. Sessions created before that have `null`.
- `PREFERENCES.md` is appended to every prompt and mounted read-only into the
  container. The shopping prompt no longer says to buy each item where it is
  cheapest, since that conflicts with the one-store preference.
- The page is split into five screens (plan, pick, shop, cook, rate). Plan and
  pick are one-way. Opening a session jumps to its first unfinished step.
- The progress bar is time-based (15s + 8s per recipe, +25s with live prices),
  since the agent reports no progress.

- Photos are no longer sent inline. The harness only hands the model a
  reference to inline images, which it then hunted for with several tool calls.
  Each run now gets its own folder `data/agent_workspace/run_<id>/` with copies
  of that request's photos (`photo_0.jpg`, ...), and the agent writes `out.json`
  there. The folder is deleted after the run. Before this, a shared workspace
  let the agent reuse an older run's answer and open other requests' photos.
- Where the time goes (inkling:free, ~60 output tokens/s): writing the JSON for
  3 recipes is ~2300 tokens, about 35s. The rest is tool steps of 1 to 3s each.
  The agent sometimes still rewrites the whole file or adds extra checks, so a
  3 recipe request takes anywhere from ~50s to ~115s.
- A small pixel runner game is shown under the progress bar while waiting.

## Known limitations

- Aldi and Giant Eagle render prices with JavaScript, so `curl` finds no
  prices. In the first test the agent tried 4 fetches and then returned
  prices marked `estimated`. Real prices need either a store API or a headless
  browser tool for the agent.
- Receipt photos are stored in `data/uploads/` only. No OCR.
- The agent runs with full access inside the container. Nothing stops it from
  reading `data/app.db` or other users' uploads if it goes looking, and once
  (when its photo folder was missing) it did. Real isolation needs the agent in
  its own container or under a separate Unix user.


