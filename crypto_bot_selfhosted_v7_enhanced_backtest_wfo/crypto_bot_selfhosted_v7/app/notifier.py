from __future__ import annotations
import smtplib, ssl
from email.message import EmailMessage
from typing import Any
import urllib.request, urllib.parse

class Notifier:
    def __init__(self, cfg: dict, log: Any):
        self.cfg = cfg.get("notifier", {}) or {}
        self.enabled = bool(self.cfg.get("enabled", False))
        self.log = log

    def _tg(self, text: str) -> None:
        tg = self.cfg.get("telegram", {}) or {}
        if not (self.enabled and tg.get("enabled", False)):
            return
        token = str(tg.get("bot_token","")).strip()
        chat_id = str(tg.get("chat_id","")).strip()
        if not token or not chat_id:
            return
        try:
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
            req = urllib.request.Request(url, data=data, method="POST")
            urllib.request.urlopen(req, timeout=10).read()
        except Exception as e:
            try:
                self.log.warn(f"Notifier TG failed: {e}")
            except Exception:
                pass

    def _email(self, subject: str, text: str) -> None:
        em = self.cfg.get("email", {}) or {}
        if not (self.enabled and em.get("enabled", False)):
            return
        host = str(em.get("smtp_host","")).strip()
        port = int(em.get("smtp_port", 587))
        user = str(em.get("username","")).strip()
        pwd = str(em.get("password","")).strip()
        to = str(em.get("to","")).strip()
        use_tls = bool(em.get("use_tls", True))
        if not host or not user or not pwd or not to:
            return
        msg = EmailMessage()
        msg["From"] = user
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(text)
        try:
            if use_tls:
                context = ssl.create_default_context()
                with smtplib.SMTP(host, port, timeout=15) as s:
                    s.starttls(context=context)
                    s.login(user, pwd)
                    s.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=15) as s:
                    s.login(user, pwd)
                    s.send_message(msg)
        except Exception as e:
            try:
                self.log.warn(f"Notifier email failed: {e}")
            except Exception:
                pass

    def notify(self, kind: str, text: str) -> None:
        if not self.enabled:
            return
        try:
            self._tg(f"[{kind}] {text}")
        except Exception:
            pass
        try:
            self._email(subject=f"Bot alert: {kind}", text=text)
        except Exception:
            pass
