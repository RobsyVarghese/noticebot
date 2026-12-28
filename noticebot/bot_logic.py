"""Telegram command logic, independent of the telegram library so it is unit-testable."""
from datetime import date

from . import ai, config

WELCOME = ("Welcome to NoticeBot! I send you college notices that apply to you, "
           "with English and Malayalam summaries, and remind you before deadlines.\n\n"
           "First choose your programme.")


def _when(due_iso):
    d = date.fromisoformat(due_iso)
    n = (d - date.today()).days
    label = "today" if n == 0 else "tomorrow" if n == 1 else f"in {n} days"
    return f"{d.day} {d.strftime('%b %Y')} ({label})"


def deadlines_text(repo, chat_id):
    s = repo.get_student(chat_id)
    if not s:
        return "Please register first with /start."
    rows = repo.upcoming_deadlines(s["programme"], s["semester"])
    if not rows:
        return "No upcoming deadlines for you right now."
    blocks = [f"\U0001F4C5 {_when(r['due_date'])}\n{r['description']}\nNotice: {r['title']}"
              for r in rows[:15]]
    return "Upcoming deadlines (soonest first):\n\n" + "\n\n".join(blocks)


def search_text(repo, query):
    if not query.strip():
        return "Usage: /search <words>, for example /search exam timetable"
    hits = repo.search_notices(query, limit=5)
    if not hits:
        return "No earlier notices matched that."
    return "\n\n".join(f"{n['title']}\n{(n['summary_en'] or '')[:200]}\n{n['url']}" for n in hits)


def question_text(repo, llm, question):
    """Answer a free-text question from stored notices, with the original notice link."""
    hits = repo.search_notices(question, limit=5)
    if not hits:
        return "I could not find a notice about that. Try /search with other words."
    res = ai.answer_question(llm, question, hits)
    used = next((n for n in hits if n["notice_id"] == res["notice_id"]), hits[0] if not res["answer"] else None)
    reply = res["answer"] or "I could not find the answer in the notices."
    if used and not used["url"].startswith("manual:"):
        reply += f"\n\nOriginal notice: {used['url']}"
    return reply


MENU_TEXT = "What would you like to do?"

EXAMPLE_QUESTIONS = [
    "When is the last date to pay the exam fee?",
    "Is there any exam timetable notice?",
    "What is the last date for exam registration?",
    "Are there any results or revaluation notices?",
    "Is there any scholarship notice?",
]


def main_menu_keyboard():
    return [("\U0001F4C5 My deadlines", "menu:deadlines"),
            ("\U0001F195 Latest notices", "menu:latest"),
            ("\U0001F50D Search notices", "menu:search"),
            ("\u2753 Ask a question", "menu:ask"),
            ("\u2699\ufe0f Change programme / semester", "menu:change")]


def questions_keyboard():
    rows = [(q, f"ask:{i}") for i, q in enumerate(EXAMPLE_QUESTIONS)]
    return rows + [("\u2B05 Back to menu", "menu:home")]


def after_answer_keyboard():
    return [("\u2753 More questions", "menu:ask"), ("\u2B05 Back to menu", "home:new")]


def back_keyboard():
    return [("\u2B05 Back to menu", "home:new")]


def programme_keyboard(with_back=False):
    rows = [(p, f"prog:{i}") for i, p in enumerate(config.PROGRAMMES)]
    return rows + ([("\u2B05 Back to menu", "menu:home")] if with_back else [])


def semester_keyboard(prog_index):
    rows = [(f"Semester {s}", f"sem:{prog_index}:{s}") for s in config.SEMESTERS]
    return rows + [("\u2B05 Back to programmes", "menu:change")]


def latest_text(repo, chat_id, limit=5):
    """The newest active notices that apply to this student, one short block each."""
    s = repo.get_student(chat_id)
    if not s:
        return "Please register first with /start."
    mine = [n for n in repo.list_notices(limit=60, include_withdrawn=False)
            if n["status"] == "active"
            and n["programme"] in ("ALL", s["programme"])
            and str(n["semester"]) in ("ALL", str(s["semester"]))][:limit]
    if not mine:
        return "No notices for you yet. I will message you when one arrives."
    return "Latest notices for you:\n\n" + "\n\n".join(
        f"\U0001F4C4 {n['title']}\n{(n['summary_en'] or '')[:160]}" for n in mine)


def register_from_callback(repo, chat_id, data):
    """Handle 'sem:<prog_index>:<semester>'. Returns confirmation text."""
    _, idx, sem = data.split(":")
    programme = config.PROGRAMMES[int(idx)]
    repo.upsert_student(chat_id, programme, sem)
    return f"Registered: {programme}, semester {sem}. You will receive matching notices here."