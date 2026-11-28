import argparse
import os
import time

from dotenv import load_dotenv

from alerts.engine import kontrol_et
from alerts.notify import eposta_gonder, telegram_gonder
from alerts.store import AlarmStore
from data.fetcher import fetch_symbol

load_dotenv()


def _fetcher(symbol):
    return fetch_symbol(symbol, ttl=120)


def process_once(store: AlarmStore, dry_run: bool = False):
    triggered = kontrol_et(store, _fetcher, cooldown_hours=6, dry_run=dry_run)
    if not triggered:
        print("Tetiklenen alarm yok.")
        return 0

    print(f"Tetiklenen alarm sayısı: {len(triggered)}")
    failures = 0

    for item in triggered:
        alarm = item["alarm"]
        msg = item["mesaj"]
        kanal = alarm["kanal"]
        aid = alarm["id"]

        if dry_run:
            print(f"[DRY-RUN] {alarm['kod']} | {alarm['tip']} | kanal={kanal}")
            continue

        sends = []
        if kanal in {"telegram", "her_ikisi"}:
            ok, err = telegram_gonder(msg)
            sends.append(("telegram", ok, err))
        if kanal in {"email", "her_ikisi"}:
            hedef = alarm.get("hedef") or os.getenv("SMTP_TO", "")
            cfg_override = None
            if hedef:
                cfg_override = {
                    "host": os.getenv("SMTP_HOST"),
                    "port": os.getenv("SMTP_PORT"),
                    "user": os.getenv("SMTP_USER"),
                    "password": os.getenv("SMTP_PASSWORD"),
                    "from": os.getenv("SMTP_FROM"),
                    "to": hedef,
                    "tls": os.getenv("SMTP_TLS", "starttls"),
                }
            ok, err = eposta_gonder(f"BIST Alarm: {alarm['kod']}", msg, ayarlar=cfg_override)
            sends.append(("email", ok, err))

        for channel, ok, err in sends:
            if ok:
                store.add_history(aid, alarm["kod"], msg, channel, "ok", None)
                print(f"Gönderildi: alarm#{aid} kanal={channel}")
            else:
                store.add_history(aid, alarm["kod"], msg, channel, "hata", err)
                failures += 1
                print(f"Hata: alarm#{aid} kanal={channel} -> {err}")

    return 2 if failures else 0


def list_alarms(store: AlarmStore):
    rows = store.list_alarms(active_only=True)
    if not rows:
        print("Aktif alarm yok.")
        return 0
    print("Aktif Alarmlar:")
    for r in rows:
        print(f"- #{r['id']} {r['kod']} | {r['tip']} | eşik={r['esik']} | kanal={r['kanal']} | aktif={r['aktif']}")
    return 0


def main():
    parser = argparse.ArgumentParser(description="BIST Analiz Alarm Çalıştırıcı")
    parser.add_argument("--loop", action="store_true", help="Periyodik çalıştır")
    parser.add_argument("--interval", type=int, default=900, help="Döngü aralığı (sn)")
    parser.add_argument("--dry-run", action="store_true", help="Bildirim göndermeden tetiklenecek alarmları göster")
    parser.add_argument("--list", action="store_true", help="Aktif alarmları listele")

    args = parser.parse_args()
    store = AlarmStore()

    if args.list:
        return list_alarms(store)

    if args.loop:
        while True:
            code = process_once(store, dry_run=args.dry_run)
            print(f"Sonuç kodu: {code}. {args.interval} sn bekleniyor...")
            time.sleep(max(args.interval, 1))
    else:
        return process_once(store, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
