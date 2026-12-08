# GAME BA'TO Repository Instructions

## Identity and scope

- Use the official game title GAME BA'TO. The official public GitHub repository is `GAME-BATO`, with `main` as its primary branch.
- Use Python and Pygame. Follow [GAME_BATO_DEVELOPMENT_PLAN.md](GAME_BATO_DEVELOPMENT_PLAN.md) as the primary development reference and [CONTRIBUTING.md](CONTRIBUTING.md) for collaboration.
- Inspect existing code, assets, configuration, and tests before editing. Keep changes scoped to the request and reuse existing systems. Keep modules readable and dependencies minimal.
- Support Windows and macOS. Resolve asset paths relative to the project with cross-platform paths and exact filename capitalization.

## Gameplay and assets

- Preserve working gameplay, original graphical assets, and the smooth 2D cartoon top-down style.
- Preserve eight-directional movement, existing character animations, captor AI and vision, TOP SECRET document collection, level progression, and save behavior.
- Keep prototype asset directories stable. Verify how files are used before moving or replacing them. Keep the existing Python and Pygame implementation as the game engine.

## Verification and collaboration

- Test changes before committing. Start with `python PROTOTYPE/verify.py` and launch `python PROTOTYPE/main.py` when behavior or visuals change.
- Describe changed files, verification actually performed, and known limitations. Mark features implemented only when verified.
- Use feature branches and reviewed pull requests for ordinary development. Keep direct pushes to `main` for authorized repository setup or maintenance.
- Never commit secrets, credentials, or personal runtime data. Upload only public-distribution assets cleared by the rights holder.
- Change repository visibility only with the project owner's approval. Never force-push or rewrite shared Git history.
