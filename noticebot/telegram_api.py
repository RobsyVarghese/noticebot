"""Outbound Telegram messages through the plain Bot API (usable from scheduler threads)."""
import logging

import requests

from . import config

log = logging.getLogger(__name__)


def make_sender(token=None):
    token = token or config.TELEGRAM_BOT_TOKEN

    def send(chat_id, text):
        """Return True if Telegram accepted the message."""
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                              json={"chat_id": chat_id, "text": text,
                                    "disable_web_page_preview": False}, timeout=20)
            if r.status_code != 200:
                log.warning("sendMessage %s -> %s %s", chat_id, r.status_code, r.text[:200])
            return r.status_code == 200
        except requests.RequestException as exc:
            log.warning("sendMessage %s failed: %s", chat_id, exc)
            return False

    return send
