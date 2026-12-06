# harness-python-react

[![CI](https://github.com/constk/harness-python-react/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/constk/harness-python-react/actions/workflows/ci.yml)
[![Security](https://github.com/constk/harness-python-react/actions/workflows/security.yml/badge.svg?branch=develop)](https://github.com/constk/harness-python-react/actions/workflows/security.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/)
[![Node 24 LTS](https://img.shields.io/badge/node-24%20LTS-43853d.svg)](https://nodejs.org/)
[![React 19.2](https://img.shields.io/badge/react-19.2-61dafb.svg)](https://react.dev/)
[![Coverage 98%](https://img.shields.io/badge/coverage-98%25-brightgreen.svg)](docs/HARNESS.md)

> Production-grade SDLC harness for human–LLM coding collaborations — keeping quality consistent regardless of who shipped the code. Python (FastAPI) + Vite/React/TypeScript, with every gate (lint, types, architecture, security, eval) enforced mechanically in CI, not by discipline. Most of this repo was itself written by LLM coding agents under maintainer direction — see [How this was built](#how-this-was-built).

## What ships

- **Backend:** Python 3.14, FastAPI, Pydantic v2 (`StrictModel` base), `uv` deps, OpenTelemetry SDK + OTLP exporter, structured JSON logs, generic tool-registry pattern.
- **Frontend:** Node 24 LTS, React 19.2, Vite 8, TypeScript strict, ESLint 10 flat config, Prettier, Vitest + jsdom + Testing Library.
- **Eval harness:** provider-agnostic runner + LLM-judge `Protocol`, three tolerance modes (exact / numeric / semantic), one example golden case, nightly workflow (disabled by default).
- **CI:** 21 required status checks across `ci.yml` (lint/format, mypy strict, unit tests, coverage, import-linter architecture, pre-commit, frontend build, frontend quality, branch-protection sync, commit-type sync, version/action/tests/docs audits) + `security.yml` (gitleaks, pip-audit, npm audit, trivy) + PR-title lint.
- **Release:** merging a `release: vX.Y.Z` PR into `main` tags it, builds the image, pushes to `ghcr.io`, generates a CycloneDX SBOM, and publishes the GitHub Release (CHANGELOG section + generated notes); a follow-up PR rolls the CHANGELOG forward on `develop`.
- **Agent integration:** `.claude/hooks/` (forbidden-flag blocker, secret scan, formatter dispatch, SessionStart context) + six auto-activating skills (architect / code-reviewer / devops / frontend / qa-engineer / technical-writer).
- **Issue execution:** GitHub Issues remain the external source of truth; optional Beads guidance adds a local dependency-aware execution queue without changing issue closure authority.
- **Docker:** multi-stage Dockerfile (non-root, healthcheck), `docker compose up` boots app + frontend + Jaeger.

## Quickstart

```sh
git clone https://github.com/constk/harness-python-react.git
cd harness-python-react

uv sync --extra dev
uv run pre-commit install --hook-type pre-commit --hook-type commit-msg
(cd frontend && npm ci)

docker compose up   # backend :8000, frontend :5173, Jaeger :16686
```

The pre-push gate is `just check` (= ruff + mypy + import-linter + pytest). For frontend changes add `just frontend-check`.

## Screenshots

### `just check` — local pre-push gate

Output as of v0.3.7-dev, 2026-12-07 AEDT (dated snapshot; numbers grow as the repo does):

```text
$ uv run --frozen ruff check .
All checks passed!

$ uv run --frozen ruff format --check .
67 files already formatted

$ uv run --frozen mypy --strict src/ tests/
Success: no issues found in 49 source files

$ uv run --frozen lint-imports
Analyzed 26 files, 15 dependencies.

src layers flow one-way (api/eval -> agent -> tools -> data -> observability ->
models) KEPT
src.models depends on nothing in src/ KEPT

Contracts: 2 kept, 0 broken.

$ uv run --frozen pytest tests/ --cov=src --cov-report=term
======================== 288 passed, 1 warning in 0.42s ========================
TOTAL                             221      3    99%
Required test coverage of 75.0% reached. Total coverage: 98.64%
```

### CI on a sample PR

A sample PR from when `ci.yml` had ten jobs (eight backend + two frontend), all green — screenshot from 2026-04, kept for the layout. The required set has since grown to 21 checks; the CI badge above shows the live state.

![CI status](docs/images/ci-green.png)

The four security-workflow jobs (gitleaks, pip-audit, npm audit, trivy) gate every PR alongside this set; see the [Security workflow runs](https://github.com/constk/harness-python-react/actions/workflows/security.yml).

### Hello page (`npm run dev` / `docker compose up`)

The scaffold's React page hits `/api/v1/health` on load and renders the version + status badge. The Vite dev server proxies `/api/*` to the FastAPI backend (target overridable via `VITE_API_PROXY_TARGET`):

![Hello page](docs/images/hello-page.png)

### Jaeger trace (`docker compose up` + `/api/v1/health`)

The full stack — backend, frontend, Jaeger collector — boots with `docker compose up`. Hitting `/api/v1/health` once produces an OpenTelemetry trace exported via OTLP/gRPC; the trace is visible at <http://localhost:16686> under the `harness-python-react` service. The FastAPI server span `GET /api/v1/health` is the root; the handler runs in a child `agent_span("api.health")` whose only attribute is `code.function.name`, a key taken from the constants at the top of [`src/observability/spans.py`](src/observability/spans.py).

![Jaeger trace — span timeline for GET /api/v1/health](docs/images/jaeger-trace.png)

## Why a harness

The differentiator isn't the scaffold — it's that every layer of the pipeline catches a different failure class **without relying on the human or LLM coder remembering to run anything**. The same posture protects code regardless of who wrote it.

> **Example.** An agent added `from src.tools import ...` inside `src.models` for type reuse. `lint-imports` failed CI — the `src.models depends on nothing in src/` contract broke — and pointed the next iteration at [`docs/BOUNDARIES.md`](docs/BOUNDARIES.md). The type moved into `src.models` instead. Never shipped.

**Try it yourself:** [`DEMO.md`](DEMO.md) — ~60s reverse-import → `lint-imports` fail → fix → green, plus a planted-defects table across gates.

**So what.** `develop` requires **21** status checks (contexts in [`.github/branch-protection/develop.json`](.github/branch-protection/develop.json)). A planted-defects pass caught **5/5** deliberate mistakes (architecture, mypy, StrictModel unit test, ruff check, ruff format) — see [`DEMO.md`](DEMO.md). The weekly scheduled [`security.yml`](https://github.com/constk/harness-python-react/actions/workflows/security.yml?query=event%3Aschedule) re-scan showed why it exists: from 2026-06-22 to 2026-10-19 it failed **18** weeks in a row on `main` with the same three jobs red (`Python deps (pip-audit)`, `Frontend deps (npm audit)`, `Container image scan (trivy)`), keeping stale dependencies visible until [#126](https://github.com/constk/harness-python-react/pull/126) bumped them on 2026-12-04. The Security badge above shows the live state.

**Maintainers.** [`@constk`](https://github.com/constk) is the only maintainer. With no second reviewer available, PRs are admin-merged — the standing solo path in [`CONTRIBUTING.md`](CONTRIBUTING.md#solo-maintainer-merge-policy) (`enforce_admins: false`). Every merge so far has been an admin-merge with no approving review. Most landed on green checks; the early bootstrap PRs (#29–#41, #44) predate CI, a few (#45, #50, #58, #86) were merged over red checks, #136 with a check still pending, and #138 (a bot-opened changelog rollup) ran no CI. Four-eyes review applies once a second write collaborator joins. Collaborators are welcome via issue or PR.

**Reflections:** [`LEARNING.md`](LEARNING.md) — what surprised me building the harness, which gate pays rent, and what a v2 would change.

See [`docs/HARNESS.md`](docs/HARNESS.md) for the full umbrella. Highlights:

- **Pydantic `StrictModel` everywhere a contract crosses a seam** (rejects unknown keys at construction).
- **`import-linter` enforces one-way layer flow** (`api | eval → agent → tools → data → observability → models`).
- **Three independent secret scans** (PreToolUse hook → pre-commit gitleaks → CI gitleaks).
- **Two meta-gates** that catch *drift in the gates themselves*: `Branch-protection contexts sync` (workflow jobs vs branch-protection JSON) and `Commit-type sync` (commitizen schema vs PR-title allowlist).
- **CycloneDX SBOM attached to every release** for supply-chain attestation.

## Track record

**Snapshot as of v0.3.6 (December 2026): 86 merged PRs since April, excluding Dependabot and debugging branches. 17 were held by at least one gate before they could merge.**

## How this was built

Most of the code and docs here were written by LLM coding agents — Cursor Cloud Agents and Claude Code — working under the maintainer's direction. The human part: deciding what to build, writing or approving each spec (a GitHub Issue), reviewing diffs and the agent review fleet's verdicts, owning the gates, and making every merge and release call. That split is the point of the harness: agent-written code clears the same mechanical bar as anything else.

Provenance is visible, not hidden:

- **Branches.** Agent work lands through ordinary PRs on `<type>/<issue>-<title>` branches like any other change, with `Closes #<issue>` and the same required checks. Agent PRs used `cursor/*` branch names until 2026-12-06; those remain visible in the PR history.
- **Commit author.** Commits are authored as the maintainer by design: [`.claude/hooks/set_git_identity.py`](.claude/hooks/set_git_identity.py) (Claude Code `SessionStart`) and [`.cursor/rules/git-commit-identity.mdc`](.cursor/rules/git-commit-identity.mdc) set repo-local git identity from `[project].authors`. The maintainer is accountable for everything merged; this section is the disclosure that agents wrote most of it.
- **Reviews.** An agent review fleet (code reviewer, test runner, security auditor) — external tooling run by the maintainer, not part of this repo or its CI — has reviewed many PRs before merge. Its token can't post formal GitHub reviews, so where verdicts are recorded they're in the PR description (e.g. [#140](https://github.com/constk/harness-python-react/pull/140), [#166](https://github.com/constk/harness-python-react/pull/166)), not as approvals — see **Maintainers** above.

## Documentation

| File | Purpose |
|---|---|
| [`DEMO.md`](DEMO.md) | 60s gate walkthrough + planted-defects table |
| [`LEARNING.md`](LEARNING.md) | Short design reflections (surprise / high-value gate / v2) |
| [`docs/HARNESS.md`](docs/HARNESS.md) | Umbrella: every control + where it lives |
| [`docs/INVARIANTS.md`](docs/INVARIANTS.md) | The numbered load-bearing rules |
| [`docs/BOUNDARIES.md`](docs/BOUNDARIES.md) | Module layering + the import-linter contracts |
| [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) | Local setup, branching, justfile, CI |
| [`docs/EVAL_HARNESS.md`](docs/EVAL_HARNESS.md) | Eval flywheel + opt-in for the nightly workflow |
| [`docs/BEADS.md`](docs/BEADS.md) | Optional local Beads queue layered under GitHub Issues |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Threat model + defence-in-depth map |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Scaffold-level component view |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Branching, commit format, PR flow |
| [`CLAUDE.md`](CLAUDE.md) | Agent-facing project instructions |

## Versions

Verified April 2026 (`endoflife.date`):

| Layer | Version | Sunset |
|---|---|---|
| Python | 3.14.4 | active feature release |
| Node LTS | 24.15.0 | through 2028-04-30 |
| React | 19.2.5 | current stable |
| Vite | 8.x | current stable |
| TypeScript | 6.x | current stable |

Bump together (Python in `pyproject.toml`, Node in `frontend/package.json`, both in `Dockerfile` + the CI matrix). Document the bump in `docs/DEVELOPMENT.md`.

## License

[MIT](LICENSE).
