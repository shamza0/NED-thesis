"""Analyse the usability study (RQ3): task success, time on task, input mode, and SUS scores.

  python usability_study/analyze_usability.py --sus usability_study/sus_responses.csv
Reads eval/results/usability_sessions.jsonl (written by the app in Study mode).
"""
import argparse
import statistics as st
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from study.logger import read_events  # noqa: E402


def sus_score(answers: list[int]) -> float:
    """Standard SUS: items 1,3,5,7,9 contribute (x-1); items 2,4,6,8,10 contribute (5-x); sum*2.5 → 0..100."""
    if len(answers) != 10 or not all(1 <= a <= 5 for a in answers):
        raise ValueError("SUS needs 10 answers, each 1-5")
    return sum((a - 1) if i % 2 == 0 else (5 - a) for i, a in enumerate(answers)) * 2.5


def task_table(events: list[dict]) -> pd.DataFrame:
    """One row per (participant, task): attempts, success, time on task, mode share."""
    rows = []
    q = [e for e in events if e["event"] == "query" and e.get("task_id")]
    fb = [e for e in events if e["event"] == "feedback" and e.get("task_id")]
    for (p, t), grp in pd.DataFrame(q).groupby(["participant", "task_id"]) if q else []:
        ts = grp["ts"]
        helpful = [e for e in fb if e["participant"] == p and e["task_id"] == t and e.get("helpful")]
        rows.append({
            "participant": p, "task_id": t, "attempts": len(grp),
            "success": bool(helpful), "seconds": round(ts.max() - ts.min() + grp["total_latency"].iloc[-1], 1),
            "voice_share": float((grp["mode"] == "voice").mean()),
            "correct_chart_first_try": grp["chart_kind"].iloc[0] == grp["expected_chart"].iloc[0],
        })
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sus", type=Path, default=None, help="CSV: participant,q1..q10 (1-5)")
    args = ap.parse_args()

    ev = read_events()
    tt = task_table(ev)
    if tt.empty:
        print("No task data yet — run the app in Study mode first.")
    else:
        print(f"Participants: {tt['participant'].nunique()}   task attempts logged: {len(tt)}")
        print(f"Task success rate        {tt['success'].mean():.1%}")
        print(f"Mean attempts per task   {tt['attempts'].mean():.2f}")
        print(f"Median time on task      {tt['seconds'].median():.0f}s")
        print(f"Voice share of queries   {tt['voice_share'].mean():.1%}")
        print("\nBy task:")
        print(tt.groupby("task_id").agg(success=("success", "mean"), attempts=("attempts", "mean"),
                                        median_s=("seconds", "median")).round(2).to_string())

    if args.sus and args.sus.exists():
        df = pd.read_csv(args.sus)
        scores = [sus_score([int(r[f"q{i}"]) for i in range(1, 11)]) for _, r in df.iterrows()]
        print(f"\nSUS (n={len(scores)}): mean {st.mean(scores):.1f}"
              + (f", sd {st.stdev(scores):.1f}" if len(scores) > 1 else "")
              + "   (68 = industry average; >80 = excellent)")
        print("Per participant:", dict(zip(df["participant"], scores)))


if __name__ == "__main__":
    main()
