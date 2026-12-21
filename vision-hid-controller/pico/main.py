import json
import sys
import time
import machine
import uselect

from hid_map import ACTION_MAP

led = machine.Pin("LED", machine.Pin.OUT)
poll = uselect.poll()
poll.register(sys.stdin, uselect.POLLIN)


def send(obj):
    sys.stdout.write(json.dumps(obj) + "\n")


def apply_led(style):
    if style == "on":
        led.on()
    elif style == "toggle":
        led.toggle()
    elif style == "blink":
        for _ in range(3):
            led.on()
            time.sleep(0.08)
            led.off()
            time.sleep(0.08)
    elif style == "pulse":
        led.on()
        time.sleep(0.15)
        led.off()


def handle_action(action):
    spec = ACTION_MAP.get(action)
    if not spec:
        send({"ok": False, "error": "unknown_action", "action": action})
        return
    apply_led(spec["led"])
    send({"ok": True, "status": "ACK", "action": action, "hid": spec["hid_report"]})


send({"ok": True, "status": "READY", "hid_mode": "LOG_ONLY"})

while True:
    if not poll.poll(100):
        continue
    line = sys.stdin.readline()
    if not line:
        continue
    raw = line.strip()
    if not raw:
        continue

    if raw == "PING":
        handle_action("PING")
        continue

    try:
        msg = json.loads(raw)
        action = msg.get("action", "")
        handle_action(action)
    except Exception as e:
        send({"ok": False, "status": "ERR", "error": str(e)})
