"""Sequences: a list of saved scenes, each shown for a number of seconds, played in a loop."""

import json
from dataclasses import dataclass
from pathlib import Path

from scene import filename_for

# Default folder for saved sequences: <project root>/sequences
SEQUENCES_DIR = Path(__file__).resolve().parent.parent / "sequences"

FILE_FORMAT = "flipdot-sequence"
FILE_VERSION = 1

MIN_SECONDS = 10  # Shortest time a scene may be shown, to spare the flipdot mechanics
DEFAULT_SECONDS = 15


@dataclass
class SequenceItem:
    """One step of a sequence: either a saved scene or a special screen (see special_screens.py)."""
    scene: str = ""    # The scene's name, as saved in the scenes/ folder
    seconds: int = DEFAULT_SECONDS
    special: str = ""  # Or: a special screen's key, e.g. "departures-kth"

    def __post_init__(self):
        if bool(self.scene) == bool(self.special):
            raise ValueError("A sequence item needs either a scene or a special screen.")
        if self.seconds < MIN_SECONDS:
            raise ValueError(f"A scene must be shown for at least {MIN_SECONDS} seconds.")

    def to_dict(self) -> dict:
        if self.special:
            return {"special": self.special, "seconds": self.seconds}
        return {"scene": self.scene, "seconds": self.seconds}


class Sequence:
    """Saved scenes referred to by name, so edits to a scene show up in every sequence using it."""

    def __init__(self, name="Untitled", items=None):
        self.name = name
        self.items: list[SequenceItem] = list(items) if items else []

    def to_dict(self) -> dict:
        return {
            "format": FILE_FORMAT,
            "version": FILE_VERSION,
            "name": self.name,
            "items": [item.to_dict() for item in self.items],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Sequence":
        if data.get("format") != FILE_FORMAT:
            raise ValueError("This is not a flipdot sequence file.")
        if data.get("version", 1) > FILE_VERSION:
            raise ValueError(
                f"Sequence file version {data['version']} is newer than this code supports ({FILE_VERSION})."
            )
        items = [
            SequenceItem(
                scene=item.get("scene", ""),
                special=item.get("special", ""),
                seconds=item.get("seconds", DEFAULT_SECONDS),
            )
            for item in data.get("items", [])
        ]
        return cls(name=data.get("name", "Untitled"), items=items)

    def save(self, path=None) -> Path:
        """Save as JSON. Without a path, saves to sequences/<name>.json. Returns the path used."""
        path = Path(path) if path is not None else default_path(self.name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return path

    @classmethod
    def load(cls, path) -> "Sequence":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def default_path(name: str) -> Path:
    return SEQUENCES_DIR / (filename_for(name) + ".json")


def list_sequences(folder=SEQUENCES_DIR) -> list[tuple[str, Path]]:
    """Return (name, path) for every saved sequence in a folder, sorted by name."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    sequences = []
    for path in folder.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("format") == FILE_FORMAT:
            sequences.append((data.get("name", path.stem), path))
    return sorted(sequences, key=lambda sequence: sequence[0].lower())


def find_sequence(name: str, folder=SEQUENCES_DIR) -> Path | None:
    for sequence_name, path in list_sequences(folder):
        if sequence_name.lower() == name.lower():
            return path
    return None
