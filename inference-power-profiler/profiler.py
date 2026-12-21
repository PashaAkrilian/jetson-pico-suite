import argparse
import csv
from datetime import datetime, timezone
import glob
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import time

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False


def _parse_nvpmodel_output(output):
    match = re.search(r"NV Power Mode:\s*(.+)", output)
    if match:
        return match.group(1).strip()
    return None


def _read_nvpmodel_from_files():
    try:
        status_text = Path("/var/lib/nvpmodel/status").read_text(encoding="utf-8")
        mode_match = re.search(r"pmode:(\d+)", status_text)
        if not mode_match:
            return None
        mode_id = int(mode_match.group(1))
        conf_text = Path("/etc/nvpmodel.conf").read_text(encoding="utf-8")
        for line in conf_text.splitlines():
            conf_match = re.search(r"POWER_MODEL\s+ID=(\d+)\s+NAME=([^\s>]+)", line)
            if conf_match and int(conf_match.group(1)) == mode_id:
                return conf_match.group(2).strip()
        return f"ID={mode_id}"
    except OSError:
        return None


def get_nvpmodel():
    nvp_bin = shutil.which("nvpmodel") or "/usr/sbin/nvpmodel"
    for cmd in ([nvp_bin, "-q"], ["sudo", "-n", nvp_bin, "-q"]):
        try:
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=5,
            )
            parsed = _parse_nvpmodel_output(proc.stdout or "")
            if parsed:
                return parsed
        except (OSError, subprocess.SubprocessError):
            continue
    return _read_nvpmodel_from_files() or "unknown"

def read_max_temp_c():
    temps = []
    for path in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        try:
            with open(path, "r", encoding="utf-8") as f:
                temps.append(int(f.read().strip()) / 1000.0)
        except OSError:
            pass
    return round(max(temps), 2) if temps else None


def read_mem_used_mb():
    meminfo = {}
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    meminfo[parts[0].rstrip(":")] = int(parts[1])
        total = meminfo.get("MemTotal", 0)
        avail = meminfo.get("MemAvailable", 0)
        return round((total - avail) / 1024.0, 1)
    except OSError:
        return None


def run_workload_iteration(size):
    if HAS_NUMPY:
        a = np.random.rand(size, size).astype(np.float32)
        b = np.random.rand(size, size).astype(np.float32)
        c = a @ b
        return float(c[0, 0])
    # Fallback murni Python jika NumPy belum terpasang
    total = 0.0
    for i in range(size * size):
        total += (i * 0.001) ** 0.5
    return total


def init_storage(csv_path, db_path):
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    if not csv_path.exists():
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "ts_iso", "label", "nvpmodel", "clocks_locked", "backend",
                "size", "iterations", "avg_ms", "p95_ms", "fps",
                "temp_start_c", "temp_end_c", "mem_used_mb"
            ])

    conn = sqlite3.connect(db_path)
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS benchmarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts_iso TEXT NOT NULL,
                label TEXT,
                nvpmodel TEXT,
                clocks_locked INTEGER,
                backend TEXT,
                size INTEGER,
                iterations INTEGER,
                avg_ms REAL,
                p95_ms REAL,
                fps REAL,
                temp_start_c REAL,
                temp_end_c REAL,
                mem_used_mb REAL
            )
        """)
    return conn


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="baseline")
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--iterations", type=int, default=20)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--clocks-locked", action="store_true")
    parser.add_argument("--csv", default="data/benchmarks.csv")
    parser.add_argument("--db", default="data/benchmarks.sqlite3")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    csv_path = base_dir / args.csv
    db_path = base_dir / args.db

    backend = "numpy-fp32-matmul" if HAS_NUMPY else "python-math-loop"
    nvp = get_nvpmodel()

    print(f"Running {args.iterations} iters (warmup={args.warmup}) | backend={backend} | size={args.size} | mode={nvp}")

    for _ in range(args.warmup):
        run_workload_iteration(args.size)

    temp_start = read_max_temp_c()
    latencies_ms = []

    for i in range(1, args.iterations + 1):
        t0 = time.perf_counter()
        run_workload_iteration(args.size)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(dt_ms)

    temp_end = read_max_temp_c()
    mem_used = read_mem_used_mb()

    sorted_lat = sorted(latencies_ms)
    avg_ms = round(sum(latencies_ms) / len(latencies_ms), 2)
    p95_idx = min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat)))
    p95_ms = round(sorted_lat[p95_idx], 2)
    fps = round(1000.0 / avg_ms, 2) if avg_ms > 0 else 0.0
    ts_iso = datetime.now(timezone.utc).isoformat()

    row = (
        ts_iso, args.label, nvp, int(args.clocks_locked), backend,
        args.size, args.iterations, avg_ms, p95_ms, fps,
        temp_start, temp_end, mem_used
    )

    conn = init_storage(csv_path, db_path)
    try:
        with csv_path.open("a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(row)
        with conn:
            conn.execute("""
                INSERT INTO benchmarks (
                    ts_iso, label, nvpmodel, clocks_locked, backend,
                    size, iterations, avg_ms, p95_ms, fps,
                    temp_start_c, temp_end_c, mem_used_mb
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, row)
    finally:
        conn.close()

    print(
        f"[DONE] label={args.label} mode={nvp} avg={avg_ms}ms p95={p95_ms}ms "
        f"fps={fps} temp={temp_start}->{temp_end}C ram={mem_used}MB"
    )


if __name__ == "__main__":
    main()
