import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path


class AlarmStore:
    def __init__(self, db_path: str | None = None):
        default_path = os.path.expanduser("~/.bist_analiz/alarms.db")
        self.db_path = os.environ.get("BIST_DB_PATH", db_path or default_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _migrate(self):
        with self.connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS alarms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kod TEXT NOT NULL,
                    tip TEXT NOT NULL,
                    operator TEXT,
                    esik REAL,
                    kanal TEXT NOT NULL,
                    hedef TEXT,
                    aktif INTEGER DEFAULT 1,
                    son_tetik TEXT,
                    olusturma TEXT NOT NULL,
                    note_text TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS alarm_gecmisi (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    alarm_id INTEGER,
                    kod TEXT NOT NULL,
                    mesaj TEXT,
                    tetik_zamani TEXT NOT NULL,
                    kanal TEXT,
                    durum TEXT,
                    hata TEXT,
                    FOREIGN KEY(alarm_id) REFERENCES alarms(id)
                )
                """
            )

    def create_alarm(self, kod, tip, operator, esik, kanal, hedef=None, aktif=1, note=None):
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO alarms (kod, tip, operator, esik, kanal, hedef, aktif, son_tetik, olusturma, note_text)
                VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
                """,
                (kod, tip, operator, esik, kanal, hedef, aktif, now, note),
            )
            return cur.lastrowid

    def update_alarm(self, alarm_id: int, **fields):
        if not fields:
            return
        keys = [f"{k} = ?" for k in fields]
        vals = list(fields.values()) + [alarm_id]
        with self.connect() as conn:
            conn.execute(f"UPDATE alarms SET {', '.join(keys)} WHERE id = ?", vals)

    def toggle_alarm(self, alarm_id: int, active: bool):
        self.update_alarm(alarm_id, aktif=1 if active else 0)

    def delete_alarm(self, alarm_id: int):
        with self.connect() as conn:
            conn.execute("DELETE FROM alarms WHERE id = ?", (alarm_id,))

    def list_alarms(self, active_only=False):
        sql = "SELECT * FROM alarms"
        params = []
        if active_only:
            sql += " WHERE aktif = 1"
        sql += " ORDER BY id DESC"
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def get_alarm(self, alarm_id: int):
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM alarms WHERE id = ?", (alarm_id,)).fetchone()
            return dict(row) if row else None

    def update_last_trigger(self, alarm_id: int, when_iso: str):
        self.update_alarm(alarm_id, son_tetik=when_iso)

    def add_history(self, alarm_id: int, kod: str, mesaj: str, kanal: str, durum: str, hata: str | None = None):
        now = datetime.utcnow().isoformat(timespec="seconds")
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO alarm_gecmisi (alarm_id, kod, mesaj, tetik_zamani, kanal, durum, hata)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (alarm_id, kod, mesaj, now, kanal, durum, hata),
            )

    def list_history(self, limit: int = 200):
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM alarm_gecmisi ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]
