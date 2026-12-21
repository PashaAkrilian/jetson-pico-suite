import json
import sys
import time
import machine
import uselect

led = machine.Pin("LED", machine.Pin.OUT)
adc_temp = machine.ADC(4)
poll = uselect.poll()
poll.register(sys.stdin, uselect.POLLIN)

t0 = time.ticks_ms()
seq = 0
mode = "OK"
last_emit = time.ticks_ms()
emit_interval_ms = 2000


def read_temp_c():
    raw = adc_temp.read_u16() * (3.3 / 65535.0)
    return round(27.0 - (raw - 0.706) / 0.001721, 2)


def send_json(obj):
    sys.stdout.write(json.dumps(obj) + "\n")


def apply_mode(new_mode):
    global mode
    mode = new_mode
    if mode == "CRIT":
        led.on()
    elif mode == "WARN":
        led.toggle()
    else:
        led.off()


send_json({"type": "hello", "role": "slave", "status": "READY"})

while True:
    if poll.poll(100):
        line = sys.stdin.readline()
        if line:
            raw = line.strip()
            if raw == "PING":
                send_json({
                    "type": "pong",
                    "seq": seq,
                    "uptime_ms": time.ticks_diff(time.ticks_ms(), t0),
                    "pico_temp_c": read_temp_c(),
                })
            elif raw:
                try:
                    msg = json.loads(raw)
                    if msg.get("cmd") == "MODE":
                        apply_mode(msg.get("mode", "OK"))
                        send_json({"type": "ack", "mode": mode})
                    elif msg.get("cmd") == "INTERVAL":
                        val = int(msg.get("ms", 2000))
                        emit_interval_ms = max(500, min(60000, val))
                        send_json({"type": "ack", "interval_ms": emit_interval_ms})
                except Exception as exc:
                    send_json({"type": "err", "error": str(exc)})

    now = time.ticks_ms()
    if time.ticks_diff(now, last_emit) >= emit_interval_ms:
        last_emit = now
        seq += 1
        send_json({
            "type": "telemetry",
            "seq": seq,
            "uptime_ms": time.ticks_diff(now, t0),
            "pico_temp_c": read_temp_c(),
            "led_mode": mode,
        })
