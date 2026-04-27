"""Generate a markdown evaluation report from results."""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.eval.models import EvalResult

logger = logging.getLogger(__name__)


def generate_report(results: list[EvalResult]) -> str:
    """Generate a markdown report from evaluation results.

    Sections: overall accuracy, by category, by difficulty, failure analysis.
    """
    total = len(results)
    passed = sum(1 for r in results if r.pass_result)

    lines: list[str] = []
    lines.append("# Evaluation Report\n")

    pct = (passed / total * 100) if total > 0 else 0
    lines.append("## Overall Accuracy\n")
    lines.append(f"**{passed}/{total} passed ({pct:.1f}%)**\n")

    lines.append("## Accuracy by Category\n")
    lines.append("| Category | Passed | Total | Rate |")
    lines.append("|---|---|---|---|")

    by_cat: dict[str, list[EvalResult]] = defaultdict(list)
    for r in results:
        by_cat[r.category].append(r)

    for cat in sorted(by_cat):
        cat_results = by_cat[cat]
        cat_passed = sum(1 for r in cat_results if r.pass_result)
        cat_total = len(cat_results)
        cat_pct = (cat_passed / cat_total * 100) if cat_total > 0 else 0
        lines.append(f"| {cat} | {cat_passed} | {cat_total} | {cat_pct:.0f}% |")

    lines.append("")

    lines.append("## Accuracy by Difficulty\n")
    lines.append("| Difficulty | Passed | Total | Rate |")
    lines.append("|---|---|---|---|")

    by_diff: dict[str, list[EvalResult]] = defaultdict(list)
    for r in results:
        by_diff[r.difficulty].append(r)

    for diff in ["easy", "medium", "hard"]:
        if diff in by_diff:
            diff_results = by_diff[diff]
            diff_passed = sum(1 for r in diff_results if r.pass_result)
            diff_total = len(diff_results)
            diff_pct = (diff_passed / diff_total * 100) if diff_total > 0 else 0
            lines.append(f"| {diff} | {diff_passed} | {diff_total} | {diff_pct:.0f}% |")

    lines.append("")

    failures = [r for r in results if not r.pass_result]
    if failures:
        lines.append("## Failure Analysis\n")
        for r in failures:
            lines.append(f"### {r.case_id} ({r.category}/{r.difficulty})\n")
            lines.append(f"**Question:** {r.question}\n")
            lines.append(f"**Expected:** {r.expected_answer}\n")
            lines.append(f"**Actual:** {r.actual_answer}\n")
            lines.append(f"**Reason:** {r.failure_reason}\n")

    return "\n".join(lines)
