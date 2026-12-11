---
name: game-bato-context-mode
description: Project workflow for using Context Mode (ctx_execute, ctx_batch, ctx_index, ctx_search, ctx_stats) in GAME BA'TO to index game design docs, run PROTOTYPE/verify.py, and perform headless Pygame surface, asset, and collision audits without bloating the context window.
---

# GAME BA'TO Context Mode Workflows

Use these project-specific patterns with the `context-mode` MCP server when working on **GAME BA'TO** (`GAME-BATO`).

## 1. Index & Search Project Documentation

Keep `GAME_BATO_DEVELOPMENT_PLAN.md`, `PROTOTYPE/README.md`, `CONTRIBUTING.md`, `README.md`, and `AGENTS.md` indexed in the local FTS5 database (`~/.context-mode`) and query specific requirements instead of re-reading full documents repeatedly:

- **Index/Refresh docs** (`ctx_index`):
  - `{"path": "GAME_BATO_DEVELOPMENT_PLAN.md"}`
  - `{"path": "PROTOTYPE/README.md"}`
  - `{"path": "CONTRIBUTING.md"}`
  - `{"path": "README.md"}`
  - `{"path": "AGENTS.md"}`
- **Query requirements** (`ctx_search`):
  - `{"queries": ["Parking Lot guard dog patrol", "TOP SECRET document collection"]}`

## 2. Run Automated Verification Cleanly (`ctx_execute`)

Always use the project virtualenv `.venv/bin/python` (which provides `pygame-ce`) when executing `PROTOTYPE/verify.py` or headless Pygame checks through `ctx_execute`:

```json
{
  "language": "shell",
  "code": "SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python PROTOTYPE/verify.py",
  "intent": "pass or fail summary and any traceback"
}
```

## 3. Headless Pygame Asset, Alpha & Collision Audits (`ctx_execute`)

When inspecting PNG dimensions, alpha channels, bounding boxes, or level collision geometry across `PROTOTYPE/assets/` and `PROTOTYPE/level_data.py`, run a short script via `.venv/bin/python` inside `ctx_execute` and print only compact JSON or summary lines:

```json
{
  "language": "shell",
  "code": "SDL_VIDEODRIVER=dummy .venv/bin/python -c 'import glob, pygame as pg; pg.init(); pg.display.set_mode((1,1)); files=sorted(glob.glob(\"PROTOTYPE/assets/**/*.png\", recursive=True)); print(f\"PNG count: {len(files)}\"); [print(f, pg.image.load(f).get_size(), bool(pg.image.load(f).get_masks()[3])) for f in files]'"
}
```

## 4. Multi-Command Repository Status & Audit (`ctx_batch`)

Gather git status, recent commits, and verification status in a single indexed call:

```json
{
  "commands": [
    "git status --short --branch",
    "git log --oneline -8",
    "SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python PROTOTYPE/verify.py"
  ],
  "queries": ["branch modified files", "recent commits", "verification passed failed"]
}
```

## 5. Privacy & Repository Hygiene

- Context Mode stores its SQLite FTS5 database outside the repo under `~/.context-mode/projects/<projectKey>/context.db` (and `.context-mode/` is gitignored).
- Never commit local runtime databases, session journals, or `progress.json` files to `GAME-BATO`.
