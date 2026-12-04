"""Sending frames to the sign without blocking a GUI."""

import queue
import re
import threading

from MobitecDisplay import MobitecDisplay

PORT_LABEL_SEPARATOR = " — "


def list_serial_ports():
    """Find the computer's serial ports. Returns (device, label, is_usb) tuples, e.g.
    ("COM8", "COM8 — USB-SERIAL CH340 (wch.cn)", True).

    USB adapters (the usual way to reach the sign) come first, then the rest,
    each group sorted so COM3 comes before COM10.
    """
    from serial.tools import list_ports

    def order(port):
        number_aware = [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", port.device)]
        return (port.vid is None, number_aware)

    ports = []
    for port in sorted(list_ports.comports(), key=order):
        is_usb = port.vid is not None
        description = (port.description or "").strip()
        # Windows ends the description with "(COM8)", which repeats the port name
        if description.endswith(f"({port.device})"):
            description = description[: -len(f"({port.device})")].strip()
        if description in ("n/a", port.device):
            description = ""
        if description.lower().startswith("com0com"):
            description = "Virtual port pair (com0com), for the emulator"
        # The maker helps tell USB adapters apart; for built-in ports it's just noise
        manufacturer = (port.manufacturer or "").strip()
        if is_usb and manufacturer and manufacturer != "n/a" and manufacturer.lower() not in description.lower():
            description = f"{description} ({manufacturer})" if description else manufacturer
        label = port.device + PORT_LABEL_SEPARATOR + description if description else port.device
        ports.append((port.device, label, is_usb))
    return ports


def port_from_label(text):
    """Get the device name back from a dropdown label (or a port name typed by hand)."""
    return text.split(PORT_LABEL_SEPARATOR, 1)[0].strip()


class SignOutput:
    """
    Sends frames to the sign on a background thread, because opening the
    serial port and sending takes a noticeable moment.

    Only the newest frame is kept: if frames arrive faster than they can be
    sent, the older ones are skipped. Results are put on `messages` as
    (ok, text) for the GUI to read; Tk widgets must not be touched from the
    background thread.
    """

    def __init__(self):
        self.messages = queue.Queue()
        self._lock = threading.Lock()
        self._pending = None
        self._wake = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def send(self, frame, port, address):
        with self._lock:
            self._pending = (frame, port, address)
        self._wake.set()

    def _run(self):
        while True:
            self._wake.wait()
            self._wake.clear()
            with self._lock:
                job, self._pending = self._pending, None
            if job is None:
                continue
            frame, port, address = job
            try:
                display = MobitecDisplay(port, address, frame.width, frame.height)
                display.print_image(frame)
                display.display()
            except Exception as error:  # Serial errors vary by platform; report them all
                self.messages.put((False, f"Could not send to {port}: {error}"))
            else:
                self.messages.put((True, f"Sent to {port}"))
