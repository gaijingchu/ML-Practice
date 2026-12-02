# Blinded trial assignments

The Plan switch is a browser preference. On each trial Suggest, Flask samples
uniformly with replacement from the four supported model and harness pairs.
The saved request includes the assignment and a unique trial ID. The database
commits this row before the recipe call so an interrupted call is countable.
Each new Suggest draws again. Shopping and recipe reselection read the original
request, including its shared curl or estimated price method.

Only successful generations appear in participant history. The saved trial ID
controls blinding for session reads, updates, generation errors and CSV rows.
The local Flask command exports every trial assignment with its generation
status and available outcomes. Run it from the project directory:

```sh
docker compose exec -T app uv run --no-dev flask --app app.main export-trial-csv > trial-results.csv
```

Older sessions receive the default succeeded status during migration and keep
their historical configuration. The Baselines TSV keeps its 16 columns.

## Naive DeepSeek baseline arm

The Google Search baseline was dropped: raw search results can't be reshaped
into the same three-recipe layout without either revealing themselves as
search results or corrupting decision time, the very metric that baseline was
meant to measure.

A fifth trial combination, `(DEEPSEEK_SEARCH_MODEL, "deepseek")`, stands in as
the plain-chatbot baseline instead. `DEEPSEEK_SEARCH_MODEL` is
`deepseek/deepseek-v4.1-flash-1017`, the model behind DeepSeek's own free chat
UI, called through the DeepSeek Harness like any other arm so the output still
lands in a blinded `out.json`. Unlike every other arm, its prompt is just the
user's craving line and the output schema, built by
`NAIVE_RECOMMEND_PROMPT`: no advisor system prompt, no settings, no
`PREFERENCES.md`, no photos. `MealAgent.ask` skips that enrichment whenever
`model == DEEPSEEK_SEARCH_MODEL` and routes it through the harness the same
way as the free baseline model (plain `openrouter` provider, no reasoning
effort or output cap), since both are DeepSeek chat-completions models rather
than the Responses-style GPT arms.
