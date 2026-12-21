import argparse
import json
import sys
import time
import serial

DEFAULT_PORT = "/dev/ttyACM0"
DEFAULT_BAUD = 115200


def send_action(port, baud, action, source, dry_run=False, retries=3):
    payload = {
        "type": "gesture_cmd",
        "action": action,
        "source": source,
        "ts": time.time(),
    }
    encoded = (json.dumps(payload) + "\n").encode("utf-8")

    if dry_run:
        print("DRY-RUN:", payload)
        return

    for attempt in range(1, retries + 1):
        try:
            with serial.Serial(port, baud, timeout=2) as ser:
                ser.reset_input_buffer()
                ser.write(encoded)
                reply = ser.readline().decode(errors="ignore").strip()
                print("SENT:", payload, "| REPLY:", reply)
                return
        except Exception as e:
            print(f"ERR attempt {attempt}/{retries}: {e}")
            time.sleep(0.5)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default=DEFAULT_PORT)
    parser.add_argument("--baud", type=int, default=DEFAULT_BAUD)
    parser.add_argument("--action", help="Mis. NEXT, PREV, PLAY_PAUSE, LED_BLINK, PING")
    parser.add_argument("--stdin", action="store_true", help="Baca aksi per baris dari stdin")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.action:
        send_action(args.port, args.baud, args.action.strip().upper(), "cli", args.dry_run)
        return

    if args.stdin:
        for line in sys.stdin:
            action = line.strip().upper()
            if action:
                send_action(args.port, args.baud, action, "stdin", args.dry_run)
        return

    parser.print_help()


if __name__ == "__main__":
    main()
