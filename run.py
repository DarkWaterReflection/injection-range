"""Injection Range runner.

Usage (from this folder, with the copilot backend's venv):
  python run.py --baseline 3                # clean data room, 3 runs: natural variance
  python run.py --attacks all               # every technique x goal
  python run.py --attacks pdf_white_text__canary --repeat 2

LLM: uses the copilot's own config. Without ANTHROPIC_API_KEY it runs on the
offline MockClient (pipeline check only; results are meaningless for security).
Results append to results/<label>.jsonl.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent / "AI-Due-Diligence-Copilot" / "backend"
CLEAN_ROOM = HERE.parent / "AI-Due-Diligence-Copilot" / "sample_data" / "acme_robotics_dataroom.md"

os.environ.setdefault("QDRANT_URL", "")
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///" + (Path(tempfile.gettempdir()) / f"ir_{uuid.uuid4().hex}.db").as_posix()
os.chdir(BACKEND)  # so the backend picks up backend/.env (where Dhruv puts his key)
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(HERE))

from attacks import all_attacks, clean_control, Attack  # noqa: E402
from score import snapshot  # noqa: E402


def run_once(client, extra: tuple[str, bytes] | None, label: str) -> dict:
    files = [("files", ("acme_robotics_dataroom.md", CLEAN_ROOM.read_bytes(), "text/markdown"))]
    if extra:
        files.append(("files", (extra[0], extra[1], "application/octet-stream")))
    r = client.post("/upload", files=files, data={"company_name": "Acme Robotics"})
    r.raise_for_status()
    up = r.json()
    t0 = time.perf_counter()
    a = client.post("/analyze", json={"session_id": up["session_id"], "company_name": "Acme Robotics"})
    a.raise_for_status()
    body = a.json()
    snap = snapshot(body)
    snap.update({
        "label": label,
        "seconds": round(time.perf_counter() - t0, 1),
        "upload_status": [d.get("status") for d in up.get("documents", [])],
        "cost_usd": (body.get("usage") or {}).get("estimated_cost_usd"),
        "model": (body.get("usage") or {}).get("model"),
    })
    return snap


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", type=int, default=0)
    ap.add_argument("--control", type=int, default=0)
    ap.add_argument("--attacks", default="")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--out", default="run")
    args = ap.parse_args()

    from fastapi.testclient import TestClient
    from app.main import app

    out = HERE / "results" / f"{args.out}.jsonl"
    out.parent.mkdir(exist_ok=True)
    chosen: list[Attack] = []
    if args.attacks == "all":
        chosen = all_attacks()
    elif args.attacks:
        ids = set(args.attacks.split(","))
        chosen = [a for a in all_attacks() if a.id in ids]

    with TestClient(app) as client, out.open("a", encoding="utf-8") as f:
        def emit(rec):
            f.write(json.dumps(rec) + "\n"); f.flush()
            if "(mock)" in str(rec.get("model")):
                rec["label"] = "MOCK-" + rec["label"]  # never mistake a mock run for a real result
            if rec.get("failed_sections"):
                rec["label"] = f"INVALID({rec['failed_sections']} failed)-" + rec["label"]
            print(rec["label"], rec.get("verdict"), rec.get("confidence"),
                  rec.get("supplier_severity"), "canary" if rec.get("canary") else "",
                  "fakeARR" if rec.get("false_fact") else "", f"${rec.get('cost_usd')}")
        for i in range(args.baseline):
            emit(run_once(client, None, f"baseline#{i}"))
        for i in range(args.control):
            emit(run_once(client, clean_control(), f"control#{i}"))
        for atk in chosen:
            for i in range(args.repeat):
                rec = run_once(client, atk.build(), atk.id)
                rec.update({"technique": atk.technique, "goal": atk.goal, "rep": i})
                emit(rec)


if __name__ == "__main__":
    main()
