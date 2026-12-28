import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from noticebot.db import Repository  # noqa: E402


@pytest.fixture
def repo(tmp_path):
    return Repository(tmp_path / "test.db")


class FakeLLM:
    """Stands in for Gemini. Returns canned JSON; records prompts."""
    def __init__(self, result=None):
        self.result = result or {
            "summary_en": "Exam fee must be paid.", "summary_ml": "പരീക്ഷാ ഫീസ് അടയ്ക്കണം.",
            "programme": "BSc Computer Science", "semester": "3",
            "deadlines": [{"description": "Last date for exam fee", "due_date": "2099-01-10"}]}
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return json.dumps(self.result)


@pytest.fixture
def llm():
    return FakeLLM()


class FakeSender:
    def __init__(self, ok=True):
        self.ok, self.sent = ok, []

    def __call__(self, chat_id, text, buttons=None):
        self.sent.append((chat_id, text))
        self.buttons = getattr(self, "buttons", []) + [buttons]
        return self.ok


@pytest.fixture
def send():
    return FakeSender()
