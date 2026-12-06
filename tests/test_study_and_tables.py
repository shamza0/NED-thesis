"""Tests for the results-table generator (no LLM/Streamlit needed)."""
import pandas as pd

from eval import make_tables


def _typed_csv(path, correct_by_diff, latency=10.0):
    rows = []
    for d, flags in correct_by_diff.items():
        for i, c in enumerate(flags):
            rows.append({"id": len(rows) + 1, "difficulty": d, "correct": c, "retried": False, "blocked": False,
                         "hallucinated": False, "hint_agrees": True, "chart_correct": c, "latency": latency + i,
                         "error": None})
    pd.DataFrame(rows).to_csv(path, index=False)


def test_typed_table(tmp_path):
    _typed_csv(tmp_path / "qwen2_5-coder_7b_noretry.csv", {"easy": [True, True, False, True], "medium": [True, False], "hard": [False]})
    _typed_csv(tmp_path / "qwen2_5-coder_7b_retry.csv", {"easy": [True] * 4, "medium": [True, True], "hard": [True]})
    md = make_tables.typed_table(tmp_path)
    assert "75.0%" in md and "100.0%" in md and "| off |" in md and "| on |" in md


def test_speech_table(tmp_path):
    pd.DataFrame([
        {"id": 1, "wer": 0.0, "typed_correct": True, "spoken_correct": True, "typed_chart_ok": True,
         "spoken_chart_ok": True, "stt_latency": 1.0, "speech_to_chart": 9.0},
        {"id": 2, "wer": 0.2, "typed_correct": True, "spoken_correct": False, "typed_chart_ok": True,
         "spoken_chart_ok": False, "stt_latency": 2.0, "speech_to_chart": 12.0},
    ]).to_csv(tmp_path / "speech_base_en_tts.csv", index=False)
    md = make_tables.speech_table(tmp_path)
    assert "0.100" in md and "50.0%" in md and "100.0%" in md


def test_tables_handle_no_results(tmp_path):
    assert "No result files" in make_tables.typed_table(tmp_path)
    assert "No result files" in make_tables.speech_table(tmp_path)
