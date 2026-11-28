import os
import subprocess

from alerts.store import AlarmStore


def test_runner_dry_run_and_list(tmp_path):
    db = tmp_path / "runner.db"
    store = AlarmStore(str(db))
    store.create_alarm("THYAO", "fiyat_ustu", ">", 1, "telegram")

    env = os.environ.copy()
    env["BIST_DB_PATH"] = str(db)
    env["BIST_DEMO"] = "1"

    out_list = subprocess.run(["python", "alerts_runner.py", "--list"], cwd="/home/ubuntu/bist_analiz_v2", env=env, capture_output=True, text=True, check=False)
    assert out_list.returncode == 0
    assert "Aktif Alarmlar" in out_list.stdout or "Aktif alarm" in out_list.stdout

    out_dry = subprocess.run(["python", "alerts_runner.py", "--dry-run"], cwd="/home/ubuntu/bist_analiz_v2", env=env, capture_output=True, text=True, check=False)
    assert out_dry.returncode in {0, 2}
    assert "DRY-RUN" in out_dry.stdout or "Tetiklenen" in out_dry.stdout or "Tetiklenen alarm yok" in out_dry.stdout
