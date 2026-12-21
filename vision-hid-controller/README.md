# Vision-to-HID Macro & Gesture Controller

Kontroler aksi/makro berbasis *event* dari **Jetson Nano** (host) ke **Raspberry Pi Pico / RP2040** (MicroPython) melalui USB Serial (`/dev/ttyACM0`, 115200 baud) dengan pemetaan aksi di `hid_map.py`, validasi JSON, dan mode `LOG_ONLY`.

## Struktur Folder

```text
vision-hid-controller/
├── pico/
│   ├── hid_map.py       # Pemetaan aksi ke pola LED & nama laporan HID
│   └── main.py          # Firmware MicroPython RP2040 (mode LOG_ONLY, JSON ACK/ERR)
├── jetson/
│   └── gesture_host.py  # Pengirim event via CLI (--action), stdin (--stdin), atau --dry-run
└── README.md
```

## Wiring & Koneksi Serial

- Hubungkan **Raspberry Pi Pico** (firmware MicroPython, `lsusb` menampilkan `2e8a:0005`) ke port USB **Jetson Nano** menggunakan kabel micro-USB data.
- Tidak memerlukan kabel jumper tambahan; indikator menggunakan LED bawaan Pico (`Pin("LED")`).
- Port serial default: `/dev/ttyACM0` @ `115200` baud (pastikan user Jetson berada di grup `dialout`).

## Aksi & Protokol Serial (`LOG_ONLY`)

MicroPython standar pada Pico berjalan dalam mode `LOG_ONLY` (mengeksekusi pola LED bawaan dan membalas JSON `ACK`/`ERR`, bukan emulasi USB HID *composite* penuh).

| Aksi | Pola LED | `hid_report` |
| --- | --- | --- |
| `PING` | `toggle` | `PONG` |
| `NEXT` | `pulse` | `MEDIA_NEXT` |
| `PREV` | `pulse` | `MEDIA_PREV` |
| `PLAY_PAUSE` | `toggle` | `MEDIA_PLAY_PAUSE` |
| `LED_BLINK` | `blink` (3x) | `NONE` |

Format payload dari host (line-delimited JSON):
```json
{"type": "gesture_cmd", "action": "NEXT", "source": "cli", "ts": 1734790000.0}
```
Respons sukses dari Pico:
```json
{"ok": true, "status": "ACK", "action": "NEXT", "hid": "MEDIA_NEXT"}
```

## Upload Firmware Pico

```bash
export PATH="$HOME/.local/bin:$PATH"
mpremote connect /dev/ttyACM0 cp vision-hid-controller/pico/hid_map.py :hid_map.py
mpremote connect /dev/ttyACM0 cp vision-hid-controller/pico/main.py :main.py
mpremote connect /dev/ttyACM0 reset
```

## Cara Menjalankan & Uji Cepat

Jika `/dev/video0` tidak tersedia di Jetson, gunakan `--action` atau `--stdin` untuk simulasi *event*:

```bash
# Cek sintaks
python3 -m py_compile vision-hid-controller/jetson/gesture_host.py \
  vision-hid-controller/pico/hid_map.py \
  vision-hid-controller/pico/main.py

# Dry-run tanpa membuka serial
python3 vision-hid-controller/jetson/gesture_host.py --action PING --dry-run

# Kirim aksi ke Pico via /dev/ttyACM0
python3 vision-hid-controller/jetson/gesture_host.py --port /dev/ttyACM0 --action NEXT

# Kirim beberapa aksi lewat stdin
printf "PING\nNEXT\nPLAY_PAUSE\nLED_BLINK\n" | \
  python3 vision-hid-controller/jetson/gesture_host.py --port /dev/ttyACM0 --stdin
```
