Edge compute latency, throughput (FPS), thermal, and memory profiler for **Jetson Nano**, logging results to CSV and SQLite (`data/benchmarks.sqlite3`).

## Usage
```bash
python3 -m py_compile profiler.py summarize.py
python3 profiler.py --label maxn_default --size 512 --iterations 20
sudo jetson_clocks
python3 profiler.py --label maxn_clocks --size 512 --iterations 20 --clocks-locked
python3 summarize.py
