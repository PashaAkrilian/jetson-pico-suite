#!/usr/bin/env python3
"""Lightweight local web dashboard for Jetson + Pico thermal telemetry."""

import argparse
import csv
import glob
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)
TEMPLATE_PATH = os.path.join(BASE_DIR, "templates", "index.html")
DEFAULT_SQLITE_PATH = os.path.join(PROJECT_DIR, "telemetry.sqlite3")
DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8080
DEFAULT_LIMIT = 60
MAX_LIMIT = 500


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_live_jetson_zones() -> Dict[str, float]:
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
                temp_c = round(int(f.read().strip()) / 1000.0, 2)
            if -50.0 <= temp_c <= 150.0:
                zones[zone_name] = temp_c
        except (OSError, ValueError):
            continue
    return zones


def determine_mode(temp_c: Optional[float], warn_temp: float, crit_temp: float) -> str:
    if temp_c is None:
        return "OK"
    if temp_c >= crit_temp:
        return "CRIT"
    if temp_c >= warn_temp:
        return "WARN"
    return "OK"


def _parse_zones(raw: Optional[str]) -> Dict[str, float]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except (ValueError, TypeError):
        pass
    return {}


def _to_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def load_from_sqlite(path: str, limit: int) -> List[Dict[str, Any]]:
    if not path or not os.path.exists(path):
        return []
    conn = sqlite3.connect(path, timeout=3.0)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(
            """
            SELECT id, timestamp, jetson_temp_c, pico_temp_c, mode, ok, error, zones_json
            FROM telemetry
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        )
        rows = cur.fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()

    history: List[Dict[str, Any]] = []
    for row in reversed(rows):
        history.append(
            {
                "id": row["id"],
                "timestamp": row["timestamp"],
                "jetson_temp_c": _to_float(row["jetson_temp_c"]),
                "pico_temp_c": _to_float(row["pico_temp_c"]),
                "mode": row["mode"],
                "ok": bool(row["ok"]),
                "error": row["error"] or "",
                "zones": _parse_zones(row["zones_json"]),
            }
        )
    return history


def load_from_csv(path: str, limit: int) -> List[Dict[str, Any]]:
    if not path or not os.path.exists(path):
        return []
    rows: List[Dict[str, Any]] = []
    try:
        with open(path, "r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader, start=1):
                rows.append(
                    {
                        "id": idx,
                        "timestamp": row.get("timestamp", ""),
                        "jetson_temp_c": _to_float(row.get("jetson_temp_c")),
                        "pico_temp_c": _to_float(row.get("pico_temp_c")),
                        "mode": row.get("mode", "OK"),
                        "ok": str(row.get("ok", "0")) in ("1", "true", "True"),
                        "error": row.get("error", ""),
                        "zones": _parse_zones(row.get("zones_json")),
                    }
                )
    except OSError:
        return []
    return rows[-limit:]


def compute_stats(history: List[Dict[str, Any]]) -> Dict[str, Any]:
    jetson_vals = [
        item["jetson_temp_c"]
        for item in history
        if item.get("jetson_temp_c") is not None
    ]
    pico_vals = [
        item["pico_temp_c"]
        for item in history
        if item.get("pico_temp_c") is not None
    ]
    return {
        "samples": len(history),
        "jetson_min": round(min(jetson_vals), 2) if jetson_vals else None,
        "jetson_max": round(max(jetson_vals), 2) if jetson_vals else None,
        "jetson_avg": (
            round(sum(jetson_vals) / len(jetson_vals), 2) if jetson_vals else None
        ),
        "pico_min": round(min(pico_vals), 2) if pico_vals else None,
        "pico_max": round(max(pico_vals), 2) if pico_vals else None,
        "pico_avg": round(sum(pico_vals) / len(pico_vals), 2) if pico_vals else None,
    }


class DashboardServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(
        self,
        server_address: Any,
        sqlite_path: Optional[str],
        csv_path: Optional[str],
        warn_temp: float,
        crit_temp: float,
    ) -> None:
        self.sqlite_path = sqlite_path
        self.csv_path = csv_path
        self.warn_temp = warn_temp
        self.crit_temp = crit_temp
        super().__init__(server_address, DashboardHandler)

    def get_telemetry_payload(self, limit: int) -> Dict[str, Any]:
        source = "live-jetson"
        history: List[Dict[str, Any]] = []

        if self.sqlite_path:
            history = load_from_sqlite(self.sqlite_path, limit)
            if history:
                source = "sqlite"
        if not history and self.csv_path:
            history = load_from_csv(self.csv_path, limit)
            if history:
                source = "csv"

        if history:
            latest = history[-1]
        else:
            zones = read_live_jetson_zones()
            jetson_temp = round(max(zones.values()), 2) if zones else None
            latest = {
                "id": 0,
                "timestamp": utc_now_iso(),
                "jetson_temp_c": jetson_temp,
                "pico_temp_c": None,
                "mode": determine_mode(jetson_temp, self.warn_temp, self.crit_temp),
                "ok": False,
                "error": "No telemetry log yet; showing live Jetson thermal zones only",
                "zones": zones,
            }
            history = [latest]

        return {
            "source": source,
            "thresholds": {"warn": self.warn_temp, "crit": self.crit_temp},
            "latest": latest,
            "stats": compute_stats(history),
            "history": history,
        }


class DashboardHandler(BaseHTTPRequestHandler):
    server: DashboardServer

    def log_message(self, format: str, *args: Any) -> None:
        # Keep logs concise and readable on stdout.
        sys.stdout.write(
            "[%s] %s - %s\n" % (utc_now_iso(), self.address_string(), format % args)
        )
        sys.stdout.flush()

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status: int, html: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            try:
                with open(TEMPLATE_PATH, "rb") as f:
                    self._send_html(HTTPStatus.OK, f.read())
            except OSError as exc:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"ok": False, "error": "Template missing: %s" % exc},
                )
            return

        if path == "/api/health":
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "service": "thermal-telemetry-web",
                    "timestamp": utc_now_iso(),
                },
            )
            return

        if path == "/api/telemetry":
            qs = parse_qs(parsed.query)
            limit = DEFAULT_LIMIT
            if "limit" in qs and qs["limit"]:
                try:
                    limit = max(1, min(MAX_LIMIT, int(qs["limit"][0])))
                except ValueError:
                    limit = DEFAULT_LIMIT
            payload = self.server.get_telemetry_payload(limit)
            self._send_json(HTTPStatus.OK, payload)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Lightweight local web dashboard for thermal-telemetry."
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help="Bind address")
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help="HTTP port (default: 8080)"
    )
    parser.add_argument(
        "--sqlite",
        dest="sqlite_path",
        default=DEFAULT_SQLITE_PATH,
        help="SQLite database path produced by telemetry_host.py",
    )
    parser.add_argument(
        "--csv",
        dest="csv_path",
        default=None,
        help="Optional CSV fallback path produced by telemetry_host.py",
    )
    parser.add_argument(
        "--warn-temp",
        type=float,
        default=60.0,
        help="Warning threshold in Celsius",
    )
    parser.add_argument(
        "--crit-temp",
        type=float,
        default=75.0,
        help="Critical threshold in Celsius",
    )
    return parser


def main() -> int:
    args = build_arg_parser().parse_args()
    httpd = DashboardServer(
        (args.host, args.port),
        sqlite_path=args.sqlite_path,
        csv_path=args.csv_path,
        warn_temp=args.warn_temp,
        crit_temp=args.crit_temp,
    )
    print(
        "[%s] Thermal Telemetry Dashboard listening on http://%s:%d (sqlite=%s, csv=%s)"
        % (utc_now_iso(), args.host, args.port, args.sqlite_path, args.csv_path),
        flush=True,
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[%s] Shutting down dashboard..." % utc_now_iso(), flush=True)
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
