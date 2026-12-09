"""Live tube departures from Tekniska högskolan, drawn for the sign.

Data comes from SL's departures API on Trafiklab, which needs no API key:
https://www.trafiklab.se/api/our-apis/sl/transport/

Two parts, so the network never holds up drawing:

- DepartureFeed asks the API about once a minute on a background thread and
  keeps the departure times it gets back.
- DeparturesScreen draws a frame from those saved times. It works out the
  minutes left at the moment it draws, so the board counts down between
  fetches and keeps going through a short network outage.

Run this file on its own to try it:
    python src/departures.py              # prints the board in the terminal
    python src/departures.py COM9         # also sends it to the sign, every 30 s
    python src/departures.py COM9 7       # ...at address 7 instead of 6
"""

import json
import threading
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime

from Bitmap import Bitmap
from fonts import render_text

# --- Settings ----------------------------------------------------------------

SITE_ID = 9204            # Tekniska högskolan. Other IDs: GET https://transport.integration.sl.se/v1/sites
TRANSPORT_MODE = "METRO"  # Only the tube, not buses or Roslagsbanan
API_URL = f"https://transport.integration.sl.se/v1/sites/{SITE_ID}/departures?transport={TRANSPORT_MODE}&forecast=60"

# One sign row per direction, top to bottom. direction_code 1 is northbound
# (towards Mörby centrum), 2 is southbound (towards Fruängen).
DIRECTIONS = [1, 2]

# Destinations shortened to fit the sign. Others are shown as the API gives them.
SHORT_NAMES = {
    "Mörby centrum": "Mörby C",
}

FETCH_SECONDS = 90     # How often to ask the API
STALE_SECONDS = 5 * 60  # Older data than this isn't shown
MIN_MINUTES = 4        # Trains leaving sooner are left out: nobody in the bar will make them
TIMES_PER_ROW = 3      # How many departures to show per direction

FONT = "5x7"
ROW_Y = [1, 8]         # Top of each text row on the 16-pixel sign
MARGIN = 2             # Empty pixels at the left and right edges
MIN_GAP = 2            # Least space between destination and times

# --- Data --------------------------------------------------------------------


@dataclass(frozen=True)
class Departure:
    direction: int
    destination: str
    expected: datetime  # Local time, as the API gives it

    def minutes_left(self, now: datetime) -> int:
        return int((self.expected - now).total_seconds() // 60)


def parse_departures(data: dict) -> list[Departure]:
    """Turn the API's JSON into Departures, leaving out cancelled trains."""
    departures = []
    for item in data.get("departures", []):
        if item.get("state") == "CANCELLED":
            continue
        when = item.get("expected") or item.get("scheduled")
        try:
            departures.append(Departure(
                direction=int(item["direction_code"]),
                destination=item.get("destination", ""),
                expected=datetime.fromisoformat(when),
            ))
        except (KeyError, TypeError, ValueError):
            continue  # Skip anything malformed rather than lose the whole list
    return sorted(departures, key=lambda departure: departure.expected)


def fetch_departures(url=API_URL, timeout=10) -> list[Departure]:
    request = urllib.request.Request(url, headers={"User-Agent": "flipdot-departures"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return parse_departures(json.loads(response.read().decode("utf-8")))


class DepartureFeed:
    """Fetches departures in the background and keeps the latest list.

    The thread catches every error and tries again next time, so one bad
    response or a dropped connection doesn't stop updates for the night.
    """

    def __init__(self, url=API_URL, every=FETCH_SECONDS):
        self.url = url
        self.every = every
        self.last_error = None
        self._departures: list[Departure] = []
        self._fetched_at = None  # time.monotonic() of the last good fetch
        self._lock = threading.Lock()
        self._started = False
        self.first_try_done = threading.Event()  # Set once the first fetch has succeeded or failed

    def start(self):
        """Start fetching. Safe to call more than once."""
        if not self._started:
            self._started = True
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                departures = fetch_departures(self.url)
            except Exception as error:  # Network and JSON errors vary; keep the thread alive
                self.last_error = error
            else:
                with self._lock:
                    self._departures = departures
                    self._fetched_at = time.monotonic()
                self.last_error = None
            self.first_try_done.set()
            time.sleep(self.every)

    def departures(self) -> list[Departure]:
        """The latest departures, or an empty list if the data is too old."""
        with self._lock:
            if self._fetched_at is None or time.monotonic() - self._fetched_at > STALE_SECONDS:
                return []
            return list(self._departures)


# --- Drawing -----------------------------------------------------------------


def format_times(minutes: list[int]) -> str:
    """[3, 11] -> "3, 11 min". A 0 is shown as "Nu"."""
    if minutes == [0]:
        return "Nu"
    return ", ".join("Nu" if m == 0 else str(m) for m in minutes) + " min"


def rows_for(departures: list[Departure], now: datetime) -> list[tuple[str, str]]:
    """(destination, times) for each direction that has a train coming."""
    rows = []
    for direction in DIRECTIONS:
        upcoming = [
            departure for departure in departures
            if departure.direction == direction and departure.minutes_left(now) >= MIN_MINUTES
        ][:TIMES_PER_ROW]
        if upcoming:
            # Name the row after the next train, so a short-running last train shows where it really goes
            name = SHORT_NAMES.get(upcoming[0].destination, upcoming[0].destination)
            rows.append((name, format_times([departure.minutes_left(now) for departure in upcoming])))
    return rows


def draw_board(rows: list[tuple[str, str]], width=112, height=16) -> Bitmap:
    """Destination on the left and times on the right, one row per direction."""
    frame = Bitmap(width, height)
    for (name, times), y in zip(rows, ROW_Y):
        times_bitmap = render_text(times, FONT)
        times_x = width - MARGIN - text_width(times_bitmap)
        # Shorten the destination if it would run into the times
        room = times_x - MIN_GAP - MARGIN
        name_bitmap = render_text(name, FONT)
        while name and text_width(name_bitmap) > room:
            name = name[:-1].rstrip()
            name_bitmap = render_text(name, FONT)
        frame.blit(name_bitmap, MARGIN, y)
        frame.blit(times_bitmap, times_x, y)
    return frame


def text_width(bitmap: Bitmap) -> int:
    """Width up to the last lit pixel, so the letter spacing after it doesn't count."""
    bounds = bitmap.ink_bounds()
    return bounds[0] + bounds[2] if bounds else 0


class DeparturesScreen:
    """The departures board as a special screen: drawn by code, not edited in the editor."""

    name = "Avgångar: Tekniska högskolan"
    refresh_seconds = 30  # How often to redraw while shown. Only changed frames go to the sign.

    def __init__(self, feed: DepartureFeed | None = None):
        self.feed = feed or DepartureFeed()
        self.feed.start()

    def has_content(self, now: datetime | None = None) -> bool:
        """False when there's nothing worth showing: no data, or no trains (at night)."""
        return bool(rows_for(self.feed.departures(), now or datetime.now()))

    def render(self, now: datetime | None = None, width=112, height=16) -> Bitmap:
        return draw_board(rows_for(self.feed.departures(), now or datetime.now()), width, height)


# --- Trying it out -----------------------------------------------------------


def print_bitmap(bitmap: Bitmap):
    print("+" + "-" * bitmap.width + "+")
    for row in bitmap.to_strings(on="#", off=" "):
        print("|" + row + "|")
    print("+" + "-" * bitmap.width + "+")


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")  # For å/ä/ö in the Windows terminal

    port = sys.argv[1] if len(sys.argv) > 1 else None
    address = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x06

    feed = DepartureFeed()
    screen = DeparturesScreen(feed)
    print("Fetching...")
    feed.first_try_done.wait()

    last_frame = None
    while True:
        if feed.last_error is not None:
            print(f"Could not fetch departures: {feed.last_error}")
        rows = rows_for(feed.departures(), datetime.now())
        print(datetime.now().strftime("%H:%M:%S"), rows or "(nothing to show)")
        frame = screen.render()
        print_bitmap(frame)
        if port and frame != last_frame:
            from MobitecDisplay import MobitecDisplay

            sign = MobitecDisplay(port, address, frame.width, frame.height)
            sign.print_image(frame)
            sign.display()
            print(f"Sent to {port}")
        last_frame = frame
        if not port:
            break
        time.sleep(screen.refresh_seconds)
