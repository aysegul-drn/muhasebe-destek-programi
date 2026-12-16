"""FAZ 9 - Bildirim: console (uygulama içi telefon önizleme) veya Telegram Bot. FCM için send() içine ekleme yapılır."""
import json, urllib.request
from sqlalchemy.orm import Session
from .. import config as C
from ..models import Notification

def _telegram(text: str):
    try:
        req = urllib.request.Request(f"https://api.telegram.org/bot{C.TELEGRAM_BOT_TOKEN}/sendMessage",
                                     data=json.dumps({"chat_id": C.TELEGRAM_CHAT_ID, "text": text}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
    except Exception as e:
        print("Telegram gönderilemedi:", type(e).__name__)

def send(db: Session, title: str, body: str, level: str = "info", secret: str | None = None) -> None:
    """body içinde {code} yer tutucusu olabilir. Telegram modunda kod DB'ye yazılmaz."""
    real = body.replace("{code}", secret or "")
    if C.NOTIFY_MODE == "telegram" and C.TELEGRAM_BOT_TOKEN and C.TELEGRAM_CHAT_ID:
        _telegram(f"{title}\n{real}")
        stored = body.replace("{code}", "••••••") if secret else body
    else:
        stored = real
    db.add(Notification(level=level, title=title, body=stored))
    db.flush()
