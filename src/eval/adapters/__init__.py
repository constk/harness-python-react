"""Concrete LLM-client adapters for the eval harness.

The judge in `src.eval.judge` calls an `LLMClient` Protocol — never an SDK
directly. Each adapter in this package implements that Protocol for one
provider, so the eval core stays vendor-neutral and a downstream consumer
can swap providers by changing one wiring line.

Adapters are intentionally thin: env-driven construction, lazy SDK import,
one `complete_json(...)` method. No retries, no streaming, no batching —
the goal is "works for nightly eval runs", not "production-grade client".
"""

from __future__ import annotations
