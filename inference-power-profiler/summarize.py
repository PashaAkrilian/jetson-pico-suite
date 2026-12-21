from pathlib import Path
import sqlite3

db_path = Path(__file__).resolve().parent / "data" / "benchmarks.sqlite3"
if not db_path.exists():
    print("Belum ada data benchmark. Jalankan profiler.py terlebih dahulu.")
    raise SystemExit(1)

conn = sqlite3.connect(db_path)
rows = conn.execute("""
    SELECT id, label, nvpmodel, clocks_locked, avg_ms, p95_ms, fps, temp_start_c, temp_end_c, mem_used_mb
    FROM benchmarks
    ORDER BY id DESC
    LIMIT 20
""").fetchall()
conn.close()

print(f"{'ID':<3} {'LABEL':<14} {'MODE':<10} {'CLK':<4} {'AVG(ms)':<8} {'P95(ms)':<8} {'FPS':<7} {'TEMP(C)':<13} {'RAM(MB)':<7}")
print("-" * 86)
for r in rows:
    rid, label, mode, clk, avg_ms, p95_ms, fps, t0, t1, ram = r
    temp_str = f"{t0}->{t1}"
    print(f"{rid:<3} {label:<14} {mode:<10} {clk:<4} {avg_ms:<8} {p95_ms:<8} {fps:<7} {temp_str:<13} {ram:<7}")
