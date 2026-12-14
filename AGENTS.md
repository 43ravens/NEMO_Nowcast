# AGENTS Instructions

## Project & Environment Overview
- **Repository:** Origin repository is on GitHub (`https://github.com/43ravens/NEMO_Nowcast`).
- **Package Manager:** This project strictly uses [Pixi](https://pixi.sh) for environment, dependency, and task management.
- **Python Version:** Managed via Pixi's `pyproject.toml` / `pixi.lock`.
- **GitHub CLI:** The GitHub CLI (`gh`) tool is included in the `dev` environment for use by agents.

## Execution Rules (Crucial)
1. **Never use raw global tools:** Do NOT execute direct `pip install`, `python`, `pytest`, or `conda` commands.
2. **Always use Pixi:**
   - Run Python scripts: `pixi run python <script.py>`
   - Add new dependencies: `pixi add <package_name>`
   - Add dev dependencies: `pixi add --feature dev <package_name>`
   - Execute project tasks: `pixi run <task_name>`
   - Check code formatting & linting: `pixi run -e dev lint`
   - Run test suite: `pixi run -e dev pytest` (extra arguments can be appended, e.g. `tests/test_config.py` for serial single-file debugging).
   - Consolidated code formatting check and test suite run: `pixi run -e dev check`
   - Build documentation: `pixi run -e docs docs`
   - Check documentation links: `pixi run -e docs linkcheck`
   - Run GitHub CLI commands: `pixi run -e dev gh <command>`

## Directory Layout
- `nemo_nowcast/`: Core application source code.
- `docs/`: Sphinx documentation.
- `tests/`: Pytest suite.
- `htmlcov/`: Generated HTML test coverage reports (excluded from git).
- `.pixi/`: Local Pixi environments (excluded from git and indexing).
- `pyproject.toml`: Canonical source of truth for dependencies and project tasks.
- `nemo_nowcast/fileutils.py` is vendored from [boltons](https://github.com/mahmoud/boltons) under BSD-3-Clause and should be left untouched.

## Code Style
- **Formatter & Linters:** Code formatting is enforced via [pre-commit](https://pre-commit.com/) hooks.
- Ensure any code changes conform to code formatting check before committing.
- This repo uses Sphinx/reStructuredText field lists (:arg ...:, :type ...:, :py:class:), not Google or NumPy style.
### Unit Tests
1. **Pytest Fixtures over Mocks**: Prefer `monkeypatch` and `tmp_path` fixtures over `unittest.mock.patch`
   decorators or context managers.
2. **Real File Operations in Tests**: Use `tmp_path` and real file creation/inspection instead of mocking
   `pathlib.Path.exists` and `pathlib.Path.open`.
3. **Autouse Fixtures**: Consolidate repetitive monkeypatching across test classes into class-level
   `@staticmethod` autouse fixtures.
4. **Callable Stubs**: Prefer named local `def` functions (not `lambda` expressions or
   `unittest.mock.Mock` instances) for `monkeypatch.setattr()` and simple return-value stubs.

## Changelog
- Update `docs/CHANGES.rst` whenever implementing a new feature or bug fix.
- Add entries as bullet items (`* ...`) under the top `(unreleased)` version heading;
  do not create a new release heading or modify previously released sections.
- Match the existing reStructuredText style: concise imperative phrasing (e.g., `Add ...`, `Fix ...`, `Change ...`)
  with reST inline markup (e.g., `` ``symbol`` ``, `:file:`path``) where appropriate.
- Skip changelog updates for non-user-facing or trivial changes (e.g., typo fixes, formatting-only edits, or internal test refactors).
- Run `pixi run -e docs docs` after editing `docs/CHANGES.rst` to verify reStructuredText syntax.

## Git Commits & Remote Actions
- **Committing:** Agents may commit changes automatically on their working branch once formatting checks and tests pass.
- **Confirmation required:** Wait for explicit user confirmation before pushing branches, opening a pull request, or deleting a worktree/branch.
- **Commit message format:**
  - Start with a short imperative sentence (≤50 characters, no period).
  - Leave a blank line.
  - Follow with a detailed explanation of 2–3 sentences maximum, or a bullet list.
  - Avoid overly verbose descriptions or unnecessary details.

## Git Branch & Worktree Workflow
Never commit or work directly on `main`. Always create a new, descriptively named branch
(e.g., `feature/auth-refactor`, `fix/data-loading`, `docs/readme-typo`) for every change:

- **Trivial changes** (e.g., typos, minor doc edits, small config tweaks): create and check out the new branch in the main checkout.
- **Non-trivial changes** (e.g., new features, bug fixes, complex refactors): a separate Git worktree is required:
  1. Create a new Git worktree and branch inside `.worktrees/` at the project root (e.g., `git worktree add -b <branch-name> .worktrees/<worktree-name>`).
  2. Run `pixi install -e dev` inside the worktree to set up its local environment.
  3. Run all tests, checks, and builds inside the worktree environment.
  4. After explicit user confirmation, remove the worktree and prune the branch once the task is merged or completed.

## Safety & Constraints
- **Lockfile Integrity:** Do not edit `pixi.lock` manually. If `pyproject.toml` changes, run `pixi install` to re-sync.
- **Environment Isolation:** Do not suggest creating global virtual environments (`venv` or `virtualenv`) or standard Conda environments.
