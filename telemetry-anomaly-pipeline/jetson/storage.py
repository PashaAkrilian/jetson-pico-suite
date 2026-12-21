import csv
from pathlib import Path
import sqlite3


class TelemetryStorage:
    def __init__(self, csv_path, db_path):
        self.csv_path = Path(csv_path)
        self.db_path = Path(db_path)
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._init_csv()
        self.conn = sqlite3.connect(self.db_path)
        self._init_db()

    def _init_csv(self):
        if not self.csv_path.exists():
            with self.csv_path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "ts_iso", "seq", "jetson_temp_c", "pico_temp_c",
                    "mode", "is_anomaly", "z_score", "reason", "raw_json"
                ])

    def _init_db(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts_iso TEXT NOT NULL,
                    seq INTEGER,
                    jetson_temp_c REAL,
                    pico_temp_c REAL,
                    mode TEXT NOT NULL,
                    is_anomaly INTEGER NOT NULL,
                    z_score REAL,
                    reason TEXT,
                    raw_json TEXT
                )
            """)

    def insert(self, row):
        with self.csv_path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(row)

        with self.conn:
            self.conn.execute("""
                INSERT INTO telemetry (
                    ts_iso, seq, jetson_temp_c, pico_temp_c,
                    mode, is_anomaly, z_score, reason, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, row)

    def close(self):
        self.conn.close()
