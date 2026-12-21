# Low-Power Edge Inference & Power Profiler

Profiler latensi, throughput (`FPS`), suhu thermal zone, dan penggunaan RAM untuk benchmark komputasi *edge* di **Jetson Nano** (`numpy-fp32-matmul` 512x512 dengan *fallback* Python murni), mencatat hasil ke CSV (`data/benchmarks.csv`) dan SQLite (`data/benchmarks.sqlite3`).

## Struktur Folder

```text
inference-power-profiler/
├── profiler.py   # Benchmark matmul FP32, deteksi nvpmodel non-interaktif, logger CSV & SQLite
├── summarize.py  # Ringkasan tabel 20 hasil benchmark terbaru dari SQLite
└── README.md
```

## Pembacaan `nvpmodel`

`profiler.py` membaca mode daya aktif secara non-interaktif dengan urutan:
1. `nvpmodel -q` langsung (tanpa `sudo`).
2. `sudo -n nvpmodel -q` (non-interaktif, tidak meminta password).
3. Fallback pembacaan `/var/lib/nvpmodel/status` dan pemetaan ID di `/etc/nvpmodel.conf` (`ID=0 -> MAXN`, `ID=1 -> 5W`).

## Cara Menjalankan

```bash
cd ~/Documents/jetson-pico-suite/inference-power-profiler

# Cek sintaks
python3 -m py_compile profiler.py summarize.py

# Jalankan benchmark standar (default: size=512, iterations=20, warmup=3)
python3 profiler.py --label maxn_default --size 512 --iterations 20

# Tampilkan ringkasan dari SQLite
python3 summarize.py
```

Opsi CLI `profiler.py`:
- `--label` — label skenario benchmark (mis. `maxn_default`, `maxn_clocks`, `5w_default`).
- `--size` — dimensi matriks persegi FP32 (default `512`).
- `--iterations` — jumlah iterasi terukur (default `20`).
- `--warmup` — jumlah iterasi pemanasan sebelum pencatatan (default `3`).
- `--clocks-locked` — tandai `CLK=1` bila `sudo jetson_clocks` sedang aktif.
- `--csv` / `--db` — path output CSV dan SQLite (default `data/benchmarks.csv` & `data/benchmarks.sqlite3`).

## Perbandingan Mode `nvpmodel` & `jetson_clocks`

Untuk membandingkan performa dan profil suhu antar mode daya Jetson Nano:

```bash
# Cek mode daya aktif saat ini
nvpmodel -q

# 1. Mode 5W (hemat daya, ID=1)
sudo nvpmodel -m 1
python3 profiler.py --label mode_5w --size 512 --iterations 20

# 2. Mode MAXN standar (performa maksimum dinamis, ID=0)
sudo nvpmodel -m 0
python3 profiler.py --label maxn_default --size 512 --iterations 20

# 3. Mode MAXN + jetson_clocks (frekuensi CPU/GPU/EMC dikunci maksimum)
sudo jetson_clocks --store /tmp/jetson_clocks_backup.conf
sudo jetson_clocks
python3 profiler.py --label maxn_clocks --size 512 --iterations 20 --clocks-locked

# Opsional: kembalikan clock dinamis setelah selesai
sudo jetson_clocks --restore /tmp/jetson_clocks_backup.conf

# Bandingkan seluruh hasil benchmark
python3 summarize.py
```

| Mode | Karakteristik Utama | Kapan Dipakai |
| --- | --- | --- |
| `5W` (`nvpmodel -m 1`) | Konsumsi daya dibatasi ~5W (2 core CPU aktif, frekuensi lebih rendah) | Operasi baterai / *always-on* hemat daya |
| `MAXN` (`nvpmodel -m 0`) | 4 core CPU aktif dengan DVFS dinamis hingga ~10W | Beban inferensi umum dengan efisiensi termal seimbang |
| `MAXN + jetson_clocks` | Frekuensi dikunci ke maksimum (DVFS dimatikan sementara) | Latensi P95 konsisten & throughput puncak (pantau kenaikan suhu) |

> File `data/benchmarks.csv` dan `data/benchmarks.sqlite3` dibuat saat runtime dan diabaikan oleh `.gitignore`.
