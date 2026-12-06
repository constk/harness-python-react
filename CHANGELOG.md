# Changelog

All notable changes to this project will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project adheres to [Semantic Versioning](https://semver.org/).

Future entries are drafted automatically by [release-drafter](.github/release-drafter.yml) on every merge to `main`. After a release tag is cut, the post-release rollup workflow (`.github/workflows/changelog-rollup.yml`) opens a PR that moves the `[Unreleased]` block under a versioned heading and bumps `pyproject.toml` + `uv.lock` to the next PATCH. Categories map to conventional-commit prefixes:

- `feat:` → **Features**
- `fix:` → **Fixes**
- `chore:` / `docs:` / `refactor:` / `test:` / `release:` → **Housekeeping**

## [Unreleased]

### Fixes

- `Version bump check` now requires one bump per release cycle instead of one per PR: a PR that changes what ships (`feat`/`fix`/`refactor`, runtime paths, or the `[project]` table) must carry a version ahead of the newest `vX.Y.Z` tag; docs/chore/test PRs pass without bumping. Dependabot PRs touching only `.github/` are exempt, and Dependabot github-actions updates are grouped into one weekly PR.
- FastAPI server spans were never emitted: `instrument_fastapi(app)` ran inside `lifespan`, after Starlette had already built the middleware stack. It now runs at module import. The `/api/v1/health` and `/api/v1/echo` handlers run in child `agent_span("api.*")` spans keyed on the semconv `code.function.name`. Server spans record URLs without their query string (client input such as `?msg=` never reaches the trace backend), Jaeger's ports bind to `127.0.0.1` in `docker-compose.yml`, and `OTEL_EXPORTER=none` disables export (the test suite sets it).

## [0.3.6] - 2026-12-06

### Housekeeping

- Env-sanitize remaining expression→shell interpolations in `artifact-cleanup.yml`.
- Solo-maintainer merge UX: `require_code_owner_reviews: false` + documented peer-review vs admin-merge path.
- RELEASE_BOT_TOKEN / Actions create-PR verification checklist in docs.
- Jaeger UI trace screenshot wired into README/DEMO; Dependabot `github-actions` weekly pin bumps.

## [0.3.0] - 2026-12-05

### Added

- Auto-tag + publish on merged `release:` → `main` via softprops/action-gh-release (Keep-a-Changelog section prepend + GitHub-native `generate_release_notes` + CycloneDX SBOM attach); release-drafter kept for draft notes while PRs merge. Tag-push / `workflow_dispatch` remain for replay. Changelog-rollup gets an explicit tag dispatch on the PR path so `workflow_run.head_branch` cannot mis-resolve.

## [0.2.29] - 2026-12-04

### Added

- `LEARNING.md` — short harness design reflections (meta-gate surprises, import-linter as highest-value catch, v2 attribution/rollup lessons), linked from the README.
- Agent commit identity remapping: SessionStart + `.cursor/rules/git-commit-identity.mdc` set repo-local `user.name` / `user.email` from `[project].authors` so Cloud Agent commits do not land as `cursoragent@cursor.com` (and thus stop feeding Contributors via squash-merge `Co-authored-by` trailers).
- Release-automation auth docs (`docs/DEVELOPMENT.md` / primer) for the Actions “create and approve pull requests” toggle + optional `RELEASE_BOT_TOKEN`, with clearer `gh pr create` failure errors in changelog-rollup/prestage workflows.

## [0.2.25] - 2026-12-04

### Added

- Initial harness scaffold (Python 3.14 + FastAPI + Pydantic v2 + OpenTelemetry; React 19.2 + Vite + TypeScript strict).
- 21 required CI status checks (lint, typecheck, tests, coverage ≥ 75 %, import-linter, pre-commit, frontend build/quality, file-length cap, version-bump, action-pinning audit, tests-required, src/ README audit, aspirational-ticket cite, security suite, two meta-gates, PR-title lint).
- Release pipeline: tag-triggered build, push to GHCR, CycloneDX SBOM, GitHub Release publish, post-release CHANGELOG rollup automation.
- Eval harness scaffold (provider-agnostic runner + LLM-judge Protocol + 1 example golden case + workflow_dispatch nightly).
- `.claude/` agent integration (3 hooks, 6 auto-activating skills, settings example).
- Container hardening: read-only root FS, tmpfs `/tmp`, `PYTHONDONTWRITEBYTECODE` / `PYTHONUNBUFFERED` env in runtime stage.

### Notes

- This template was extracted from a prior LLM-coded project and generalised. The harness is the product; the scaffold exists so every gate has something to operate on.

[Unreleased]: https://github.com/constk/harness-python-react/compare/v0.3.6...HEAD
[0.3.6]: https://github.com/constk/harness-python-react/compare/v0.3.0...v0.3.6
[0.3.0]: https://github.com/constk/harness-python-react/compare/v0.2.29...v0.3.0
[0.2.29]: https://github.com/constk/harness-python-react/compare/v0.2.25...v0.2.29
[0.2.25]: https://github.com/constk/harness-python-react/compare/v0.2.17...v0.2.25
