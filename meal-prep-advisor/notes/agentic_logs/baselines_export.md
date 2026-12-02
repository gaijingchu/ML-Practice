# Baselines export and system prompt

- **Copy Baselines rows** copies tab separated rows for the Main sheet of
  `context/Baselines.xlsx`, one per session with a chosen recipe.
- Columns A to L follow the sheet.
  - User comes from the new Name setting and User anon ID from User ID.
  - Scenario description is the craving text.
  - Baseline Method is `Meal Prep Advisor with {harness} and {model}`, using
    each session's saved identifiers for end-of-study collection.
  - Time-to-decision runs from clicking Suggest to clicking Cook this, both
    stamped by the server. It is written as M:SS, which the sheet reads as h:mm
    exactly like the baseline rows.
  - Grocery shopping time, meal prep time, price and nutritional value are
    blank. They are filled post hoc like for the baselines, price from the
    receipt.
  - Tastiness is the single post hoc taste rating on the Rate screen. It
    replaced the separate ratings after the first and the last meal.
  - Diet violation is the new 0/1 question on the Rate screen.
- Extra columns M to P are session_id, measured shop_min and cook_min and
  receipt_total. They need headers in the sheet.
- New session columns are added to an existing database at startup with
  `ALTER TABLE`. Sessions created before this change have no Name or decision
  timestamps, so both exports fail on them until the data is reset.
- `SYSTEM_PROMPT` in `app/agent.py` is put at the top of every agent prompt,
  since the harness SDK has no system prompt option. It states the seven
  metrics the app is evaluated on and that a plan must not lose on any of them.
  It asks for a single store unless the recipe is impossible otherwise.
- The plan screen has toggles for the Shop, Cook and Rate stages, marked as a
  test instance. The enabled stages are saved in the request as `stages` and
  drive the stepper and the Back and Next buttons. With Shop off, no shopping
  list is built, which skips one agent run.
- Rating buttons show their text labels, not only the number.
