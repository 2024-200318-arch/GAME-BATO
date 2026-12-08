# Contributing to GAME BA'TO

Set up the game using the [Windows or macOS instructions](README.md#install-and-run). Plan work against the [development plan](GAME_BATO_DEVELOPMENT_PLAN.md).

## Access and accounts

The planned repository is [2024-200318-arch/GAME-BATO](https://github.com/2024-200318-arch/GAME-BATO). As soon as it is public, anyone can clone it. To push directly, ask the owner to invite your GitHub username. Accept the invitation while signed into that account. Contributors without write access can fork the repository and open pull requests from their forks.

Repository owners can invite teammates through **Settings → Collaborators → Add people**. Assign access only to actual teammates who need it. Keep `main` protected where available and require a pull request, one approval, and the Windows and macOS Pygame checks before merging. Force pushes and deletion of `main` should be disabled.

Set the commit identity for this checkout. Copy your no-reply address from GitHub's email settings if you want to keep your personal address private.

```sh
git config --local user.name "Your GitHub username"
git config --local user.email "Your GitHub no-reply email"
```

Open the cloned folder in VS Code or Codex and select the Python interpreter in your local `.venv`.

## Work on a branch

Before switching, inspect `git status`. Commit work you want to keep on its own branch, or temporarily use `git stash push -u` and apply the stash on the intended branch after switching.

```sh
git switch main
git pull --ff-only origin main
git switch -c feature/parking-lot
```

Use descriptive names such as `feature/player-animation`, `feature/captor-vision`, `feature/senate-hall`, `feature/game-ui`, `feature/audio`, `fix/collision`, `fix/detection`, or `docs/project-documentation`. Keep each branch centered on one task.

## Test, commit, and open a pull request

```sh
python PROTOTYPE/verify.py
git status --short
git add <changed-files>
git diff --cached --check
git diff --cached --stat
git commit -m "feat: implement assigned feature"
git push -u origin feature/parking-lot
```

Use your virtual environment's Python for the verification command. For visual or control changes, also play the affected scene in a desktop window and check a narrow and a wide window size. Useful commit prefixes include `feat:`, `fix:`, `assets:`, `docs:`, `test:`, and `refactor:`.

Open a pull request targeting `main`. Link the issue, explain the change, list commands and manual checks, and add screenshots for UI changes if they help the reviewer. Request a teammate's review. Address comments on the same branch and merge once it has the required approval and checks.

## Update a feature branch

From your feature branch, run `git fetch origin` and `git merge origin/main`. Inspect conflicts with `git status`, resolve them in the affected files, stage the resolutions, and run the tests before finishing the merge. To abandon an uncommitted merge, use `git merge --abort`. Push normally and avoid force-pushing shared branches.

## Report bugs and work with assets

Search existing GitHub Issues before filing a new one. Include your OS, Python and Pygame versions, steps to reproduce, the expected and actual behavior, and relevant logs or screenshots with personal paths removed. Use labels such as `feature`, `bug`, `assets`, `documentation`, `testing`, and `priority-high`, `priority-medium`, or `priority-low`.

Confirm that new artwork, fonts, and audio can be publicly distributed. Record their origin and keep the original files where practical. Review the staged diff for credentials, private files, personal saves, and unrelated output before committing.
