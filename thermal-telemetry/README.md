# Thermal Telemetry (Jetson Nano + Raspberry Pi Pico)

Proyek telemetri suhu lokal antara **Jetson Nano (host)** dan **Raspberry Pi Pico / RP2040 (MicroPython)** melalui USB Serial (`/dev/ttyACM0`, 115200 baud), dilengkapi logging CSV/SQLite opsional dan dashboard web ringan di port `8080`.

## Struktur Folder

```text
thermal-telemetry/
├── pico/
│   └── main.py              # Firmware MicroPython RP2040 (LED mode + sensor ADC(4))
├── jetson/
│   └── telemetry_host.py    # Host daemon: baca thermal_zone, kirim JSON, auto-reconnect, log CSV/SQLite
├── web/
│   ├── app.py               # Server HTTP ringan (Python stdlib, default port 8080)
│   └── templates/
│       └── index.html       # UI dashboard suhu & riwayat singkat
└── README.md
```

## 1. Wiring & Koneksi USB

Tidak diperlukan kabel jumper tambahan untuk fitur dasar (LED indikator menggunakan LED bawaan Pico dan sensor suhu Pico menggunakan `ADC(4)` internal RP2040).

1. Hubungkan **Raspberry Pi Pico** (yang sudah terpasang firmware MicroPython) ke port USB **Jetson Nano** menggunakan kabel micro-USB **data** (bukan kabel charger-only).
2. Pastikan user berada di grup `dialout`:
   ```bash
   groups
   # Jika belum ada dialout:
   sudo usermod -aG dialout "$USER"
   # Logout & login kembali
   ```
3. Verifikasi perangkat USB dan port serial:
   ```bash
   lsusb | grep 2e8a
   ls -l /dev/ttyACM0
   ```
   - `2e8a:0005` -> Pico berjalan dalam mode **MicroPython USB Serial** (`MicroPython / Board in FS mode`, siap menerima `mpremote` & `:main.py`).
   - `2e8a:000a` -> Pico berjalan dalam mode **Pico C/C++ SDK USB CDC** (`Raspberry Pi / Pico`), **bukan** MicroPython REPL — perlu flash UF2 MicroPython terlebih dahulu jika ingin menjalankan `pico/main.py`.
   - `2e8a:0003` -> Pico sedang dalam mode **BOOTSEL** (`RP2 Boot`, siap menerima file `.uf2`).

## 2. Protokol Serial (115200 baud, line-delimited)

| Request ke Pico | Respons JSON dari Pico | Aksi LED Bawaan |
| --- | --- | --- |
| `PING` | `{"ok": true, "reply": "PONG", "pico_temp_c": 26.5}` | Toggle LED |
| `TEMP?` | `{"ok": true, "pico_temp_c": 26.5}` | Tidak berubah |
| `{"jetson_temp_c": 45.0, "mode": "OK"}` | `{"ok": true, "mode": "OK", "pico_temp_c": 26.5}` | LED OFF |
| `{"jetson_temp_c": 65.0, "mode": "WARN"}` | `{"ok": true, "mode": "WARN", "pico_temp_c": 26.5}` | LED Toggle (berkedip tiap interval) |
| `{"jetson_temp_c": 78.0, "mode": "CRIT"}` | `{"ok": true, "mode": "CRIT", "pico_temp_c": 26.5}` | LED ON solid |
| JSON rusak / mode tidak valid | `{"ok": false, "error": "..."}` | Loop tetap berjalan aman |

## 3. Upload & Aktifkan Firmware Pico

Pastikan `PATH` mencakup `~/.local/bin` agar `mpremote` ditemukan:

```bash
export PATH="$HOME/.local/bin:$PATH"
mpremote --version
```

### Cara Utama (`mpremote`)

```bash
mpremote connect /dev/ttyACM0 cp thermal-telemetry/pico/main.py :main.py + reset
```

### Fallback (Raw REPL via `pyserial`)

Jika `mpremote` macet saat menghentikan `main.py` lama atau saat `+ reset`, upload langsung via raw REPL `pyserial`:

```bash
python3 - <<'PY'
import base64, time, serial

with open("thermal-telemetry/pico/main.py", "rb") as f:
    b64 = base64.b64encode(f.read()).decode("ascii")

with serial.Serial("/dev/ttyACM0", 115200, timeout=1) as ser:
    ser.write(b"\r\x03\x03\x01")  # Ctrl-C lalu Ctrl-A (raw REPL)
    time.sleep(0.5)
    ser.read(ser.in_waiting or 1)

    def raw_exec(code):
        ser.write(code.encode() + b"\x04")
        time.sleep(0.15)
        return ser.read(ser.in_waiting or 1)

    raw_exec("import ubinascii\nf = open('main.py', 'wb')\n")
    for i in range(0, len(b64), 240):
        raw_exec(f"f.write(ubinascii.a2b_base64('{b64[i:i+240]}'))\n")
    raw_exec("f.close()\n")

    ser.write(b"\x02\x04")  # Ctrl-B (normal REPL) lalu Ctrl-D (soft reboot)
    time.sleep(0.8)
    print("Upload & soft reboot selesai.")
PY
```

## 4. Menjalankan Host Telemetry (Jetson Nano)

Validasi sintaks terlebih dahulu:

```bash
python3 -m py_compile thermal-telemetry/jetson/telemetry_host.py thermal-telemetry/web/app.py
```

Jalankan host telemetry dengan logging SQLite (direkomendasikan agar dibaca dashboard web) dan/atau CSV:

```bash
python3 thermal-telemetry/jetson/telemetry_host.py \
  --port /dev/ttyACM0 \
  --baud 115200 \
  --interval 2 \
  --warn-temp 60 \
  --crit-temp 75 \
  --sqlite thermal-telemetry/telemetry.sqlite3 \
  --csv thermal-telemetry/telemetry.csv
```

Opsi berguna lainnya:
- `--count 5` — kirim 5 sampel lalu keluar otomatis (berguna untuk uji singkat).
- `--reconnect-delay 3` — jeda sebelum reconnect otomatis jika kabel USB tercabut atau Pico reset.
- `--skip-ping` — lewati handshake `PING` awal.
- `--quiet` — kurangi output stdout.

> File `*.sqlite3`, `*.csv`, dan `*.log` sudah diabaikan oleh `.gitignore` monorepo.

## 5. Menjalankan Dashboard Web Lokal (Port `8080`)

Dashboard web memakai Python standard library (tanpa dependensi tambahan) dan berjalan di port `8080` agar tidak bentrok dengan port `80`:

```bash
python3 thermal-telemetry/web/app.py \
  --host 0.0.0.0 \
  --port 8080 \
  --sqlite thermal-telemetry/telemetry.sqlite3
```

Akses dari browser:
- Lokal di Jetson: `http://127.0.0.1:8080`
- Via USB Device Mode: `http://192.168.55.1:8080`
- Via Tailscale: `http://100.114.92.13:8080`

Endpoint API:
- `GET /api/telemetry?limit=60` — data terbaru, statistik min/avg/max, daftar thermal zone Jetson, dan riwayat singkat.
- `GET /api/health` — status kesehatan service web.

## 6. Troubleshooting

### Pico terdeteksi sebagai `2e8a:0003` (Mode BOOTSEL) atau `2e8a:000a` (Pico SDK, bukan MicroPython)
Jika `lsusb` menampilkan `ID 2e8a:0003` (BOOTSEL) atau `ID 2e8a:000a` (firmware C/C++ Pico SDK yang tidak punya MicroPython REPL):
1. Jika sedang di `2e8a:000a`, masuk ke mode BOOTSEL terlebih dahulu (tahan tombol `BOOTSEL` saat mencolokkan kabel USB, atau pakai `picotool reboot -f -u` / 1200-baud touch jika diaktifkan).
2. Jika sudah di `2e8a:0003` (`RPI-RP2` mass storage), flash firmware MicroPython resmi:
   - Unduh file `.uf2` MicroPython resmi untuk Raspberry Pi Pico (`RPI_PICO-*.uf2` dari `https://micropython.org/download/RPI_PICO/`).
   - Mount drive `RPI-RP2` (otomatis di `/media/jetson/RPI-RP2` atau mount manual `/dev/sda1`).
   - Salin file `.uf2` ke drive `RPI-RP2`; Pico akan reboot otomatis dan muncul sebagai `2e8a:0005` (`MicroPython`) + `/dev/ttyACM0`.

### `mpremote: command not found`
Tambahkan `~/.local/bin` ke `PATH`:
```bash
export PATH="$HOME/.local/bin:$PATH"
```

### `/dev/ttyACM0` sibuk atau tidak merespons
- Pastikan tidak ada instance lain `telemetry_host.py`, `mpremote`, `minicom`, atau `screen` yang sedang membuka `/dev/ttyACM0`:
  ```bash
  fuser -v /dev/ttyACM0
  ```
- Jika Pico tidak merespons `PING`, lakukan soft reset (`Ctrl-C` lalu `Ctrl-D` di serial) atau cabut-pasang kabel USB.

### Dashboard menampilkan `live-jetson` dan `Pico: --`
Pastikan `telemetry_host.py` sedang berjalan dengan argumen `--sqlite thermal-telemetry/telemetry.sqlite3` yang sama dengan `--sqlite` pada `web/app.py`.
