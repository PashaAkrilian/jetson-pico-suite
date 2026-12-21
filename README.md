# jetson-pico-suite

Monorepo 4 proyek *edge hardware* dan *edge compute* berbasis **Jetson Nano** (`jetson@nano`, host/master) dan **Raspberry Pi Pico / RP2040** (MicroPython client/slave) melalui USB Serial (`/dev/ttyACM0`, 115200 baud).

## Daftar Proyek & Status Uji

| # | Proyek | Ringkasan | Status Uji Singkat |
| --- | --- | --- | --- |
| 1 | [`thermal-telemetry/`](thermal-telemetry/README.md) | Telemetri suhu Jetson Nano ↔ Pico (`/dev/ttyACM0`), LED indikator `OK`/`WARN`/`CRIT`, pembacaan suhu internal RP2040 `ADC(4)`, logger CSV/SQLite, dan dashboard web port `8080`. | Sintaks lolos (`py_compile`); komunikasi serial & pencatatan SQLite teruji (5 baris tercatat). |
| 2 | [`vision-hid-controller/`](vision-hid-controller/README.md) | Kontroler makro & *gesture* berbasis *event* (`hid_map.py`, `gesture_host.py`, `main.py`) dengan aksi `PING`, `NEXT`, `PREV`, `PLAY_PAUSE`, `LED_BLINK` dan *fallback* mode `LOG_ONLY`. | Sintaks lolos (`py_compile`); CLI `--action PING --dry-run` terverifikasi, firmware Pico siap mode `LOG_ONLY`. |
| 3 | [`telemetry-anomaly-pipeline/`](telemetry-anomaly-pipeline/README.md) | Pipeline telemetri *master-slave* (JSON/CSV, SQLite) dengan detektor *rolling z-score* + *threshold* suhu (`OK`/`WARN`/`CRIT`) serta umpan balik `MODE`/`INTERVAL` ke Pico. | Sintaks lolos (`py_compile`); teruji *end-to-end* 5 baris pada `data/telemetry.sqlite3` (`OK`, normal). |
| 4 | [`inference-power-profiler/`](inference-power-profiler/README.md) | Profiler latensi, FPS, suhu, dan RAM (`profiler.py`, `summarize.py`) untuk benchmark `numpy-fp32-matmul` 512x512 dengan deteksi `nvpmodel` non-interaktif & perbandingan `jetson_clocks`. | Sintaks lolos (`py_compile`); teruji di mode `MAXN` (512x512, tercatat di SQLite & diverifikasi lewat `summarize.py`). |

## Prasyarat Lingkungan

- **Jetson Nano (`jetson@nano`)** dengan user berada di grup `dialout` untuk akses `/dev/ttyACM0`.
- Python 3 + `pyserial` (proyek 1–3) dan `numpy` (opsional/direkomendasikan untuk proyek 4).
- `mpremote` terpasang di `~/.local/bin/mpremote` — aktifkan `PATH` sebelum mengunggah firmware ke Pico:
  ```bash
  export PATH="$HOME/.local/bin:$PATH"
  ```
- **Raspberry Pi Pico** berjalan dalam mode MicroPython USB Serial (`lsusb` menampilkan `2e8a:0005`, bukan mode `BOOTSEL` `2e8a:0003` atau Pico SDK `2e8a:000a`).

## Penggunaan Singkat

### 1. `thermal-telemetry`
```bash
export PATH="$HOME/.local/bin:$PATH"
mpremote connect /dev/ttyACM0 cp thermal-telemetry/pico/main.py :main.py + reset
python3 thermal-telemetry/jetson/telemetry_host.py --port /dev/ttyACM0 --sqlite thermal-telemetry/telemetry.sqlite3
python3 thermal-telemetry/web/app.py --host 0.0.0.0 --port 8080 --sqlite thermal-telemetry/telemetry.sqlite3
```

### 2. `vision-hid-controller`
```bash
export PATH="$HOME/.local/bin:$PATH"
mpremote connect /dev/ttyACM0 cp vision-hid-controller/pico/hid_map.py :hid_map.py
mpremote connect /dev/ttyACM0 cp vision-hid-controller/pico/main.py :main.py
mpremote connect /dev/ttyACM0 reset
python3 vision-hid-controller/jetson/gesture_host.py --action PING --dry-run
```

### 3. `telemetry-anomaly-pipeline`
```bash
export PATH="$HOME/.local/bin:$PATH"
mpremote connect /dev/ttyACM0 cp telemetry-anomaly-pipeline/pico/main.py :main.py + reset
python3 telemetry-anomaly-pipeline/jetson/pipeline_host.py --port /dev/ttyACM0 --max-rows 5
```

### 4. `inference-power-profiler`
```bash
python3 inference-power-profiler/profiler.py --label maxn_default --size 512 --iterations 20
python3 inference-power-profiler/summarize.py
```

## Kebersihan Repositori (`.gitignore`)

Artifak runtime dan cache diabaikan secara otomatis oleh `.gitignore`: `__pycache__/`, `*.pyc`, `*.log`, `*.csv`, `*.sqlite3`, dan `.venv/`. File hasil pencatatan lokal seperti `data/*.csv` dan `data/*.sqlite3` tidak di-track di Git.
