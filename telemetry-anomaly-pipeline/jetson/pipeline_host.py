import argparse
from datetime import datetime, timezone
import glob
import json
from pathlib import Path
import time
import serial

from anomaly_detector import RollingAnomalyDetector
from storage import TelemetryStorage


def read_jetson_temp():
    temps = []
    for path in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        try:
            with open(path, "r", encoding="utf-8") as f:
                temps.append(int(f.read().strip()) / 1000.0)
        except OSError:
            pass
    return round(max(temps), 2) if temps else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default="/dev/ttyACM0")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--csv", default="data/telemetry.csv")
    parser.add_argument("--db", default="data/telemetry.sqlite3")
    parser.add_argument("--max-rows", type=int, default=0)
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent.parent
    storage = TelemetryStorage(base_dir / args.csv, base_dir / args.db)
    detector = RollingAnomalyDetector()

    rows_written = 0
    last_mode = None

    try:
        while True:
            try:
                with serial.Serial(args.port, args.baud, timeout=2) as ser:
                    ser.reset_input_buffer()
                    ser.write(b"PING\n")

                    while True:
                        line = ser.readline().decode(errors="ignore").strip()
                        if not line:
                            continue
                        try:
                            msg = json.loads(line)
                        except json.JSONDecodeError:
                            continue

                        if msg.get("type") != "telemetry":
                            continue

                        jetson_c = read_jetson_temp()
                        pico_c = msg.get("pico_temp_c")
                        seq = msg.get("seq")
                        ts_iso = datetime.now(timezone.utc).isoformat()

                        # Pantau anomali pada suhu gabungan tertinggi yang tersedia
                        candidates = [v for v in (jetson_c, pico_c) if isinstance(v, (int, float))]
                        metric = max(candidates) if candidates else None

                        mode, is_anom, z_score, reason = detector.evaluate(metric)

                        if mode != last_mode:
                            cmd = json.dumps({"cmd": "MODE", "mode": mode}) + "\n"
                            ser.write(cmd.encode())
                            last_mode = mode

                        row = (
                            ts_iso, seq, jetson_c, pico_c,
                            mode, is_anom, z_score, reason, json.dumps(msg)
                        )
                        storage.insert(row)
                        rows_written += 1

                        print(
                            f"[{mode}] seq={seq} jetson={jetson_c}C pico={pico_c}C "
                            f"anom={is_anom} z={z_score} ({reason})"
                        )

                        if args.max_rows and rows_written >= args.max_rows:
                            return
            except (serial.SerialException, OSError) as exc:
                print(f"Serial reconnect in 2s: {exc}")
                time.sleep(2)
    except KeyboardInterrupt:
        print("\nStopped by user.")
    finally:
        storage.close()


if __name__ == "__main__":
    main()
