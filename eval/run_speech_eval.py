"""Speech evaluation: does speaking the question hurt SQL accuracy?  (Research questions 1 & 2)

For each gold question:  audio -> Whisper -> text -> LLM -> SQL -> result.
Audio comes from  --audio-dir/<id>.wav  (your real recordings) when present; otherwise it is synthesized
offline with the OS text-to-speech engine (pyttsx3). Reports:
  word error rate (WER), spoken vs typed execution accuracy (by difficulty), STT latency,
  end-to-end speech->chart latency.

  python eval/run_speech_eval.py --stt-model base.en
  python eval/run_speech_eval.py --audio-dir recordings/ --stt-model small.en
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from core import config
from core.llm import generate
from core.sql_guard import guard, GuardError
from core.db import execute_query, QueryError, QueryTimeoutError
from core.charts import build_chart_ex
from speech import transcribe
from speech.metrics import wer
from eval.run_eval import _sets_equal  # noqa: E402

GOLD_PATH = Path(__file__).parent / "gold_questions.json"
RESULTS_DIR = Path(__file__).parent / "results"
AUDIO_CACHE = RESULTS_DIR / "audio_tts"


def _synthesize(text: str, out: Path):
    import pyttsx3
    engine = pyttsx3.init()
    engine.setProperty("rate", 170)
    engine.save_to_file(text, str(out))
    engine.runAndWait()


def _answer(question: str, model: str):
    """question text -> (result DataFrame | None, plan | None, seconds), with one execution-guided retry."""
    t0 = time.perf_counter()
    try:
        plan, _ = generate(question, model=model)
        try:
            df = execute_query(guard(plan.sql))
        except (QueryError, QueryTimeoutError) as e:
            plan, _ = generate(question, model=model, repair_context=(plan.sql, str(e)))
            df = execute_query(guard(plan.sql))
        return df, plan, time.perf_counter() - t0
    except Exception:   # guard / SQL / LLM failures all count as "no answer"
        return None, None, time.perf_counter() - t0


def _chart_kind(df, plan):
    if df is None or plan is None:
        return None
    return build_chart_ex(df, plan)[1]


def _pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * q))] if v else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=config.PRIMARY_MODEL)
    ap.add_argument("--stt-model", default="base.en")
    ap.add_argument("--audio-dir", type=Path, default=None, help="folder with <question id>.wav recordings")
    ap.add_argument("--limit", type=int, default=None, help="only the first N questions")
    ap.add_argument("--no-domain-prompt", action="store_true", help="ablation: disable vocabulary biasing")
    args = ap.parse_args()

    RESULTS_DIR.mkdir(exist_ok=True)
    AUDIO_CACHE.mkdir(exist_ok=True)
    questions = json.loads(GOLD_PATH.read_text())[: args.limit]
    source = "recorded" if args.audio_dir else "tts"
    tag = f"speech_{args.stt_model.replace('.', '_')}_{source}{'_noprompt' if args.no_domain_prompt else ''}"

    rows, typed_cache = [], {}
    for q in questions:
        wav = (args.audio_dir / f"{q['id']}.wav") if args.audio_dir else AUDIO_CACHE / f"{q['id']}.wav"
        if not wav.exists():
            if args.audio_dir:
                print(f"  [{q['id']:>2}] no recording, skipped")
                continue
            _synthesize(q["question"], wav)

        tr = transcribe(wav, model_size=args.stt_model, use_domain_prompt=not args.no_domain_prompt)
        gold = execute_query(q["gold_sql"])

        df_spoken, plan_spoken, llm_s = _answer(tr.text, args.model)
        if tr.text.strip().lower() == q["question"].strip().lower():     # identical text -> identical answer
            df_typed, plan_typed = df_spoken, plan_spoken
        else:
            df_typed, plan_typed, _ = _answer(q["question"], args.model)
        expected = q.get("expected_chart")

        row = {
            "id": q["id"], "difficulty": q["difficulty"], "reference": q["question"], "transcript": tr.text,
            "wer": round(wer(q["question"], tr.text), 3),
            "spoken_correct": _sets_equal(df_spoken, gold), "typed_correct": _sets_equal(df_typed, gold),
            "spoken_chart_ok": _chart_kind(df_spoken, plan_spoken) == expected,
            "typed_chart_ok": _chart_kind(df_typed, plan_typed) == expected,
            "expected_chart": expected,
            "stt_latency": round(tr.latency, 3), "audio_seconds": round(tr.audio_seconds, 2),
            "speech_to_chart": round(tr.latency + llm_s, 3),
        }
        rows.append(row)
        print(f"  [{q['id']:>2}] WER {row['wer']:.2f}  spoken {'✓' if row['spoken_correct'] else '✗'}  "
              f"typed {'✓' if row['typed_correct'] else '✗'}  {tr.latency:.1f}s  {tr.text[:60]}")

    if not rows:
        print("No rows produced.")
        return
    with open(RESULTS_DIR / f"{tag}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    n = len(rows)
    print(f"\n=== Speech evaluation: STT={args.stt_model}  LLM={args.model}  audio={source}  n={n} ===")
    print(f"  mean WER                {sum(r['wer'] for r in rows) / n:.3f}")
    print(f"  exact transcripts       {sum(r['wer'] == 0 for r in rows) / n:.1%}")
    for d in ("easy", "medium", "hard"):
        sub = [r for r in rows if r["difficulty"] == d]
        if sub:
            sp = sum(r["spoken_correct"] for r in sub) / len(sub)
            ty = sum(r["typed_correct"] for r in sub) / len(sub)
            print(f"  {d:<7} accuracy  spoken {sp:.1%}  typed {ty:.1%}  (n={len(sub)})")
    print(f"  overall accuracy        spoken {sum(r['spoken_correct'] for r in rows) / n:.1%}  "
          f"typed {sum(r['typed_correct'] for r in rows) / n:.1%}")
    print(f"  chart-type accuracy     spoken {sum(r['spoken_chart_ok'] for r in rows) / n:.1%}  "
          f"typed {sum(r['typed_chart_ok'] for r in rows) / n:.1%}")
    for kind in sorted({r["expected_chart"] for r in rows}):
        sub = [r for r in rows if r["expected_chart"] == kind]
        print(f"     {kind:<6} spoken {sum(r['spoken_chart_ok'] for r in sub) / len(sub):.0%}  (n={len(sub)})")
    st = [r["stt_latency"] for r in rows]
    e2e = [r["speech_to_chart"] for r in rows]
    print(f"  STT latency             p50 {_pct(st, .5):.2f}s  p95 {_pct(st, .95):.2f}s")
    print(f"  speech->SQL result      p50 {_pct(e2e, .5):.2f}s  p95 {_pct(e2e, .95):.2f}s")


if __name__ == "__main__":
    main()
