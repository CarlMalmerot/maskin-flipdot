"""
Runs on the Pi: passes every byte that arrives from the PC over the USB
serial link (/dev/ttyGS0) on to the sign's UART (/dev/ttyS0, 4800 baud).

    python3 src/serial_relay.py                         # defaults below
    python3 src/serial_relay.py /dev/ttyGS0 /dev/serial0
    python3 src/serial_relay.py --quiet                 # no hex log

On the PC, pick the Pi's COM port in the editor as if it were the sign.
"""

import argparse

import serial

SIGN_BAUDRATE = 4800  # same as MobitecDisplay.py


def main() -> None:
    parser = argparse.ArgumentParser(description="Relay PC serial data to the sign.")
    parser.add_argument("source", nargs="?", default="/dev/ttyGS0",
                        help="port the PC sends to (default: /dev/ttyGS0)")
    parser.add_argument("target", nargs="?", default="/dev/ttyS0",
                        help="port the sign is wired to (default: /dev/ttyS0)")
    parser.add_argument("--quiet", action="store_true", help="don't print the bytes")
    args = parser.parse_args()

    with serial.Serial(args.source, timeout=0.05) as source, \
         serial.Serial(args.target, SIGN_BAUDRATE) as target:
        print(f"Relaying {args.source} -> {args.target} at {SIGN_BAUDRATE} baud. Ctrl+C to stop.")
        try:
            while True:
                data = source.read(source.in_waiting or 1)
                if data:
                    target.write(data)
                    if not args.quiet:
                        print(data.hex(" "))
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
