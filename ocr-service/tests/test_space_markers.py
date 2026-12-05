from app.bodhan import normalize_space_markers


def test_space_markers_become_spaces_and_real_underscores_stay():
    assert normalize_space_markers("API▁+▁JSON user_id") == "API + JSON user_id"
    assert normalize_space_markers("▁▁नमस्कार\n") == "  नमस्कार\n"
