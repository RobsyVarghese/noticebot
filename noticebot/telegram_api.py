"""Outbound Telegram messages through the plain Bot API (usable from scheduler threads)."""
import logging

import requests

from . import config

log = logging.getLogger(__name__)


def make_sender(token=None):
    token = token or config.TELEGRAM_BOT_TOKEN

    def send(chat_id, text, buttons=None):
        """Return True if Telegram accepted the message.
        `buttons` is a list of rows, each row a list of (label, callback_data) pairs."""
        payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": False}
        if buttons:
            payload["reply_markup"] = {"inline_keyboard": [
                [{"text": label, "callback_data": data} for label, data in row] for row in buttons]}
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                              json=payload, timeout=20)
            if r.status_code != 200:
                log.warning("sendMessage %s -> %s %s", chat_id, r.status_code, r.text[:200])
            return r.status_code == 200
        except requests.RequestException as exc:
            log.warning("sendMessage %s failed: %s", chat_id, exc)
            return False

    return send
