# Development

## Prerequisites

- Python **3.14** (see `pyproject.toml` `requires-python`)
- Node **24 LTS** (see `frontend/package.json` `engines.node`)
- [`uv`](https://docs.astral.sh/uv/) for Python deps + venv
- [`just`](https://github.com/casey/just) for the task runner (optional but recommended)
- Docker (for the local stack: app + frontend + Jaeger)

## First-time setup

```sh
git clone https://github.com/constk/harness-python-react.git
cd harness-python-react

# Backend deps + venv
uv sync --extra dev

# Pre-commit hooks (commit-msg + pre-commit stages)
uv run pre-commit install --hook-type pre-commit --hook-type commit-msg

# Frontend deps
cd frontend && npm ci && cd ..
```

## Running the stack

```sh
docker compose up
```

- Backend: <http://localhost:8000/api/v1/health>
- Frontend (Vite dev server with HMR): <http://localhost:5173>
- Jaeger UI: <http://localhost:16686>

For backend-only iteration without Docker:

```sh
uv run uvicorn src.api.main:app --reload --port 8000
```

For frontend-only iteration:

```sh
cd frontend && npm run dev
```

## The justfile

`just` (no args) lists every recipe. The most-used:

| Recipe | What it runs |
|---|---|
| `just lint` | `ruff check .` + `ruff format --check .` |
| `just typecheck` | `mypy --strict src/ tests/` |
| `just test` | `pytest tests/ -m "not integration"` |
| `just architecture` | `lint-imports` |
| `just check` | `lint typecheck architecture test` (the pre-push gate) |
| `just frontend-check` | `npm run lint && format:check && check && test` |
| `just docker-build` | Builds `harness-python-react:dev` for sanity checks |

Every recipe uses `uv run --frozen` — bare `uv run` silently re-resolves when `pyproject.toml` drifts from `uv.lock`; `--frozen` aborts loudly instead.

## Branching

```
        main  ◄── release PR ◄── develop ◄── feat/123-short-name
                                          ◄── fix/124-bug-name
                                          ◄── chore/125-config-change
```

- `main` is protected: every required CI context must pass + 1 review + commit-type sync + branch-protection sync.
- `develop` is the integration branch; same gates as `main` minus a strictness flag (`strict: false` so PRs don't need rebases).
- Feature branches are short-lived and named `<type>/<issue-number>-<kebab-title>` — agent-authored branches included.
- Head branches are deleted automatically on merge (repo setting *Automatically delete head branches*).
- Optional Beads queues can mirror GitHub issues for local execution, but GitHub remains the source of truth for requirements, PR linkage, and closure. See `docs/BEADS.md`.

## Agent commit identity

Most commits in this repo are written by LLM coding agents under the
maintainer's direction; the README's [How this was built](../README.md#how-this-was-built)
section says so. Commits are nonetheless *authored* as the maintainer, because
the maintainer directs and is accountable for every agent change that merges.

Hosted Cursor Cloud Agents author as `Cursor Agent <cursoragent@cursor.com>` by
platform default (no dashboard toggle to make the session owner the primary
author). Squash-merging rewrites the *primary* author to the merger, but GitHub
still credits `Co-authored-by: Cursor Agent <…>` trailers that the squash
preserves from the PR commits.

**Policy for this repo (going forward):**

1. Remap repo-local git identity to the first `[project].authors` entry in
   `pyproject.toml` before any agent commit:

   ```sh
   python .claude/hooks/set_git_identity.py
   ```

   Claude Code `SessionStart` runs this automatically; Cursor Cloud agents must
   follow `.cursor/rules/git-commit-identity.mdc`.
2. Keep squash-merge for feature PRs so `main` / `develop` primary authors stay
   human.
3. Existing `Co-authored-by: Cursor Agent` trailers on already-merged commits
   remain; GitHub may keep showing cursoragent until/unless history is rewritten
   (we are not rewriting). New merges should stop adding that trailer.

Tradeoff: Cloud Agent commits are HSM-signed as Cursor Agent. After remapping
the author email, GitHub may show those commits as **Unverified**. That is an
accepted cost of maintainer attribution; agent authorship is disclosed in the
README rather than in each commit.

Forks: update `[project].authors` — the helper and rule both read from there.

## Commit messages

Seven allowed prefixes (enforced in three places — `[tool.commitizen]`, `pr-title.yml`, `check_commit_types.py`):

- `feat:` — new capability
- `fix:` — bug fix
- `docs:` — documentation only
- `test:` — tests / eval-harness changes
- `refactor:` — internal change with no behaviour delta
- `chore:` — tooling, deps, infra
- `release:` — `develop → main` release PRs only

Subject is **lowercase after the colon** (Title Case is rejected unless it's an all-caps initialism).

## CI pipeline (`.github/workflows/`)

| Workflow | Triggers | Required? |
|---|---|---|
| `ci.yml` | push/PR to develop+main | Yes — backend + frontend gates + meta-gates + version/action/tests audits |
| `security.yml` | push/PR + weekly schedule | Yes — 4 jobs (gitleaks, pip-audit, npm audit, trivy) |
| `pr-title.yml` | PR open/edit/sync | Yes — conventional-commit lint |
| `release.yml` | merged `release:` → main, tag `v*.*.*`, or dispatch | No — auto-tags + publishes via softprops |
| `release-drafter.yml` | push to main + PR label events | No — keeps a draft while PRs merge |
| `branch-protection.yml` | weekly + push to .github/branch-protection/** | No |
| `artifact-cleanup.yml` | weekly | No |
| `eval-nightly.yml` | `workflow_dispatch` only by default | No |
| `codeql.yml` | `workflow_dispatch` only (placeholder) | No |
| `pin-freshness-audit.yml` | weekly + `workflow_dispatch` | No — async second layer of action-pinning policy |
| `changelog-rollup.yml` | after `release.yml` succeeds + `workflow_dispatch` | No — opens a `chore: roll up CHANGELOG …` PR against develop |
| `changelog-prestage.yml` | `workflow_dispatch` only | No — operator-triggered before opening the release PR (closes the same-line CHANGELOG conflict class) |

### Action-pinning policy

Audited by the `Action pinning audit` CI job (`.github/scripts/check_action_pins.py`). Three buckets:

- **First-party** (`actions/*`, `github/*`) — pin to **major tag** (`@v4`). SHA + trailing `# vN.M.P` comment also accepted; that's the form used in elevated-permissions workflows (release, branch-protection).
- **`astral-sh/setup-uv`** — pin to **latest patch tag** (`@v8.0.0`) or SHA. astral-sh does not publish a floating major tag for v8; `@v8` would not resolve.
- **Third-party** (anything else) — pin to a **40-hex-char SHA** with a trailing `# vN.M.P` comment naming the resolved tag. A moving branch in a supply-chain workflow defeats the point of the scan.

When bumping a third-party action, update the SHA *and* the trailing comment in the same PR. Dependabot's `github-actions` ecosystem opens those PRs automatically.

A second layer runs out-of-band: `.github/workflows/pin-freshness-audit.yml` (weekly Monday 06:00 UTC + `workflow_dispatch`) re-resolves every pin against `api.github.com`. It catches the silently-deprecated-tag class — a tag pin that no longer resolves, or a SHA pin whose documented `# vN.M.P` tag has been re-tagged upstream. Default warn-only with an auto-filed `harness,security` issue (deduped: comments on / retitles the existing open issue instead of opening a new one each week); `PIN_FRESHNESS_STRICT=1` (workflow_dispatch input) escalates to a hard failure. Where the on-PR `Action pinning audit` checks pin **shape**, this checks pin **freshness** — separate failure classes.

### Version-bump policy

Audited by the `Version bump check` CI job (`.github/scripts/check_version_bump.py`). The version moves **once per release cycle**, not once per PR: `[project] version` in `pyproject.toml` (and the matching `[[package]]` block in `uv.lock`) must be strictly ahead of the newest `vX.Y.Z` tag whenever a PR changes what ships. Usually the post-release rollup PR does that bump, and every later PR in the cycle passes without touching the version.

A PR changes what ships — and so needs the version ahead of the last release — when any of these hold:

- its title type is `feat:`, `fix:` or `refactor:`;
- it touches `src/`, `frontend/src/`, `frontend/public/`, any `Dockerfile*`, `uv.lock`, `frontend/package*.json`, `frontend/index.html` or `frontend/vite.config.ts`;
- it changes the `[project]` table of `pyproject.toml` (dependencies, `requires-python`, …) other than `version`.

`docs:`, `chore:` and `test:` PRs that touch none of those pass without a bump. Dependabot PRs are exempt while every file they change is under `.github/` (Dependabot cannot hand-edit `pyproject.toml` + `uv.lock`); a human commit that adds runtime changes to a Dependabot branch puts it back under the normal rules.

Direction follows commitizen's `bump_map` in `pyproject.toml`: a `feat:` PR needs MAJOR.MINOR ahead of the last release (so a cycle that only bumped PATCH must bump MINOR before a feature lands); `fix:`/`refactor:` and path-triggered bumps need any increase. `release:` PRs skip the requirement (the dev version IS the release version) but must still be ahead of the newest tag, so a cycle with nothing to ship can't re-release an existing tag. The head version must be plain `X.Y.Z` (no pre-release or post-release suffix) or the gate errors. With no release tag in the checkout, it falls back to "differs from the base branch".

The `uv.lock` self-version is hand-edited (one line); avoid `uv lock` mid-PR because it would re-resolve transitive deps and pull in unintended upgrades. The `Version bump check` gate enforces both halves.

### Creating a release

The release flow chains four workflows and one script:

1. **Pre-stage CHANGELOG** (`changelog-prestage.yml`, manual dispatch) — pass the new tag (e.g. `v0.3.0`); the workflow opens a `chore: pre-stage CHANGELOG …` PR against develop that merges `origin/main` into the branch and inserts the new `## [<version>] - <date>` heading + footer compare-link. Merge that PR.
2. **Open the release PR** — `release: vX.Y.Z` from `develop` → `main`. Conflict-free now that develop has main's CHANGELOG shape. Merge with `gh pr merge --merge` once green (four-eyes), or `--admin --merge` when solo — see CONTRIBUTING.md.
3. **`release.yml`** (on the merged `release:` PR) creates the `vX.Y.Z` tag, builds the image, pushes to GHCR, generates the CycloneDX SBOM, and publishes the GitHub Release via softprops (`body_path` = Keep-a-Changelog section prepend + `generate_release_notes`). Same-job tag+publish avoids the `GITHUB_TOKEN` “tag push does not start other workflows” trap. Manual `git tag` / tag-push and `workflow_dispatch` remain for replay.
4. **`changelog-rollup.yml`** runs after Release succeeds (tag-push via `workflow_run`; PR-merge via explicit dispatch with the tag) and opens a `chore: roll up CHANGELOG …` PR against develop that bumps `pyproject.toml` + `uv.lock` PATCH (so develop's `[Unreleased]` section can accumulate again).

`release-drafter.yml` continues to maintain a draft on `main` while PRs merge (commitizen / PR-title categories). softprops owns the published Release body.

### Release automation auth (required for auto-PRs)

`changelog-prestage.yml` and `changelog-rollup.yml` call `gh pr create` with
`secrets.RELEASE_BOT_TOKEN || secrets.GITHUB_TOKEN`. Two knobs matter:

1. **Allow Actions to open PRs (required if you rely on `GITHUB_TOKEN`).**
   Repo **Settings → Actions → General → Workflow permissions** → enable
   **“Allow GitHub Actions to create and approve pull requests”** → Save.
   Without this, Actions can push the rollup/prestage branch but `gh pr create`
   fails with *“GitHub Actions is not permitted to create or approve pull
   requests”* (the v0.2.25 rollup failure mode).

2. **`RELEASE_BOT_TOKEN` (optional, recommended).**
   A fine-grained PAT (or classic PAT) stored as a repo Actions secret named
   `RELEASE_BOT_TOKEN`, with at least **Contents: Read and write** and
   **Pull requests: Read and write** on this repository.
   Why bother: pushes authenticated as `GITHUB_TOKEN` do not fire
   `pull_request` workflows on the auto-opened PR, so CI stays idle until a
   human pushes. A non-`GITHUB_TOKEN` identity makes the auto-PR’s CI matrix
   run immediately.

Minimum viable: toggle (1). Best: (1) + (2).

**Verify**

- Confirm the Actions create-and-approve-PRs toggle is enabled (required when
  `gh pr create` falls back to `GITHUB_TOKEN`).
- Confirm the `RELEASE_BOT_TOKEN` secret exists when you want CI to run on
  auto-PR creation (without it, `GITHUB_TOKEN` pushes leave CI idle until a
  human push).

The shared script is `.github/scripts/rollup_changelog.py`:

- `rollup_changelog.py --tag vX.Y.Z --prior-tag vA.B.C --date YYYY-MM-DD` — full rollup (CHANGELOG edits + version bump). Used by `changelog-rollup.yml` post-release.
- `rollup_changelog.py … --no-bump` — CHANGELOG edits only. Used by `changelog-prestage.yml` pre-release.

### Testing policy

Audited by the `Tests required` CI job (`.github/scripts/check_tests_present.py`). `feat:` and `fix:` PRs that touch `src/` MUST also touch `tests/`. Other prefixes get a `::warning::` if `src/` is touched without tests but don't block. The 75 % coverage gate alone doesn't catch behaviour-change-without-test (a single new line on already-covered code can pass), which is why this is a separate axis.

## Local agent hook setup

The `.claude/hooks/` scripts enforce the harness from the LLM-coder side: blocking `--no-verify`, scanning staged diffs for secrets, formatting after every Write/Edit. Opt in by copying the example settings file:

```sh
cp .claude/settings.local.json.example .claude/settings.local.json
```

The example wires:

- `PreToolUse:Bash` → `pretooluse_bash.py` (forbidden-flag blocker + secret scan + audit log)
- `PostToolUse:Write|Edit` → `posttooluse_writeedit.py` (ruff / prettier on touched files)
- `SessionStart:startup|resume` → `sessionstart.py` (injects current branch + `git status --short` as session context)

`.claude/settings.local.json` and `.claude/bash-log.txt` are gitignored — your local config never ships.

## Pre-commit setup

`uv run pre-commit install --hook-type pre-commit --hook-type commit-msg` wires both stages. The hooks:

1. Ruff (lint + format auto-fix)
2. Generic hygiene (YAML/TOML/JSON parse, merge conflicts, large files >500 KB, trailing whitespace, EOF, line endings)
3. Gitleaks (secret scan)
4. Commitizen (conventional-commit lint at `commit-msg`)
5. Local mypy `--strict` against the project's uv env

`pre-commit run --all-files` runs the full suite against every file — the same job CI runs.

## Branch-protection sync setup

The `branch-protection.yml` workflow needs a `BRANCH_PROTECTION_TOKEN` secret with `admin:repo` scope on this repo. The default `GITHUB_TOKEN` cannot edit branch protection on the repo it runs in. Create a fine-grained PAT scoped to this repo only.
