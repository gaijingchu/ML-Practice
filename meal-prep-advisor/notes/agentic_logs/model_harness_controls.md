# Model and harness comparisons

Each plan saves the exact OpenRouter model ID, harness and lookup method in
the session request. Compare the harnesses with estimates or curl on both,
then change only the Codex lookup method to compare curl with rendered pages.
The browser starts with a fresh profile for each call. A price from a local
product page carries a URL and quoted package price in the saved item.

The CSV generation times include runtime startup, tool calls and output
validation. The existing decision timer still runs from Suggest to Cook this.
Historical rows get their original Inkling configuration when read. The
baseline spreadsheet keeps its 16 columns.

DeepSeek Harness 0.2.1rc2 accepts a per-call output budget. A loopback endpoint
applies the same budget to Codex CLI 0.170.0. The original 4,096-token budget
truncated a Luna recommendation. Both harnesses now default to 32,768 and can
assemble long answers from several tool calls. Each completed GPT stage records
its own cap, including when a shopping list is generated after a budget change.
