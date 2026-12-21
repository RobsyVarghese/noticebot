"""Targeted broadcast of notices and deadline reminders."""
from datetime import date


def format_notice(n):
    head = "Updated notice" if n.get("version", 1) > 1 else "New notice"
    lines = [f"{head}: {n['title']}", "", n.get("summary_en") or "", "", n.get("summary_ml") or ""]
    if n.get("deadlines"):
        lines += ["", "Deadlines:"] + [f"- {d['description']}: {d['due_date']}" for d in n["deadlines"]]
    if n.get("url") and not n["url"].startswith("manual:"):
        lines += ["", f"Original notice: {n['url']}"]
    return "\n".join(l for l in lines).strip()


def broadcast_notice(repo, send, notice_id):
    """Send a notice to matching students once per version. Returns (sent, failed)."""
    n = repo.get_notice(notice_id)
    if not n or n["status"] != "active":
        return 0, 0
    text = format_notice(n)
    sent = failed = 0
    for s in repo.matching_students(n["programme"], n["semester"]):
        if repo.has_delivery(notice_id, s["chat_id"], n["version"]):
            continue
        ok = send(s["chat_id"], text)
        repo.record_delivery(notice_id, s["chat_id"], n["version"], "sent" if ok else "failed")
        sent += ok
        failed += (not ok)
    return sent, failed


def send_due_reminders(repo, send, offsets, today=None):
    """Send reminders for deadlines that crossed a threshold. Returns number of messages sent."""
    today = today or date.today()
    count = 0
    for r in repo.pending_reminders(offsets, today):
        when = "today" if r["days_left"] == 0 else f"in {r['days_left']} day(s) ({r['due_date']})"
        text = (f"Reminder: {r['description']} is due {when}.\n"
                f"Notice: {r['title']}\n{r['url'] if not r['url'].startswith('manual:') else ''}").strip()
        for s in repo.matching_students(r["programme"], r["semester"]):
            count += bool(send(s["chat_id"], text))
        repo.mark_reminders_sent(r["deadline_id"], r["offsets_due"])
    return count
