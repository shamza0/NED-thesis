"""Append-only JSONL log of study sessions (one event per line)."""
import json
import time
from pathlib import Path

LOG_PATH = Path(__file__).parent.parent / "eval" / "results" / "usability_sessions.jsonl"


def log_event(participant: str, event: str, path: Path = None, **fields) -> dict:
    """event: 'query' | 'feedback' | 'task_start'. Extra fields are stored as-is."""
    path = path or LOG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": round(time.time(), 3), "participant": str(participant), "event": event, **fields}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def read_events(path: Path = None) -> list[dict]:
    path = path or LOG_PATH
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
