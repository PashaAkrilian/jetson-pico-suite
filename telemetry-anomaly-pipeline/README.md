# Master-Slave Edge Telemetry & Anomaly Pipeline

Pipeline telemetri *master-slave* dan deteksi anomali lokal antara **Jetson Nano** (master) dan **Raspberry Pi Pico / RP2040** (slave) melalui USB Serial (`/dev/ttyACM0`, 115200 baud), dengan penyimpanan *append-only* ke CSV dan SQLite.

## Struktur Folder

```text
telemetry-anomaly-pipeline/
├── pico/
│   └── main.py                 # Slave MicroPython: emit JSON periodik + handler PING/MODE/INTERVAL
├── jetson/
│   ├── anomaly_detector.py     # Detektor rolling z-score + threshold suhu (OK/WARN/CRIT)
│   ├── storage.py              # Persistensi CSV (data/telemetry.csv) & SQLite (data/telemetry.sqlite3)
│   └── pipeline_host.py        # Master loop: serial reader, auto-reconnect, feedback MODE, logger
└── README.md
```

## Wiring & Koneksi Serial

- Hubungkan **Raspberry Pi Pico** (firmware MicroPython, `2e8a:0005`) ke port USB **Jetson Nano** dengan kabel micro-USB data.
- Tidak memerlukan wiring eksternal; slave membaca sensor suhu internal RP2040 (`ADC(4)`) dan mengendalikan LED bawaan (`Pin("LED")`).
- Port serial default: `/dev/ttyACM0` @ `115200` baud (user harus berada di grup `dialout`).

## Protokol & Deteksi Anomali

- **Slave -> Master (tiap 2000 ms default):**
  `{"type": "telemetry", "seq": 1, "uptime_ms": 2000, "pico_temp_c": 26.5, "led_mode": "OK"}`
- **Master -> Slave:**
  - `PING` -> respons `{"type": "pong", ...}`
  - `{"cmd": "MODE", "mode": "OK"|"WARN"|"CRIT"}` -> mengatur LED (`OFF` / `toggle` / `ON`)
  - `{"cmd": "INTERVAL", "ms": 2000}` -> mengubah interval kirim (`500`–`60000` ms)
- **Detektor (`RollingAnomalyDetector`):**
  - *Rolling window* `20` sampel (aktif mulai 5 sampel), `z_threshold = 2.5`.
  - Ambang suhu: `WARN >= 60.0°C`, `CRIT >= 75.0°C` pada nilai tertinggi antara suhu Jetson dan Pico.

## Upload Firmware Pico

```bash
export PATH="$HOME/.local/bin:$PATH"
mpremote connect /dev/ttyACM0 cp telemetry-anomaly-pipeline/pico/main.py :main.py
mpremote connect /dev/ttyACM0 reset
```

## Cara Menjalankan & Verifikasi

```bash
cd ~/Documents/jetson-pico-suite/telemetry-anomaly-pipeline

# Cek sintaks
python3 -m py_compile jetson/anomaly_detector.py jetson/storage.py jetson/pipeline_host.py pico/main.py

# Uji terbatas 5 baris (aman, langsung selesai tanpa mengunci serial terus-menerus)
python3 jetson/pipeline_host.py --port /dev/ttyACM0 --max-rows 5

# Lihat hasil tersimpan di SQLite
sqlite3 data/telemetry.sqlite3 \
  "SELECT id, seq, jetson_temp_c, pico_temp_c, mode, is_anomaly, reason FROM telemetry ORDER BY id DESC LIMIT 5;"
```

> File `data/telemetry.csv` dan `data/telemetry.sqlite3` dibuat otomatis saat runtime dan diabaikan oleh `.gitignore`.
