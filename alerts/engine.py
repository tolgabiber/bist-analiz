from datetime import datetime, timedelta

from analysis.indicators import moving_average, rsi

ALARM_TYPES = {
    "fiyat_ustu": "Fiyat üstü",
    "fiyat_alti": "Fiyat altı",
    "gunluk_degisim_ustu": "Günlük % değişim üstü",
    "gunluk_degisim_alti": "Günlük % değişim altı",
    "rsi_ustu": "RSI üstü",
    "rsi_alti": "RSI altı",
    "ma50_ustu": "MA50 üstü",
    "ma50_alti": "MA50 altı",
    "ma200_ustu": "MA200 üstü",
    "ma200_alti": "MA200 altı",
    "yaklasik_52h": "52H zirvesine yakınlık",
    "hacim_kat_ustu": "Hacim ortalamanın X katı",
}


def parse_iso(s: str | None):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def cooldown_ok(last_trigger_iso: str | None, cooldown_hours: int) -> bool:
    if cooldown_hours <= 0:
        return True
    last = parse_iso(last_trigger_iso)
    if last is None:
        return True
    return datetime.utcnow() - last >= timedelta(hours=cooldown_hours)


def compute_metrics(df):
    close = df["Close"]
    last = float(close.iloc[-1])
    prev = float(close.iloc[-2])
    daily_change = (last / prev - 1) * 100
    rs = float(rsi(close).iloc[-1])
    ma50 = float(moving_average(close, 50).iloc[-1])
    ma200 = float(moving_average(close, 200).iloc[-1])
    y52_high = float(df["High"].tail(252).max())
    near_52h = (y52_high - last) / y52_high * 100 if y52_high > 0 else None
    vol_mult = float(df["Volume"].iloc[-1] / df["Volume"].tail(63).mean())
    return {
        "fiyat": last,
        "gunluk_degisim": daily_change,
        "rsi": rs,
        "ma50": ma50,
        "ma200": ma200,
        "yaklasik_52h": near_52h,
        "hacim_kat": vol_mult,
    }


def evaluate_condition(alarm_type: str, threshold: float, metrics: dict) -> tuple[bool, float | None, str]:
    cur = None
    if alarm_type == "fiyat_ustu":
        cur = metrics["fiyat"]
        return cur > threshold, cur, "fiyat"
    if alarm_type == "fiyat_alti":
        cur = metrics["fiyat"]
        return cur < threshold, cur, "fiyat"
    if alarm_type == "gunluk_degisim_ustu":
        cur = metrics["gunluk_degisim"]
        return cur > threshold, cur, "gunluk_degisim"
    if alarm_type == "gunluk_degisim_alti":
        cur = metrics["gunluk_degisim"]
        return cur < threshold, cur, "gunluk_degisim"
    if alarm_type == "rsi_ustu":
        cur = metrics["rsi"]
        return cur > threshold, cur, "rsi"
    if alarm_type == "rsi_alti":
        cur = metrics["rsi"]
        return cur < threshold, cur, "rsi"
    if alarm_type == "ma50_ustu":
        cur = metrics["fiyat"]
        return cur > metrics["ma50"], cur, "fiyat_vs_ma50"
    if alarm_type == "ma50_alti":
        cur = metrics["fiyat"]
        return cur < metrics["ma50"], cur, "fiyat_vs_ma50"
    if alarm_type == "ma200_ustu":
        cur = metrics["fiyat"]
        return cur > metrics["ma200"], cur, "fiyat_vs_ma200"
    if alarm_type == "ma200_alti":
        cur = metrics["fiyat"]
        return cur < metrics["ma200"], cur, "fiyat_vs_ma200"
    if alarm_type == "yaklasik_52h":
        cur = metrics["yaklasik_52h"]
        return cur is not None and cur <= threshold, cur, "yaklasik_52h"
    if alarm_type == "hacim_kat_ustu":
        cur = metrics["hacim_kat"]
        return cur > threshold, cur, "hacim_kat"
    return False, None, "bilinmiyor"


def format_alarm_message(alarm: dict, current_value, key: str) -> str:
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    return (
        f"<b>Alarm Tetiklendi</b>\n"
        f"Hisse: <b>{alarm['kod']}</b>\n"
        f"Alarm Tipi: {ALARM_TYPES.get(alarm['tip'], alarm['tip'])}\n"
        f"Eşik: {alarm.get('esik')}\n"
        f"Güncel Değer ({key}): {current_value}\n"
        f"Zaman: {now}\n"
        f"Yatırım tavsiyesi değildir."
    )


def kontrol_et(store, fetcher, cooldown_hours: int = 6, dry_run: bool = False):
    tetiklenenler = []
    alarms = store.list_alarms(active_only=True)

    for alarm in alarms:
        if not cooldown_ok(alarm.get("son_tetik"), cooldown_hours):
            continue

        result = fetcher(alarm["kod"])
        if result is None or result.df is None or len(result.df) < 210:
            continue

        metrics = compute_metrics(result.df)
        ok, current_value, key = evaluate_condition(alarm["tip"], float(alarm.get("esik", 0) or 0), metrics)
        if not ok:
            continue

        msg = format_alarm_message(alarm, current_value, key)
        item = {
            "alarm": alarm,
            "mesaj": msg,
            "current_value": current_value,
            "metric_key": key,
        }
        tetiklenenler.append(item)

        if not dry_run:
            now_iso = datetime.utcnow().isoformat(timespec="seconds")
            store.update_last_trigger(alarm["id"], now_iso)

    return tetiklenenler
