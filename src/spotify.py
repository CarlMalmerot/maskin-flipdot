"""The song playing in Spotify on this PC, drawn for the sign.

No Spotify account or API key is needed: while a song plays, the Spotify
desktop app's window title is "Artist - Song". When it's paused the title is
just "Spotify" (or "Spotify Premium"/"Spotify Free"), so the screen has nothing
to show and a sequence skips it.

This only works on Windows, with the Spotify desktop app (not the web player).
Reading a window title takes almost no time, so unlike departures.py and
weather.py there's no background thread: the screen reads it each time it draws.

The sign shows the song on the top row and the artist on the bottom row,
centred between a music note at each edge. Names too long for the room are cut
short.

Run this file on its own to try it:
    python src/spotify.py              # prints the board in the terminal
    python src/spotify.py COM9         # also sends it to the sign, every 5 s
    python src/spotify.py COM9 7       # ...at address 7 instead of 6
"""

import sys
import time
from dataclasses import dataclass
from datetime import datetime

import designs
from Bitmap import Bitmap
from departures import print_bitmap, text_width
from fonts import render_text

# --- Settings ----------------------------------------------------------------

PROCESS_NAME = "spotify.exe"
NOT_PLAYING_TITLES = {"spotify", "spotify premium", "spotify free"}  # Titles while paused or idle

FONT = "5x7"
ROW_Y = [1, 8]        # Top of the song and artist rows on the 16-pixel sign
NOTE = designs.music  # Drawn at the left edge, and mirrored at the right
NOTE_MARGIN = 1       # Empty pixels between a note and the sign's edge
TEXT_GAP = 3          # Least space between a note and the text

# --- Reading Spotify's window ------------------------------------------------


@dataclass(frozen=True)
class Song:
    title: str
    artist: str


def parse_window_title(window_title: str) -> Song | None:
    """ "Daft Punk - One More Time" -> Song("One More Time", "Daft Punk").

    Splits at the first " - ", since artist names rarely have one. Anything
    after a further " - " is version info like "Remastered 2011" or "Radio
    Edit", which is left out to save room on the sign.
    """
    if window_title.strip().lower() in NOT_PLAYING_TITLES or " - " not in window_title:
        return None
    artist, title = window_title.split(" - ", 1)
    return Song(title=title.split(" - ", 1)[0].strip(), artist=artist.strip())


def spotify_window_titles() -> list[str]:
    """Titles of the visible windows that belong to Spotify. Empty when it isn't running, or not on Windows."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

    def process_name(window) -> str:
        process_id = wintypes.DWORD()
        user32.GetWindowThreadProcessId(window, ctypes.byref(process_id))
        process = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, process_id.value)
        if not process:
            return ""
        try:
            buffer = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buffer))
            if not kernel32.QueryFullProcessImageNameW(process, 0, buffer, ctypes.byref(size)):
                return ""
            return buffer.value.rsplit("\\", 1)[-1].lower()
        finally:
            kernel32.CloseHandle(process)

    titles = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(window, _):
        length = user32.GetWindowTextLengthW(window)
        if length and user32.IsWindowVisible(window):
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(window, buffer, length + 1)
            if process_name(window) == PROCESS_NAME:
                titles.append(buffer.value)
        return True  # Keep going through the other windows

    user32.EnumWindows(visit, 0)
    return titles


def current_song() -> Song | None:
    """The song playing right now, or None if Spotify is paused or not running."""
    for window_title in spotify_window_titles():
        song = parse_window_title(window_title)
        if song is not None:
            return song
    return None


# --- Drawing -----------------------------------------------------------------


def fit_text(text: str, room: int) -> Bitmap:
    """The text rendered, with letters cut off the end until it fits in room pixels."""
    bitmap = render_text(text, FONT)
    while text and text_width(bitmap) > room:
        text = text[:-1].rstrip()
        bitmap = render_text(text, FONT)
    return bitmap


def draw_song(song: Song | None, width=112, height=16) -> Bitmap:
    frame = Bitmap(width, height)
    if song is None:
        return frame

    note = Bitmap.from_rows(NOTE)
    note_y = (height - note.height) // 2
    frame.blit(note, NOTE_MARGIN, note_y)
    frame.blit(Bitmap.from_rows(designs._mirror(NOTE)), width - NOTE_MARGIN - note.width, note_y)

    # Centre each row between the notes
    left = NOTE_MARGIN + note.width + TEXT_GAP
    right = width - NOTE_MARGIN - note.width - TEXT_GAP
    for text, y in zip([song.title, song.artist], ROW_Y):
        bitmap = fit_text(text, right - left)
        frame.blit(bitmap, left + (right - left - text_width(bitmap)) // 2, y)
    return frame


class SpotifyScreen:
    """Now playing in Spotify, as a special screen: drawn by code, not edited in the editor."""

    name = "Spotify: spelas nu"
    refresh_seconds = 5  # How soon a new song shows up. Only changed frames go to the sign.

    def has_content(self, now: datetime | None = None) -> bool:
        """False when nothing is playing, so the sequence skips the screen."""
        return current_song() is not None

    def render(self, now: datetime | None = None, width=112, height=16) -> Bitmap:
        return draw_song(current_song(), width, height)


# --- Trying it out -----------------------------------------------------------


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # For å/ä/ö in the Windows terminal

    port = sys.argv[1] if len(sys.argv) > 1 else None
    address = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x06

    screen = SpotifyScreen()
    last_frame = None
    while True:
        print(datetime.now().strftime("%H:%M:%S"), current_song() or "(nothing playing)", spotify_window_titles())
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
