"""Current weather at the bar, drawn for the sign.

Data comes from MET Norway's nowcast API, which needs no API key:
https://api.met.no/weatherapi/nowcast/2.0/documentation

Only the "right now" values are used: the first entry of the time series,
which is a radar-based observation plus a few minutes of nowcast.

The sign shows two rows:
    Mulet           1° (-3°)    condition, temperature (feels like)
    4 m/s           0,0 mm/h    wind speed, precipitation rate

Same two-part setup as departures.py: WeatherFeed fetches in the background,
WeatherScreen draws from whatever it last got.

Run this file on its own to try it:
    python src/weather.py              # prints the board in the terminal
    python src/weather.py COM9         # also sends it to the sign, every 60 s
    python src/weather.py COM9 7       # ...at address 7 instead of 6
"""

import json
import threading
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime

from Bitmap import Bitmap
from departures import draw_board, print_bitmap

# --- Settings ----------------------------------------------------------------

LAT, LON = 59.35072, 18.0701
API_URL = f"https://api.met.no/weatherapi/nowcast/2.0/complete?lat={LAT}&lon={LON}"

# MET Norway blocks requests without an identifying User-Agent. Their terms ask
# for an app name and ideally a contact (website or email) too:
# https://api.met.no/doc/TermsOfService
USER_AGENT = "maskin-flipdot-weather/1.0"

FETCH_SECONDS = 5 * 60   # The nowcast updates every 5 minutes; asking more often gets the same data
STALE_SECONDS = 20 * 60  # Older data than this isn't shown

# Symbol codes as the API gives them, minus any _day/_night/_polartwilight
# ending, in short Swedish that fits the sign. Codes with "thunder" in them
# are all shown as "Åska". Unknown codes are shown as the API gives them.
CONDITIONS = {
    "clearsky": "Klart",
    "fair": "Lätt molnigt",
    "partlycloudy": "Halvklart",
    "cloudy": "Mulet",
    "fog": "Dimma",
    "lightrain": "Lätt regn",
    "rain": "Regn",
    "heavyrain": "Ösregn",
    "lightrainshowers": "Lätta skurar",
    "rainshowers": "Regnskurar",
    "heavyrainshowers": "Kraftiga skurar",
    "lightsleet": "Lätt snöblandat",
    "sleet": "Snöblandat",
    "heavysleet": "Snöblandat",
    "lightsleetshowers": "Snöbl. skurar",
    "sleetshowers": "Snöbl. skurar",
    "heavysleetshowers": "Snöbl. skurar",
    "lightsnow": "Lätt snöfall",
    "snow": "Snöfall",
    "heavysnow": "Kraftigt snöfall",
    "lightsnowshowers": "Snöbyar",
    "snowshowers": "Snöbyar",
    "heavysnowshowers": "Snöbyar",
}

# --- Data --------------------------------------------------------------------


@dataclass(frozen=True)
class Weather:
    temperature: float           # °C
    feels_like: float | None     # °C, with wind chill. Not always given.
    wind_speed: float | None     # m/s
    precipitation: float | None  # mm/h right now, from radar
    symbol: str | None           # e.g. "cloudy", "lightrain_night". The next hour's summary.


def parse_weather(data: dict) -> Weather:
    """Pick the current values out of the API's JSON. Raises if there's no temperature."""
    now = data["properties"]["timeseries"][0]["data"]
    details = now["instant"]["details"]
    return Weather(
        temperature=float(details["air_temperature"]),
        feels_like=details.get("apparent_air_temperature"),
        wind_speed=details.get("wind_speed"),
        precipitation=details.get("precipitation_rate"),
        symbol=now.get("next_1_hours", {}).get("summary", {}).get("symbol_code"),
    )


def fetch_weather(url=API_URL, timeout=10) -> Weather:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return parse_weather(json.loads(response.read().decode("utf-8")))


class WeatherFeed:
    """Fetches the weather in the background and keeps the latest reading.

    Like DepartureFeed, the thread survives every error and tries again later.
    """

    def __init__(self, url=API_URL, every=FETCH_SECONDS):
        self.url = url
        self.every = every
        self.last_error = None
        self._weather: Weather | None = None
        self._fetched_at = None  # time.monotonic() of the last good fetch
        self._lock = threading.Lock()
        self._started = False
        self.first_try_done = threading.Event()

    def start(self):
        """Start fetching. Safe to call more than once."""
        if not self._started:
            self._started = True
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                weather = fetch_weather(self.url)
            except Exception as error:  # Network, JSON and missing-field errors vary; keep the thread alive
                self.last_error = error
            else:
                with self._lock:
                    self._weather = weather
                    self._fetched_at = time.monotonic()
                self.last_error = None
            self.first_try_done.set()
            time.sleep(self.every)

    def weather(self) -> Weather | None:
        """The latest reading, or None if there is none or it's too old."""
        with self._lock:
            if self._fetched_at is None or time.monotonic() - self._fetched_at > STALE_SECONDS:
                return None
            return self._weather


# --- Drawing -----------------------------------------------------------------


def condition_text(symbol: str | None) -> str:
    """ "lightrain_night" -> "Lätt regn". """
    if not symbol:
        return ""
    base = symbol.split("_")[0]
    if "thunder" in base:
        return "Åska"
    return CONDITIONS.get(base, base)


def format_degrees(celsius: float) -> str:
    """1.4 -> "1°", -0.3 -> "0°" (not "-0°")."""
    return f"{round(celsius) + 0}°"


def format_number(value: float, decimals: int) -> str:
    """Swedish decimal comma: 0.4 -> "0,4"."""
    return f"{value:.{decimals}f}".replace(".", ",")


def rows_for(weather: Weather | None) -> list[tuple[str, str]]:
    """(left, right) text for each sign row, or [] when there's no data."""
    if weather is None:
        return []

    temperature = format_degrees(weather.temperature)
    if weather.feels_like is not None and format_degrees(weather.feels_like) != temperature:
        temperature += f" ({format_degrees(weather.feels_like)})"

    wind = f"{round(weather.wind_speed)} m/s" if weather.wind_speed is not None else ""
    rain = f"{format_number(weather.precipitation, 1)} mm/h" if weather.precipitation is not None else ""

    return [
        (condition_text(weather.symbol), temperature),
        (wind, rain),
    ]


class WeatherScreen:
    """The weather as a special screen: drawn by code, not edited in the editor."""

    name = "Väder: just nu"
    refresh_seconds = 60  # Data only changes every 5 minutes; this just keeps the delay short

    def __init__(self, feed: WeatherFeed | None = None):
        self.feed = feed or WeatherFeed()
        self.feed.start()

    def has_content(self, now: datetime | None = None) -> bool:
        """False when there's no fresh data, so the sequence skips the screen."""
        return self.feed.weather() is not None

    def render(self, now: datetime | None = None, width=112, height=16) -> Bitmap:
        return draw_board(rows_for(self.feed.weather()), width, height)


# --- Trying it out -----------------------------------------------------------


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")  # For å/ä/ö and ° in the Windows terminal

    port = sys.argv[1] if len(sys.argv) > 1 else None
    address = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x06

    feed = WeatherFeed()
    screen = WeatherScreen(feed)
    print("Fetching...")
    feed.first_try_done.wait()

    last_frame = None
    while True:
        if feed.last_error is not None:
            print(f"Could not fetch the weather: {feed.last_error}")
        print(datetime.now().strftime("%H:%M:%S"), feed.weather() or "(nothing to show)")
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
