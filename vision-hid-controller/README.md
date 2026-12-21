# vision-hid-controller

Kontroler aksi/makro berbasis trigger dari Jetson Nano ke Raspberry Pi Pico via USB Serial (`/dev/ttyACM0`, 115200 baud).

## Catatan Firmware
- MicroPython standar pada Pico di proyek ini berjalan dalam mode `LOG_ONLY` (LED + respons JSON `ACK`/`ERR`), bukan emulasi USB HID composite penuh.
- Jika `/dev/video0` tidak ada di Jetson, gunakan `--action` atau `--stdin` untuk simulasi event.

## Uji Cepat
```bash
python3 -m py_compile vision-hid-controller/jetson/gesture_host.py
python3 vision-hid-controller/jetson/gesture_host.py --action PING --dry-run
mpremote connect /dev/ttyACM0 cp vision-hid-controller/pico/hid_map.py :hid_map.py
mpremote connect /dev/ttyACM0 cp vision-hid-controller/pico/main.py :main.py
mpremote connect /dev/ttyACM0 reset 
