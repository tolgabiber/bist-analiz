import os
import smtplib
from email.mime.text import MIMEText

import requests
from dotenv import load_dotenv

load_dotenv()


def telegram_gonder(mesaj: str, token: str | None = None, chat_id: str | None = None):
    token = token or os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        return False, "Telegram ayarları eksik: TELEGRAM_BOT_TOKEN ve/veya TELEGRAM_CHAT_ID tanımlı değil."

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        res = requests.post(
            url,
            json={"chat_id": chat_id, "text": mesaj, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=6,
        )
        if res.status_code != 200:
            return False, f"Telegram gönderimi başarısız (HTTP {res.status_code})."
        payload = res.json()
        if not payload.get("ok"):
            return False, f"Telegram API hatası: {payload.get('description', 'bilinmeyen hata')}"
        return True, None
    except Exception as exc:
        return False, f"Telegram gönderim hatası: {exc}"


def smtp_settings_from_env():
    return {
        "host": os.getenv("SMTP_HOST"),
        "port": os.getenv("SMTP_PORT"),
        "user": os.getenv("SMTP_USER"),
        "password": os.getenv("SMTP_PASSWORD"),
        "from": os.getenv("SMTP_FROM"),
        "to": os.getenv("SMTP_TO"),
        "tls": os.getenv("SMTP_TLS", "starttls"),
    }


def eposta_gonder(konu: str, mesaj: str, ayarlar: dict | None = None):
    cfg = ayarlar or smtp_settings_from_env()
    required = ["host", "port", "user", "password", "from", "to"]
    missing = [k for k in required if not cfg.get(k)]
    if missing:
        return False, f"E-posta ayarları eksik: {', '.join(missing)}"

    msg = MIMEText(mesaj, "plain", "utf-8")
    msg["Subject"] = konu
    msg["From"] = cfg["from"]
    msg["To"] = cfg["to"]

    mode = (cfg.get("tls") or "starttls").lower()
    port = int(cfg["port"])

    try:
        if mode == "ssl":
            with smtplib.SMTP_SSL(cfg["host"], port, timeout=8) as server:
                server.login(cfg["user"], cfg["password"])
                server.sendmail(cfg["from"], [cfg["to"]], msg.as_string())
        else:
            with smtplib.SMTP(cfg["host"], port, timeout=8) as server:
                server.ehlo()
                if mode == "starttls":
                    server.starttls()
                    server.ehlo()
                server.login(cfg["user"], cfg["password"])
                server.sendmail(cfg["from"], [cfg["to"]], msg.as_string())
        return True, None
    except Exception as exc:
        return False, f"E-posta gönderim hatası: {exc}"


def kanal_durumu():
    telegram_ok = bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"))
    smtp_cfg = smtp_settings_from_env()
    smtp_ok = all(smtp_cfg.get(k) for k in ["host", "port", "user", "password", "from", "to"])
    return {"telegram": telegram_ok, "email": smtp_ok}
