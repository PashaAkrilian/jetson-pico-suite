Master-slave edge telemetry & anomaly detection pipeline between **Jetson Nano** (master) and **Raspberry Pi Pico** (slave) over USB Serial (`/dev/ttyACM0`, 115200 baud).

## Components
- `pico/main.py`: Periodic JSON telemetry (`seq`, `uptime_ms`, `pico_temp_c`, `led_mode`), `PING`, and `MODE`/`INTERVAL` command handling.
- `jetson/anomaly_detector.py`: Rolling z-score + threshold anomaly detector (`OK`, `WARN`, `CRIT`).
- `jetson/storage.py`: Append-only CSV and SQLite (`telemetry` table) persistence.
- `jetson/pipeline_host.py`: Serial reader, reconnect loop, mode feedback, and logger.

## Quick Test
```bash
python3 -m py_compile jetson/anomaly_detector.py jetson/storage.py jetson/pipeline_host.py
python3 jetson/pipeline_host.py --max-rows 5
sqlite3 data/telemetry.sqlite3 "SELECT id, seq, jetson_temp_c, pico_temp_c, mode, is_anomaly, reason FROM telemetry;"
