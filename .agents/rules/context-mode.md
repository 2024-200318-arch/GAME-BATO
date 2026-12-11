# GAME BA'TO Context Mode Rules

When the `context-mode` MCP server is available in **GAME BA'TO** (`GAME-BATO`):

- Query indexed project docs (`GAME_BATO_DEVELOPMENT_PLAN.md`, `PROTOTYPE/README.md`, `CONTRIBUTING.md`, `README.md`, `AGENTS.md`) with `ctx_search` before re-reading large markdown files in full, and re-index updated docs with `ctx_index`.
- Run verbose diagnostics, multi-asset Pygame inspections (`SDL_VIDEODRIVER=dummy .venv/bin/python ...`), and large log/git queries through `ctx_execute` or `ctx_batch`, printing only concise results.
- Keep `context.db` and runtime journals outside Git (`~/.context-mode` or gitignored `.context-mode/`); never commit personal runtime data.
