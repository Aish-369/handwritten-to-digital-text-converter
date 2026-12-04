"""Transparent CER/WER helpers for DocuMind's private handwriting benchmark.

No text normalization is applied. CER counts Unicode code points; WER tokenizes
only on whitespace. Failed/empty hypotheses remain visible in the denominators.
"""
from __future__ import annotations

from collections import defaultdict
from statistics import median
from typing import Iterable, Sequence


def edit_distance(reference: Sequence, hypothesis: Sequence) -> int:
    """Levenshtein distance with O(min(n, m)) memory."""
    if len(reference) < len(hypothesis):
        reference, hypothesis = hypothesis, reference
    previous = list(range(len(hypothesis) + 1))
    for i, ref_item in enumerate(reference, start=1):
        current = [i]
        for j, hyp_item in enumerate(hypothesis, start=1):
            current.append(min(
                current[-1] + 1,
                previous[j] + 1,
                previous[j - 1] + (ref_item != hyp_item),
            ))
        previous = current
    return previous[-1]


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int((percentile / 100) * (len(ordered) - 1) + 0.999999)))
    return ordered[index]


def summarize(results: Iterable[dict]) -> dict[str, dict]:
    """Return per-language and overall micro-averaged CER/WER plus coverage metrics.

    Each result has language, reference, hypothesis, elapsed_seconds, and optional status.
    Failed inference should use hypothesis="" and status="failed"; it is not silently omitted.
    """
    groups: dict[str, list[dict]] = defaultdict(list)
    all_results = list(results)
    for row in all_results:
        groups[str(row.get("language", "unknown"))].append(row)
    groups["overall"] = all_results

    summary: dict[str, dict] = {}
    for language, rows in groups.items():
        char_errors = ref_chars = word_errors = ref_words = 0
        exact_matches = empty_outputs = failures = 0
        durations: list[float] = []
        for row in rows:
            reference = str(row.get("reference", ""))
            hypothesis = str(row.get("hypothesis", ""))
            if not reference:
                raise ValueError("Ground-truth reference must not be empty.")
            char_errors += edit_distance(reference, hypothesis)
            ref_chars += len(reference)
            reference_words = reference.split()
            hypothesis_words = hypothesis.split()
            word_errors += edit_distance(reference_words, hypothesis_words)
            ref_words += len(reference_words)
            exact_matches += int(reference == hypothesis)
            empty_outputs += int(not hypothesis)
            failures += int(row.get("status") == "failed")
            try:
                duration = float(row.get("elapsed_seconds", 0.0))
                if duration >= 0:
                    durations.append(duration)
            except (TypeError, ValueError):
                pass
        summary[language] = {
            "sample_size": len(rows),
            "char_errors": char_errors,
            "reference_characters": ref_chars,
            "CER": char_errors / ref_chars if ref_chars else None,
            "word_errors": word_errors,
            "reference_words": ref_words,
            "WER": word_errors / ref_words if ref_words else None,
            "exact_matches": exact_matches,
            "exact_match_rate": exact_matches / len(rows) if rows else None,
            "empty_outputs": empty_outputs,
            "failures": failures,
            "median_seconds": median(durations) if durations else None,
            "p95_seconds": _percentile(durations, 95),
        }
    return summary
