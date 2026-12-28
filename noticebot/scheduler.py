"""Background jobs: scan every 15 minutes, reminders hourly (daytime), digest every morning."""
import logging

from . import broadcast, config, pipeline

log = logging.getLogger(__name__)


def start_scheduler(repo, llm, send):
    from apscheduler.schedulers.background import BackgroundScheduler  # imported lazily

    def alert(text):
        if config.ADMIN_CHAT_ID:
            send(config.ADMIN_CHAT_ID, text)

    def scan():
        pipeline.scan_all(repo, llm, send, config.load_sources(), alert=alert)

    def remind():
        broadcast.send_due_reminders(repo, send, config.REMINDER_OFFSETS_DAYS)

    def digest():
        broadcast.send_digests(repo, send)

    sched = BackgroundScheduler(timezone=config.TIMEZONE)
    sched.add_job(scan, "interval", minutes=config.SCAN_INTERVAL_MINUTES, id="scan",
                  max_instances=1, coalesce=True)
    sched.add_job(remind, "cron", hour="8-20", minute=0, id="remind", max_instances=1)
    sched.add_job(digest, "cron", hour=getattr(config, "DIGEST_HOUR", 8), minute=0, id="digest",
                  max_instances=1)
    sched.start()
    return sched
