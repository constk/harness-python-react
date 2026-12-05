# DEMO — feel a gate catch a mistake (~60s)

The harness claim is experiential, not rhetorical. This walkthrough plants one deliberate layer violation, shows the gate that catches it, then reverts to green. Bootstrap once (do not duplicate here): follow [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) (`uv sync --extra dev`, pre-commit, optional `just`).

Related docs: [`docs/BOUNDARIES.md`](docs/BOUNDARIES.md) (layer contracts), [`docs/HARNESS.md`](docs/HARNESS.md) (full control inventory), [`docs/INVARIANTS.md`](docs/INVARIANTS.md).

Observability demo (separate from this walkthrough): `docker compose up`, hit `/api/v1/health`, then inspect the span timeline in Jaeger — screenshot in the README.

## Primary walkthrough — reverse import

Layer flow is one-way: `api | eval → agent → tools → data → observability → models`. `src.models` may import **nothing** from `src/` ([`docs/BOUNDARIES.md`](docs/BOUNDARIES.md)). Gate: **Architecture (import-linter)** (`just architecture` / `uv run --frozen lint-imports`).

### 1. Plant a reverse import

```sh
printf 'from src.tools.registry import Registry\n' > src/models/__init__.py
```

### 2. Run the architecture gate — expect fail

```text
$ uv run --frozen lint-imports
…
src layers flow one-way (api/eval -> agent -> tools -> data -> observability ->
models) BROKEN
src.models depends on nothing in src/ BROKEN

Contracts: 0 kept, 2 broken.

src.models is not allowed to import src.tools:

-   src.models -> src.tools.registry (l.1)
```

(~0.3s locally on a warm machine.)

### 3. Fix — restore the leaf package

```sh
git checkout -- src/models/__init__.py
# empty __init__ is correct: models stay a leaf
```

### 4. Re-run — expect green

```text
$ uv run --frozen lint-imports
…
src layers flow one-way (api/eval -> agent -> tools -> data -> observability ->
models) KEPT
src.models depends on nothing in src/ KEPT

Contracts: 2 kept, 0 broken.
```

Same fix pattern for agent work: move shared types **down** into `src.models` instead of reaching **up** into `tools` / `api`. See the README “Why a harness” example.

## Planted defects (captured, then reverted)

These were planted temporarily on a clean tree, timed against the named command, then **fully reverted** — no bad code remains in the commit. **Caught: 5/5.**

| # | Defect | Command | Gate | Caught | ~local fail |
|---|---|---|---|---|---|
| 1 | Reverse import: `src.models` → `src.tools` | `uv run --frozen lint-imports` | Architecture (import-linter) → [`docs/BOUNDARIES.md`](docs/BOUNDARIES.md) | Y | ~0.3s |
| 2 | Untyped public fn in `src.models.health` | `uv run --frozen mypy --strict src/ tests/` | Type Check (mypy `--strict`) | Y | ~4s |
| 3 | `StrictModel` `extra="ignore"` instead of `"forbid"` | `uv run --frozen pytest tests/test_models.py::test_strict_model_rejects_unknown_keys -q` | Unit tests (StrictModel contract) → [`docs/INVARIANTS.md`](docs/INVARIANTS.md) | Y | ~1s |
| 4 | Unused `import json` in `src.api.routes` | `uv run --frozen ruff check src/api/routes.py` | Lint & Format (ruff F401) | Y | <0.1s |
| 5 | `ruff format` drift in `src.models.health` | `uv run --frozen ruff format --check src/models/health.py` | Lint & Format (ruff format) | Y | <0.1s |

Representative snippets from the planted runs:

```text
# 2 — mypy
src/models/health.py:27: error: Function is missing a type annotation  [no-untyped-def]
Found 1 error in 1 file (checked 44 source files)

# 3 — StrictModel contract test
Failed: DID NOT RAISE <class 'pydantic_core._pydantic_core.ValidationError'>
FAILED tests/test_models.py::test_strict_model_rejects_unknown_keys

# 4 — ruff
F401 `json` imported but unused
  --> src/api/routes.py:16:8

# 5 — ruff format
Would reformat: src/models/health.py
1 file would be reformatted
```

`just check` runs lint + typecheck + architecture + tests together; any of the above fails the pre-push gate before CI.
