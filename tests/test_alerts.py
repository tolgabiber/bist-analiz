import os
from datetime import datetime, timedelta
from types import SimpleNamespace

import pandas as pd

from alerts.engine import compute_metrics, cooldown_ok, evaluate_condition, kontrol_et
from alerts.notify import eposta_gonder, telegram_gonder
from alerts.store import AlarmStore


def sample_df(n=280):
    idx = pd.bdate_range("2025-01-01", periods=n)
    close = pd.Series([100 + i * 0.25 for i in range(n)], index=idx)
    open_ = close * 0.995
    high = close * 1.01
    low = close * 0.99
    vol = pd.Series([1_000_000 + (i % 20) * 80_000 for i in range(n)], index=idx)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol})


def test_store_crud(tmp_path):
    db = tmp_path / "alarms.db"
    store = AlarmStore(str(db))
    aid = store.create_alarm("THYAO", "fiyat_ustu", ">", 100, "telegram")
    items = store.list_alarms()
    assert len(items) == 1
    store.toggle_alarm(aid, False)
    assert store.get_alarm(aid)["aktif"] == 0
    store.update_alarm(aid, esik=123.0)
    assert float(store.get_alarm(aid)["esik"]) == 123.0
    store.delete_alarm(aid)
    assert len(store.list_alarms()) == 0


def test_cooldown_ok_logic():
    assert cooldown_ok(None, 6)
    old = (datetime.utcnow() - timedelta(hours=7)).isoformat(timespec="seconds")
    new = (datetime.utcnow() - timedelta(hours=1)).isoformat(timespec="seconds")
    assert cooldown_ok(old, 6)
    assert not cooldown_ok(new, 6)


def test_evaluate_condition_all_types():
    m = {"fiyat": 120, "gunluk_degisim": 3.2, "rsi": 66, "ma50": 115, "ma200": 105, "yaklasik_52h": 4.8, "hacim_kat": 1.9}
    checks = [
        ("fiyat_ustu", 110, True),
        ("fiyat_alti", 130, True),
        ("gunluk_degisim_ustu", 2.0, True),
        ("gunluk_degisim_alti", 4.0, True),
        ("rsi_ustu", 60, True),
        ("rsi_alti", 70, True),
        ("ma50_ustu", 0, True),
        ("ma50_alti", 0, False),
        ("ma200_ustu", 0, True),
        ("ma200_alti", 0, False),
        ("yaklasik_52h", 5.0, True),
        ("hacim_kat_ustu", 1.5, True),
    ]
    for alarm_type, threshold, expected in checks:
        ok, _, _ = evaluate_condition(alarm_type, threshold, m)
        assert ok is expected


def test_compute_metrics_keys():
    m = compute_metrics(sample_df())
    for k in ["fiyat", "gunluk_degisim", "rsi", "ma50", "ma200", "yaklasik_52h", "hacim_kat"]:
        assert k in m


def test_kontrol_et_with_cooldown(tmp_path):
    db = tmp_path / "alarms.db"
    store = AlarmStore(str(db))
    aid = store.create_alarm("THYAO", "fiyat_ustu", ">", 1, "telegram")
    past = (datetime.utcnow() - timedelta(hours=10)).isoformat(timespec="seconds")
    store.update_last_trigger(aid, past)

    fake = SimpleNamespace(df=sample_df())

    def fetcher(_):
        return fake

    out = kontrol_et(store, fetcher, cooldown_hours=6, dry_run=True)
    assert len(out) == 1

    now = datetime.utcnow().isoformat(timespec="seconds")
    store.update_last_trigger(aid, now)
    out2 = kontrol_et(store, fetcher, cooldown_hours=6, dry_run=True)
    assert len(out2) == 0


def test_telegram_missing_env(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    ok, err = telegram_gonder("test")
    assert not ok
    assert "eksik" in err.lower()


def test_eposta_missing_env(monkeypatch):
    for k in ["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM", "SMTP_TO"]:
        monkeypatch.delenv(k, raising=False)
    ok, err = eposta_gonder("Konu", "Mesaj")
    assert not ok
    assert "eksik" in err.lower()


def test_telegram_mocked_success(monkeypatch):
    class Resp:
        status_code = 200

        @staticmethod
        def json():
            return {"ok": True}

    def fake_post(*args, **kwargs):
        return Resp()

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "c")
    monkeypatch.setattr("alerts.notify.requests.post", fake_post)
    ok, err = telegram_gonder("x")
    assert ok and err is None


def test_smtp_mocked_success(monkeypatch):
    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def ehlo(self):
            return None

        def starttls(self):
            return None

        def login(self, *args, **kwargs):
            return None

        def sendmail(self, *args, **kwargs):
            return None

    monkeypatch.setattr("alerts.notify.smtplib.SMTP", FakeSMTP)
    cfg = {"host": "smtp.test", "port": "587", "user": "u", "password": "p", "from": "a@a.com", "to": "b@b.com", "tls": "starttls"}
    ok, err = eposta_gonder("Konu", "Mesaj", ayarlar=cfg)
    assert ok and err is None
