import pytest

from benchmark_metrics import edit_distance, summarize


def test_edit_distance_for_characters_and_words():
    assert edit_distance("kitten", "sitting") == 3
    assert edit_distance(["the", "cat"], ["the", "dog"]) == 1


def test_summary_reports_each_language_and_overall_sample_sizes():
    rows = [
        {"language": "english", "reference": "hello world", "hypothesis": "hello world", "elapsed_seconds": 1.0},
        {"language": "english", "reference": "good day", "hypothesis": "good", "elapsed_seconds": 2.0},
        {"language": "marathi", "reference": "नमस्कार", "hypothesis": "नमस्कार", "elapsed_seconds": 3.0},
    ]
    summary = summarize(rows)
    assert summary["english"]["sample_size"] == 2
    assert summary["marathi"]["sample_size"] == 1
    assert summary["overall"]["sample_size"] == 3
    assert summary["english"]["exact_matches"] == 1
    assert summary["english"]["CER"] > 0
    assert summary["marathi"]["CER"] == 0


def test_failed_and_empty_hypotheses_are_not_silently_omitted():
    summary = summarize([{
        "language": "hindi",
        "reference": "नमस्ते",
        "hypothesis": "",
        "status": "failed",
        "elapsed_seconds": 0,
    }])
    assert summary["hindi"]["sample_size"] == 1
    assert summary["hindi"]["empty_outputs"] == 1
    assert summary["hindi"]["failures"] == 1
    assert summary["hindi"]["CER"] == 1.0


def test_ground_truth_must_not_be_empty():
    with pytest.raises(ValueError, match="Ground-truth"):
        summarize([{"language": "english", "reference": "", "hypothesis": "text"}])
