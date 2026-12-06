"""Diagnostics for thesis open items (read-only; does not touch existing results).

Usage (from project root, with ollama serve running):
    python eval/diagnose.py blocks     # why phi3.5 was guard-blocked on Q24,30,41,45,47,49
    python eval/diagnose.py latency    # LLM-vs-SQLite latency split for qwen2.5-coder:7b (warm)
    python eval/diagnose.py cold       # qwen2.5-coder:7b cold-start time (unloads model first)
Output is written to eval/results/diagnose_<mode>.txt as well as printed.
"""
import json
import sys
import time
import statistics
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import ollama
from core import config
from core.llm import generate
from core.sql_guard import guard, GuardError
from core.db import execute_query, QueryError, QueryTimeoutError

GOLD = json.loads((Path(__file__).parent / "gold_questions.json").read_text())
OUT = Path(__file__).parent / "results"
BLOCKED_IDS = [24, 30, 41, 45, 47, 49]


def emit(lines, name):
    text = "\n".join(lines)
    print(text)
    (OUT / f"diagnose_{name}.txt").write_text(text, encoding="utf-8")


def blocks():
    out = []
    by_id = {q["id"]: q for q in GOLD}
    for qid in BLOCKED_IDS:
        q = by_id[qid]
        plan, _ = generate(q["question"], model="phi3.5")
        try:
            guard(plan.sql)
            verdict = "NOT BLOCKED this time (guard passed)"
        except GuardError as e:
            verdict = f"BLOCKED: {type(e).__name__}: {e}"
        out += [f"Q{qid} [{q['difficulty']}] {q['question']}", f"  SQL: {plan.sql}", f"  {verdict}", ""]
    emit(out, "blocks")


def latency():
    out = []
    llm, db = [], []
    generate("How many orders are there?", model=config.PRIMARY_MODEL)  # warm-up
    for q in GOLD:
        plan, l = generate(q["question"], model=config.PRIMARY_MODEL)
        s = 0.0
        try:
            sql = guard(plan.sql)
            t = time.perf_counter()
            execute_query(sql)
            s = time.perf_counter() - t
        except (GuardError, QueryError, QueryTimeoutError):
            pass
        llm.append(l)
        db.append(s)
    tot = [a + b for a, b in zip(llm, db)]
    out.append(f"model={config.PRIMARY_MODEL} n={len(GOLD)} (warm, no retry)")
    out.append(f"LLM generation  median={statistics.median(llm):.2f}s  mean={statistics.mean(llm):.2f}s")
    out.append(f"SQLite execute  median={statistics.median(db)*1000:.1f}ms  mean={statistics.mean(db)*1000:.1f}ms")
    out.append(f"LLM share of (LLM+SQL) time = {sum(llm)/sum(tot)*100:.1f}%")
    emit(out, "latency")


def cold():
    model = config.PRIMARY_MODEL
    ollama.generate(model=model, prompt="", keep_alive=0)  # unload
    time.sleep(3)
    t = time.perf_counter()
    generate("How many orders are there?", model=model)
    first = time.perf_counter() - t
    t = time.perf_counter()
    generate("How many customers are there?", model=model)
    second = time.perf_counter() - t
    emit([f"model={model}", f"cold first query = {first:.1f}s", f"next (warm) query = {second:.1f}s"], "cold")


if __name__ == "__main__":
    {"blocks": blocks, "latency": latency, "cold": cold}[sys.argv[1]]()
