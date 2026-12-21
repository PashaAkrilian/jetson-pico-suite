# jetson-pico-suite

Monorepo proyek eksperimen *edge hardware* berbasis **Jetson Nano** (host) dan **Raspberry Pi Pico / RP2040** (klien) yang berkomunikasi lewat USB Serial (`/dev/ttyACM0`, 115200 baud).

## Struktur Repositori

- `thermal-telemetry/` — Telemetri suhu Jetson Nano ke Pico via JSON over serial, kontrol indikator LED (`OK` / `WARN` / `CRIT`), serta pembacaan suhu internal RP2040.
- `vision-hid-controller/` — Kontroler aksi/makro berbasis *event* (`PING`, `NEXT`, `PREV`, `PLAY_PAUSE`, `LED_BLINK`) dari Jetson Nano ke Pico dengan validasi JSON dan *fallback* mode `LOG_ONLY`.

## Prasyarat

- Jetson Nano (`jetson@nano`) dengan user berada di grup `dialout` untuk akses `/dev/ttyACM0`.
- Python 3 + `pyserial`.
- `mpremote` (terpasang di *virtualenv* `~/.venvs/mpremote` dan di-*symlink* ke `~/.local/bin/mpremote`, pastikan `PATH="$HOME/.local/bin:$PATH"`).
- Pico dalam mode USB CDC normal (`2e8a:000a` / `2e8a:0005`, bukan mode `BOOTSEL` `2e8a:0003`).

## Penggunaan Singkat

### 1. `thermal-telemetry`

```bash
cd ~/Documents/jetson-pico-suite
export PATH="$HOME/.local/bin:$PATH"

mpremote connect /dev/ttyACM0 cp thermal-telemetry/pico/main.py :main.py
mpremote connect /dev/ttyACM0 reset
python3 thermal-telemetry/jetson/telemetry_host.py
