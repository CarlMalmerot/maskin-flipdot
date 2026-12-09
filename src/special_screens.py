"""Special screens: screens drawn by code from live data, such as departures.

Unlike scenes, they aren't saved as files and can't be changed in the editor.
A sequence refers to one by its key, e.g. {"special": "departures-kth", "seconds": 30}.

Each special screen class has:
    name               shown in the editor
    refresh_seconds    how often to redraw it while it's on the sign
    has_content(now)   False when there's nothing worth showing; the sequence skips it then
    render(now)        a Bitmap of the whole sign
"""

from departures import DeparturesScreen
from spotify import SpotifyScreen
from weather import WeatherScreen

# Keys are what sequence files store, so don't rename them once in use.
SPECIAL_SCREENS = {
    "departures-kth": DeparturesScreen,
    "weather-now": WeatherScreen,
    "spotify-now": SpotifyScreen,
}

LABEL_PREFIX = "★ "  # Marks special screens in the editor's lists, apart from saved scenes

_instances = {}


def get_special_screen(key):
    """The special screen for a key, created the first time it's asked for.

    Creating it starts any background fetching it needs, so screens nobody
    uses never touch the network. Returns None for an unknown key.
    """
    if key not in SPECIAL_SCREENS:
        return None
    if key not in _instances:
        _instances[key] = SPECIAL_SCREENS[key]()
    return _instances[key]


def special_label(key):
    """How a special screen is shown in the editor, e.g. "★ Avgångar: Tekniska högskolan"."""
    screen_class = SPECIAL_SCREENS.get(key)
    return LABEL_PREFIX + (screen_class.name if screen_class else f"{key} (unknown)")


def special_labels():
    return [special_label(key) for key in SPECIAL_SCREENS]


def key_for_label(label):
    """The key for a label from special_labels(), or None if it isn't one."""
    for key in SPECIAL_SCREENS:
        if special_label(key) == label:
            return key
    return None
