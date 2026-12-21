#!/usr/bin/env python3
"""Jetson Nano host telemetry daemon for Raspberry Pi Pico over USB serial."""

import argparse
import csv
import glob
import json
import os
import signal
import sqlite3
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

import serial

DEFAULT_PORT = "/dev/ttyACM0"
DEFAULT_BAUD = 115200
DEFAULT_INTERVAL = 2.0
DEFAULT_TIMEOUT = 2.0
DEFAULT_RECONNECT_DELAY = 3.0
DEFAULT_WARN_TEMP = 60.0
DEFAULT_CRIT_TEMP = 75.0
MAX_CONSECUTIVE_TIMEOUTS = 3


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_jetson_thermal_zones() -> Dict[str, float]:
    """Read all readable Jetson thermal zones in degrees Celsius."""
    zones: Dict[str, float] = {}
    for zone_dir in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
        temp_path = os.path.join(zone_dir, "temp")
        type_path = os.path.join(zone_dir, "type")
        zone_name = os.path.basename(zone_dir)
        try:
            if os.path.exists(type_path):
                with open(type_path, "r", encoding="utf-8") as tf:
                    label = tf.read().strip()
                    if label:
                        zone_name = label
            with open(temp_path, "r", encoding="utf-8") as f:
                raw_val = int(f.read().strip())
            temp_c = round(raw_val / 1000.0, 2)
            if -50.0 <= temp_c <= 150.0:
                zones[zone_name] = temp_c
        except (OSError, ValueError):
            continue
    return zones


def read_jetson_temp() -> Tuple[Optional[float], Dict[str, float]]:
    """Return (max_temp_c, zones_dict) from /sys/class/thermal/thermal_zone*/temp."""
    zones = read_jetson_thermal_zones()
    if not zones:
        return None, {}
    return round(max(zones.values()), 2), zones


def determine_mode(
    temp_c: Optional[float],
    warn_temp: float = DEFAULT_WARN_TEMP,
    crit_temp: float = DEFAULT_CRIT_TEMP,
) -> str:
    if temp_c is None:
        return "OK"
    if temp_c >= crit_temp:
        return "CRIT"
    if temp_c >= warn_temp:
        return "WARN"
    return "OK"


class CsvLogger:
    FIELDNAMES = [
        "timestamp",
        "jetson_temp_c",
        "pico_temp_c",
        "mode",
        "ok",
        "error",
        "zones_json",
    ]

    def __init__(self, path: str) -> None:
        self.path = path
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        file_exists = os.path.exists(path) and os.path.getsize(path) > 0
        self._fp = open(path, "a", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._fp, fieldnames=self.FIELDNAMES)
        if not file_exists:
            self._writer.writeheader()
            self._fp.flush()

    def write(self, record: Dict[str, Any]) -> None:
        self._writer.writerow(
            {
                "timestamp": record["timestamp"],
                "jetson_temp_c": record["jetson_temp_c"],
                "pico_temp_c": record["pico_temp_c"],
                "mode": record["mode"],
                "ok": int(bool(record["ok"])),
                "error": record.get("error") or "",
                "zones_json": json.dumps(record.get("zones", {}), separators=(",", ":")),
            }
        )
        self._fp.flush()

    def close(self) -> None:
        if not self._fp.closed:
            self._fp.close()


class SqliteLogger:
    def __init__(self, path: str) -> None:
        self.path = path
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._conn = sqlite3.connect(path, timeout=5.0)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                jetson_temp_c REAL,
                pico_temp_c REAL,
                mode TEXT NOT NULL,
                ok INTEGER NOT NULL,
                error TEXT,
                zones_json TEXT
            )
            """
        )
        self._conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_telemetry_timestamp ON telemetry(timestamp)"
        )
        self._conn.commit()

    def write(self, record: Dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO telemetry (
                timestamp, jetson_temp_c, pico_temp_c, mode, ok, error, zones_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["timestamp"],
                record["jetson_temp_c"],
                record["pico_temp_c"],
                record["mode"],
                1 if record["ok"] else 0,
                record.get("error"),
                json.dumps(record.get("zones", {}), separators=(",", ":")),
            ),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()


def parse_json_line(raw_line: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    text = raw_line.strip()
    if not text:
        return None, "empty reply (timeout)"
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, "invalid JSON reply: %s (raw=%r)" % (exc, text)
    if not isinstance(data, dict):
        return None, "unexpected JSON reply type: %r" % (type(data).__name__,)
    return data, None


def open_serial_connection(port: str, baud: int, timeout: float) -> serial.Serial:
    ser = serial.Serial(port, baud, timeout=timeout, write_timeout=timeout)
    time.sleep(0.5)
    ser.reset_input_buffer()
    ser.reset_output_buffer()
    return ser


def send_and_receive(
    ser: serial.Serial, line: str
) -> Tuple[str, Optional[Dict[str, Any]], Optional[str]]:
    ser.write((line.strip() + "\n").encode("utf-8"))
    ser.flush()
    raw = ser.readline().decode("utf-8", errors="replace").strip()
    parsed, err = parse_json_line(raw)
    return raw, parsed, err


def ping_pico(
    ser: serial.Serial, retries: int = 2
) -> Tuple[str, Optional[Dict[str, Any]], Optional[str]]:
    raw = ""
    parsed: Optional[Dict[str, Any]] = None
    err: Optional[str] = "no ping attempts"
    for _ in range(max(1, retries)):
        raw, parsed, err = send_and_receive(ser, "PING")
        if parsed and parsed.get("ok") and parsed.get("reply") == "PONG":
            return raw, parsed, None
        time.sleep(0.2)
    return raw, parsed, err


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Jetson Nano thermal telemetry host for Raspberry Pi Pico."
    )
    parser.add_argument("--port", default=DEFAULT_PORT, help="Serial device path")
    parser.add_argument("--baud", type=int, default=DEFAULT_BAUD, help="Serial baud rate")
    parser.add_argument(
        "--interval",
        type=float,
        default=DEFAULT_INTERVAL,
        help="Sampling interval in seconds",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help="Serial read/write timeout in seconds",
    )
    parser.add_argument(
        "--reconnect-delay",
        type=float,
        default=DEFAULT_RECONNECT_DELAY,
        help="Delay in seconds before reconnecting after serial errors",
    )
    parser.add_argument(
        "--warn-temp",
        type=float,
        default=DEFAULT_WARN_TEMP,
        help="Warning threshold in Celsius",
    )
    parser.add_argument(
        "--crit-temp",
        type=float,
        default=DEFAULT_CRIT_TEMP,
        help="Critical threshold in Celsius",
    )
    parser.add_argument("--csv", dest="csv_path", help="Optional CSV output path")
    parser.add_argument(
        "--sqlite", dest="sqlite_path", help="Optional SQLite database output path"
    )
    parser.add_argument(
        "--count",
        type=int,
        default=0,
        help="Number of telemetry samples to send before exiting (0 = infinite)",
    )
    parser.add_argument(
        "--skip-ping",
        action="store_true",
        help="Skip initial PING handshake on connect",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress per-sample stdout logging",
    )
    return parser


def main() -> int:
    args = build_arg_parser().parse_args()

    stop_requested = False

    def _handle_signal(_signum: int, _frame: Any) -> None:
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    csv_logger = CsvLogger(args.csv_path) if args.csv_path else None
    sqlite_logger = SqliteLogger(args.sqlite_path) if args.sqlite_path else None

    ser: Optional[serial.Serial] = None
    samples_sent = 0
    consecutive_timeouts = 0

    try:
        while not stop_requested:
            if ser is None or not ser.is_open:
                try:
                    if not args.quiet:
                        print(
                            "[%s] Connecting to %s @ %d..."
                            % (utc_now_iso(), args.port, args.baud),
                            flush=True,
                        )
                    ser = open_serial_connection(args.port, args.baud, args.timeout)
                    consecutive_timeouts = 0
                    if not args.skip_ping:
                        raw_ping, ping_reply, ping_err = ping_pico(ser)
                        if not args.quiet:
                            print(
                                "[%s] PING reply: %s"
                                % (utc_now_iso(), raw_ping or ping_err),
                                flush=True,
                            )
                        if ping_err and not ping_reply:
                            raise serial.SerialException(
                                "PING handshake failed: %s" % ping_err
                            )
                except (serial.SerialException, OSError) as exc:
                    if not args.quiet:
                        print(
                            "[%s] Serial connect error (%s). Retrying in %.1fs..."
                            % (utc_now_iso(), exc, args.reconnect_delay),
                            file=sys.stderr,
                            flush=True,
                        )
                    if ser is not None:
                        try:
                            ser.close()
                        except OSError:
                            pass
                        ser = None
                    if args.count > 0 and samples_sent >= args.count:
                        break
                    time.sleep(args.reconnect_delay)
                    continue

            temp_c, zones = read_jetson_temp()
            mode = determine_mode(temp_c, args.warn_temp, args.crit_temp)
            payload = {"jetson_temp_c": temp_c, "mode": mode}

            try:
                raw_reply, reply_obj, parse_err = send_and_receive(
                    ser, json.dumps(payload, separators=(",", ":"))
                )
            except (serial.SerialException, OSError) as exc:
                if not args.quiet:
                    print(
                        "[%s] Serial I/O error (%s). Reconnecting..."
                        % (utc_now_iso(), exc),
                        file=sys.stderr,
                        flush=True,
                    )
                try:
                    ser.close()
                except OSError:
                    pass
                ser = None
                time.sleep(args.reconnect_delay)
                continue

            pico_temp_c = None
            ok = False
            error_msg = parse_err

            if reply_obj is not None:
                consecutive_timeouts = 0
                ok = bool(reply_obj.get("ok", False))
                pico_temp_c = reply_obj.get("pico_temp_c")
                if not ok and not error_msg:
                    error_msg = str(reply_obj.get("error", "pico returned ok=false"))
            elif parse_err == "empty reply (timeout)":
                consecutive_timeouts += 1

            record = {
                "timestamp": utc_now_iso(),
                "jetson_temp_c": temp_c,
                "pico_temp_c": pico_temp_c,
                "mode": mode,
                "ok": ok,
                "error": error_msg,
                "zones": zones,
            }

            if csv_logger is not None:
                csv_logger.write(record)
            if sqlite_logger is not None:
                sqlite_logger.write(record)

            if not args.quiet:
                print(
                    "[%s] Sent: %s | Reply: %s"
                    % (record["timestamp"], json.dumps(payload), raw_reply or error_msg),
                    flush=True,
                )

            samples_sent += 1
            if args.count > 0 and samples_sent >= args.count:
                break

            if consecutive_timeouts >= MAX_CONSECUTIVE_TIMEOUTS:
                if not args.quiet:
                    print(
                        "[%s] %d consecutive timeouts; resetting serial connection..."
                        % (utc_now_iso(), consecutive_timeouts),
                        file=sys.stderr,
                        flush=True,
                    )
                try:
                    ser.close()
                except OSError:
                    pass
                ser = None
                time.sleep(args.reconnect_delay)
                continue

            # Sleep in small chunks so SIGINT/SIGTERM exits promptly.
            deadline = time.monotonic() + max(0.0, args.interval)
            while not stop_requested and time.monotonic() < deadline:
                time.sleep(min(0.2, max(0.0, deadline - time.monotonic())))
    finally:
        if ser is not None:
            try:
                ser.close()
            except OSError:
                pass
        if csv_logger is not None:
            csv_logger.close()
        if sqlite_logger is not None:
            sqlite_logger.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
