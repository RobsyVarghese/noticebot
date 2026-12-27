import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
import evaluate  # noqa: E402


def test_score_counts_matches(llm):
    labels = json.loads((evaluate.DATA / "labels.json").read_text(encoding="utf-8"))
    labels = labels[:1]
    labels[0].update(deadlines=["2099-01-10"], programme="BSc Computer Science", semester="3")
    r = evaluate.score(labels, llm)
    assert r["deadline_accuracy"] == 1.0 and r["audience_accuracy"] == 1.0
