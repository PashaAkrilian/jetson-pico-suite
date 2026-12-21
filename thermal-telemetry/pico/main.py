import json
import machine
import sys
import uselect

try:
    led = machine.Pin("LED", machine.Pin.OUT)
except (TypeError, ValueError):
    led = machine.Pin(25, machine.Pin.OUT)

sensor = machine.ADC(4)
poll = uselect.poll()
poll.register(sys.stdin, uselect.POLLIN)

VALID_MODES = ("OK", "WARN", "CRIT")


def read_pico_temp():
    voltage = sensor.read_u16() * (3.3 / 65535.0)
    return round(27.0 - (voltage - 0.706) / 0.001721, 2)


def send_line(obj):
    sys.stdout.write(json.dumps(obj) + "\n")


def apply_mode(mode):
    if mode == "CRIT":
        led.on()
    elif mode == "WARN":
        led.toggle()
    else:
        led.off()


def handle_message(msg):
    if msg == "PING":
        led.toggle()
        send_line({"ok": True, "reply": "PONG", "pico_temp_c": read_pico_temp()})
        return

    if msg == "TEMP?":
        send_line({"ok": True, "pico_temp_c": read_pico_temp()})
        return

    try:
        cmd = json.loads(msg)
    except Exception as exc:
        send_line({"ok": False, "error": "invalid json: " + str(exc)})
        return

    if not isinstance(cmd, dict):
        send_line({"ok": False, "error": "expected JSON object"})
        return

    raw_mode = cmd.get("mode", "OK")
    mode = str(raw_mode).upper() if raw_mode is not None else "OK"
    if mode not in VALID_MODES:
        send_line(
            {
                "ok": False,
                "error": "invalid mode: " + mode,
                "pico_temp_c": read_pico_temp(),
            }
        )
        return

    apply_mode(mode)
    send_line({"ok": True, "mode": mode, "pico_temp_c": read_pico_temp()})


def main():
    led.off()
    while True:
        if not poll.poll(100):
            continue
        try:
            line = sys.stdin.readline()
            if not line:
                continue
            msg = line.strip()
            if not msg:
                continue
            handle_message(msg)
        except Exception as exc:
            send_line({"ok": False, "error": str(exc)})


if __name__ == "__main__":
    main()

