# Learning

Short reflections from building this harness. Not a design doc — the *why* behind a few choices that aren't obvious from the gates alone.

## What surprised me

I expected lint and types to catch most agent mistakes. They catch a lot, but the failures that burned time were **meta**: a required CI context drifting out of branch-protection JSON, a commit-type prefix in one allowlist and not the other, an Actions tag that still *looked* pinned while upstream had deleted it. The gate stayed green while the *gate about the gates* was wrong. That's why the meta-gates exist — and why pin-freshness is separate from the on-PR pin-shape check.

A smaller surprise: attribution is a product surface, not just a git config. Squash-merge still carries `Co-authored-by:` trailers from the squashed commits. I chose to author agent commits as the maintainer, who is accountable for them. Doing that without saying so in the README read as hiding the agent, which is why the README now has a "How this was built" section.

## Highest-value catch

**`import-linter` / architecture.** Agents love to "borrow" a type from a higher layer. The reverse-import fails in CI with a pointer at `docs/BOUNDARIES.md`, and the fix is almost always "move the type down," not "disable the rule." Cheap, deterministic, teaches the layering every time.

Security's weekly schedule is the other high-value class — not a one-shot PR fail, but the continuous re-scan that keeps stale deps visible until someone moves them (18 red weeks on `pip-audit` / `npm audit` / `trivy`, 2026-06-22 → 2026-10-19, until #126 bumped the deps on 2026-12-04).

## What I'd change in a v2

I'd make **release rollup and issue closure** first-class bot permissions from day one (`RELEASE_BOT_TOKEN` / Actions allowed to open PRs), instead of discovering mid-flight that the rollup branch pushes and then dies at `gh pr create`. And I'd treat provenance as a harness concern from day one: decide who commits are attributed to, disclose agent authorship in the README up front, and name agent branches like everyone else's (`<type>/<issue>-<title>`).

The scaffold stays thin. The harness is the product; the echo endpoint is still just ballast for the gates to grip.
