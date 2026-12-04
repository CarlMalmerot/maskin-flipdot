"""Emulate the 112x16 Mobitec bitmap display over a serial port."""

import argparse
import queue
import threading
import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk
from typing import List, Optional, Tuple


SCREEN_WIDTH = 112
SCREEN_HEIGHT = 16
PIXEL_SIZE = 10
MAX_PACKET_LENGTH = 65536


@dataclass(frozen=True)
class PacketUpdate:
    """Pixel changes decoded from one valid Mobitec packet."""

    pixels: Tuple[Tuple[int, int], ...]
    clear: bool = False


def _encoded_checksum(packet_without_checksum: bytes) -> bytes:
    checksum = sum(packet_without_checksum[1:]) & 0xFF
    if checksum in (0xFE, 0xFF):
        return bytes((0xFE, checksum - 0xFE))
    return bytes((checksum,))


class MobitecStreamParser:
    """Read Mobitec packets from a byte stream and decode pixel-control data."""

    def __init__(self) -> None:
        self._frame: Optional[bytearray] = None

    def feed(self, data: bytes) -> List[PacketUpdate]:
        updates = []
        for value in data:
            if self._frame is None:
                if value == 0xFF:
                    self._frame = bytearray((value,))
                continue

            if value == 0xFF:
                update = self._parse_frame(bytes(self._frame))
                if update is not None:
                    updates.append(update)
                self._frame = None
                continue

            self._frame.append(value)
            if len(self._frame) > MAX_PACKET_LENGTH:
                self._frame = None

        return updates

    @classmethod
    def _parse_frame(cls, frame: bytes) -> Optional[PacketUpdate]:
        content = cls._validated_content(frame)
        if content is None or len(content) < 6:
            return None

        if content[1] != 0xA2 or content[2] != 0xD0 or content[4] != 0xD1:
            return None

        section_starts = []
        for index in range(6, len(content) - 5):
            if (
                content[index] == 0xD2
                and content[index + 2] == 0xD3
                and content[index + 4] == 0xD4
            ):
                section_starts.append(index)

        if not section_starts:
            if len(content) == 6:
                return PacketUpdate((), clear=True)
            return None

        pixels = []
        for section_index, start in enumerate(section_starts):
            end = (
                section_starts[section_index + 1]
                if section_index + 1 < len(section_starts)
                else len(content)
            )
            horizontal_offset = content[start + 1]
            vertical_offset = content[start + 3]
            font = content[start + 5]
            if font != 0x77:
                continue

            top = vertical_offset - 4
            for column, code in enumerate(content[start + 6 : end]):
                if not 0x20 <= code <= 0x3F:
                    continue
                x = horizontal_offset + column
                for bit in range(5):
                    y = top + bit
                    if (
                        code & (1 << bit)
                        and 0 <= x < SCREEN_WIDTH
                        and 0 <= y < SCREEN_HEIGHT
                    ):
                        pixels.append((x, y))

        return PacketUpdate(tuple(pixels))

    @staticmethod
    def _validated_content(frame: bytes) -> Optional[bytes]:
        if not frame or frame[0] != 0xFF:
            return None
        interior = frame[1:]

        for checksum_length in (2, 1):
            if len(interior) <= checksum_length:
                continue
            encoded = interior[-checksum_length:]
            if checksum_length == 2 and encoded not in (b"\xFE\x00", b"\xFE\x01"):
                continue
            content = interior[:-checksum_length]
            packet_without_checksum = b"\xFF" + content
            if _encoded_checksum(packet_without_checksum) == encoded:
                return content
        return None


class ScreenEmulator:
    def __init__(self, root: tk.Tk, port: str, baudrate: int) -> None:
        self.root = root
        self.root.title("Mobitec Screen Emulator (112x16)")
        self.events = queue.Queue()
        self.stop_event = threading.Event()
        self.reader_thread: Optional[threading.Thread] = None
        self.connected = False
        self.connecting = False
        self.pixels = [
            [False for _ in range(SCREEN_WIDTH)] for _ in range(SCREEN_HEIGHT)
        ]

        controls = ttk.Frame(root, padding=10)
        controls.pack(fill=tk.X)
        ttk.Label(controls, text="Serial port:").pack(side=tk.LEFT)
        self.port_entry = ttk.Entry(controls, width=12)
        self.port_entry.insert(0, port)
        self.port_entry.pack(side=tk.LEFT, padx=(5, 12))
        ttk.Label(controls, text="Baud:").pack(side=tk.LEFT)
        self.baud_entry = ttk.Entry(controls, width=8)
        self.baud_entry.insert(0, str(baudrate))
        self.baud_entry.pack(side=tk.LEFT, padx=(5, 12))
        self.connect_button = ttk.Button(
            controls, text="Connect", command=self._toggle_connection
        )
        self.connect_button.pack(side=tk.LEFT)
        ttk.Button(controls, text="Clear emulator", command=self._clear).pack(
            side=tk.LEFT, padx=(8, 0)
        )

        self.status = tk.StringVar(value="Disconnected")
        ttk.Label(root, textvariable=self.status, padding=(10, 0, 10, 8)).pack(
            anchor=tk.W
        )

        self.canvas = tk.Canvas(
            root,
            width=SCREEN_WIDTH * PIXEL_SIZE,
            height=SCREEN_HEIGHT * PIXEL_SIZE,
            background="#142019",
            highlightthickness=0,
        )
        self.canvas.pack(padx=10, pady=(0, 10))
        self.pixel_items = []
        for y in range(SCREEN_HEIGHT):
            row = []
            for x in range(SCREEN_WIDTH):
                row.append(
                    self.canvas.create_rectangle(
                        x * PIXEL_SIZE,
                        y * PIXEL_SIZE,
                        (x + 1) * PIXEL_SIZE,
                        (y + 1) * PIXEL_SIZE,
                        fill="#142019",
                        outline="#26382c",
                    )
                )
            self.pixel_items.append(row)

        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.root.after(30, self._process_events)

    def _toggle_connection(self) -> None:
        if self.connected:
            self.stop_event.set()
            self.connect_button.configure(text="Disconnecting...", state=tk.DISABLED)
            return
        if self.connecting:
            return

        port = self.port_entry.get().strip()
        if not port:
            self.status.set("Enter a serial port, for example COM4.")
            return
        try:
            baudrate = int(self.baud_entry.get())
            if baudrate <= 0:
                raise ValueError
        except ValueError:
            self.status.set("Baud rate must be a positive integer.")
            return

        self.stop_event.clear()
        self.connecting = True
        self.connect_button.configure(text="Connecting...", state=tk.DISABLED)
        self.status.set("Opening " + port + "...")
        self.reader_thread = threading.Thread(
            target=self._read_serial, args=(port, baudrate), daemon=True
        )
        self.reader_thread.start()

    def _read_serial(self, port: str, baudrate: int) -> None:
        try:
            from serial import Serial, SerialException
        except ImportError as error:
            self.events.put(
                (
                    "error",
                    "Could not load pySerial. Install it with "
                    "`python -m pip install pyserial` using the same Python "
                    "interpreter that starts this emulator. If pySerial is "
                    "already installed, an unrelated package named `serial` "
                    "may be shadowing it; remove that package with "
                    "`python -m pip uninstall serial`. Details: " + str(error),
                )
            )
            self.events.put(("disconnected", None))
            return

        parser = MobitecStreamParser()
        try:
            with Serial(port, baudrate=baudrate, timeout=0.1) as connection:
                self.events.put(("connected", port))
                while not self.stop_event.is_set():
                    data = connection.read(256)
                    for update in parser.feed(data):
                        self.events.put(("packet", update))
        except (SerialException, ValueError) as error:
            self.events.put(("error", str(error)))
        finally:
            self.events.put(("disconnected", None))

    def _process_events(self) -> None:
        while True:
            try:
                event, value = self.events.get_nowait()
            except queue.Empty:
                break

            if event == "connected":
                self.connecting = False
                self.connected = True
                self.connect_button.configure(text="Disconnect", state=tk.NORMAL)
                self.status.set("Listening on " + value)
            elif event == "disconnected":
                self.connecting = False
                self.connected = False
                self.connect_button.configure(text="Connect", state=tk.NORMAL)
                if self.status.get() != "Connection error":
                    self.status.set("Disconnected")
            elif event == "error":
                self.status.set("Connection error")
                self.root.after(0, lambda message=value: self._show_error(message))
            elif event == "packet":
                self._apply_update(value)

        self.root.after(30, self._process_events)

    def _apply_update(self, update: PacketUpdate) -> None:
        if update.clear:
            for row in self.pixels:
                row[:] = [False] * SCREEN_WIDTH
        else:
            for x, y in update.pixels:
                self.pixels[y][x] = True
        self._draw()

    def _clear(self) -> None:
        for row in self.pixels:
            row[:] = [False] * SCREEN_WIDTH
        self._draw()

    def _draw(self) -> None:
        for y, row in enumerate(self.pixels):
            for x, is_lit in enumerate(row):
                self.canvas.itemconfigure(
                    self.pixel_items[y][x],
                    fill="#f2c84b" if is_lit else "#142019",
                )

    def _show_error(self, message: str) -> None:
        from tkinter import messagebox

        messagebox.showerror("Serial connection failed", message, parent=self.root)

    def _close(self) -> None:
        self.stop_event.set()
        self.root.destroy()


def main() -> None:
    argument_parser = argparse.ArgumentParser(
        description="Display Mobitec bitmap packets received over a serial port."
    )
    argument_parser.add_argument(
        "--port", default="COM4", help="serial port to listen on (default: COM4)"
    )
    argument_parser.add_argument(
        "--baudrate",
        type=int,
        default=9600,
        help="serial baud rate (default matches mobitec.py)",
    )
    arguments = argument_parser.parse_args()

    root = tk.Tk()
    ScreenEmulator(root, arguments.port, arguments.baudrate)
    root.mainloop()


if __name__ == "__main__":
    main()
