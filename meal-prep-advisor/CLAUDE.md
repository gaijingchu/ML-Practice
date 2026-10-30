# CLAUDE.md

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.



# Development Workflow

**Always use `uv run`, not python**.

```sh

# 1. Make changes.

# 2. Format and lint before committing.
uvx ruff format
uvx ruff check --fix
```

We've bundled common commands into a Makefile for convenience.

```sh
make format     # Format and lint
```

### Coding style:
- DO NOT write fail-safe code; everything has to be set in the config, and if it is missing or misconfigured, it has to fail 
- We need support only for what we are asking for; we don’t need to handle all possible use cases of the code
- Classes should have functions; it is good to use static/class methods
- Avoid writing hyper-short and specialized functions. We're fine with longer functions as long as they are clear and well-structured. For instance, if a function is doing multiple steps, it's better to have it as one function rather than breaking it down into multiple smaller functions that are only used once. This will help keep the code more organized and easier to read for others.
- For dictionaries, access the values using the keys instead of using the `get` method. This is to ensure that if there are any missing arguments, the code will fail, and we can catch them early.
- If you're writing code for checkpoint saving, make sure that they won't be saved in user's home. Usually we want them somewhere on the scratch partition, symlinked in the project folder (which usually sits in user's home). 


### Some style guidelines to follow:
- Line length limit is 88 columns. This applies to code, comments, and docstrings.
- Avoid local imports unless they are strictly necessary (e.g. circular imports).
- Tests should follow these principles:
  - Use functions and fixtures; do not use test classes.
  - Favor targeted, efficient tests over exhaustive edge-case coverage.
  - Prefer running individual tests rather than the full test suite to improve iteration speed.
- Read notes/ and README.md to get project specific information. Often it is possible to avoid unnecessarry work by just reading the documentation. 
- When introducing a new feature or changing substantially parts of the project, a note in `notes/` is needed. If the feature is just a bunch of changes, but is not large paradigm shift, then make a note in `notes/agentic_logs/`.
- Git commit messages can be at most 1 sentence. 

### Prohibited:
- It is strictly prohibited to use em-dashes in writing.
- Call variants of a method "arms".
- Unless strictly necessary, creating sentence structure with ";" or ":" is banned. Colon can only be used for enumeration.
- Adding claude as coauthor on git commits

### Remote work:
- Reuse SSH connections for repeated commands on the same host. Use the
  configured `rhea` and `babel` aliases, which enable SSH multiplexing.
- Do not open a new SSH connection for every command when a persistent
  multiplexed connection is available.
