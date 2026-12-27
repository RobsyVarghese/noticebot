"""Accuracy evaluation for Sprint 5 (needs a real GEMINI_API_KEY).

  python eval/evaluate.py --split test

Reads data/test_set/labels.json:
  [{"id": "n01", "title": "...", "text_file": "n01.txt", "split": "tune" | "test",
    "deadlines": ["2026-01-10"], "programme": "BCom" | "ALL", "semester": "3" | "ALL"}, ...]
Notice texts live next to it in data/test_set/. Prints deadline accuracy (target >= 90%),
audience accuracy and mean latency, and writes eval/results.json.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from noticebot import ai  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data" / "test_set"


def score(labels, llm):
    rows = []
    for item in labels:
        text = (DATA / item["text_file"]).read_text(encoding="utf-8")
        time.sleep(4)  # stay under the free request limit
        t0 = time.time()
        pred = ai.process_notice(llm, item["title"], text)
        rows.append({
            "id": item["id"],
            "deadline_ok": sorted(d["due_date"] for d in pred["deadlines"]) == sorted(item["deadlines"]),
            "audience_ok": (pred["programme"], pred["semester"]) == (item["programme"], item["semester"]),
            "seconds": round(time.time() - t0, 2),
            "summary_en": pred["summary_en"], "summary_ml": pred["summary_ml"],  # for 1-5 human rating
        })
    n = len(rows) or 1
    return {"n": len(rows),
            "deadline_accuracy": sum(r["deadline_ok"] for r in rows) / n,
            "audience_accuracy": sum(r["audience_ok"] for r in rows) / n,
            "mean_seconds": sum(r["seconds"] for r in rows) / n, "rows": rows}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test", choices=["tune", "test"])
    args = ap.parse_args()
    labels = [l for l in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))
             if l.get("split") == args.split and l.get("checked", True)]
    result = score(labels, ai.Gemini())
    Path(__file__).with_name("results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                                         encoding="utf-8")
    print(f"n={result['n']}  deadline accuracy={result['deadline_accuracy']:.0%}  "
          f"audience accuracy={result['audience_accuracy']:.0%}  mean {result['mean_seconds']:.1f}s")
