"""Turn eval/results/*.csv into thesis-ready Markdown tables → eval/results/thesis_tables.md

  python eval/make_tables.py
Inputs (written by the evaluation scripts):
  <model>_<retry|noretry>.csv        from eval/run_eval.py
  speech_<stt>_<tts|recorded>*.csv   from eval/run_speech_eval.py
"""
import sys
from pathlib import Path

import pandas as pd

RESULTS = Path(__file__).parent / "results"


def _pct(x) -> str:
    return f"{100 * x:.1f}%"


def _p(series, q):
    return series.quantile(q, interpolation="nearest")


def typed_table(results: Path = RESULTS) -> str:
    """Model × retry: accuracy (overall/easy/medium/hard), latency, guard/hallucination rates."""
    rows = []
    for f in sorted(results.glob("*_retry.csv")) + sorted(results.glob("*_noretry.csv")):
        df = pd.read_csv(f)
        if "correct" not in df.columns:
            continue
        retry = f.stem.endswith("_retry") and not f.stem.endswith("_noretry")
        model = f.stem.rsplit("_", 1)[0]
        acc = lambda d: _pct(df[df.difficulty == d].correct.mean()) if (df.difficulty == d).any() else "–"
        rows.append({
            "Model": model, "Retry": "on" if retry else "off", "n": len(df),
            "Overall": _pct(df.correct.mean()), "Easy": acc("easy"), "Medium": acc("medium"), "Hard": acc("hard"),
            "Hallucination": _pct(df.hallucinated.mean()), "Guard-blocked": _pct(df.blocked.mean()),
            "Chart type": _pct(df.chart_correct.mean()) if "chart_correct" in df else "–",
            "p50 (s)": f"{_p(df.latency, .5):.1f}", "p95 (s)": f"{_p(df.latency, .95):.1f}",
        })
    return _md(rows, "Table 1 — Text-to-SQL execution accuracy and latency (typed questions)")


def speech_table(results: Path = RESULTS) -> str:
    """Speech config: WER, spoken vs typed accuracy, chart accuracy, latencies."""
    rows = []
    for f in sorted(results.glob("speech_*.csv")):
        df = pd.read_csv(f)
        if "wer" not in df.columns:
            continue
        rows.append({
            "Run": f.stem.removeprefix("speech_"), "n": len(df),
            "Mean WER": f"{df.wer.mean():.3f}", "Exact transcripts": _pct((df.wer == 0).mean()),
            "Typed acc.": _pct(df.typed_correct.mean()), "Spoken acc.": _pct(df.spoken_correct.mean()),
            "Typed chart": _pct(df.typed_chart_ok.mean()) if "typed_chart_ok" in df else "–",
            "Spoken chart": _pct(df.spoken_chart_ok.mean()) if "spoken_chart_ok" in df else "–",
            "STT p50 (s)": f"{_p(df.stt_latency, .5):.2f}", "Speech→SQL p50 (s)": f"{_p(df.speech_to_chart, .5):.1f}",
            "Speech→SQL p95 (s)": f"{_p(df.speech_to_chart, .95):.1f}",
        })
    return _md(rows, "Table 2 — Speech input: transcription quality and its effect on accuracy")


def _md(rows: list[dict], title: str) -> str:
    if not rows:
        return f"**{title}**\n\n_No result files found yet._\n"
    cols = list(rows[0])
    out = [f"**{title}**", "", "| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    out += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for r in rows]
    return "\n".join(out) + "\n"


def main():
    text = typed_table() + "\n" + speech_table()
    (RESULTS / "thesis_tables.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"Saved to {RESULTS / 'thesis_tables.md'}")


if __name__ == "__main__":
    RESULTS.mkdir(exist_ok=True)
    main()
