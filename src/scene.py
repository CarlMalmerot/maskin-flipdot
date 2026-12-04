import json
from pathlib import Path

from Bitmap import Bitmap
from elements import Element

# Default folder for saved scenes: <project root>/scenes
SCENES_DIR = Path(__file__).resolve().parent.parent / "scenes"

FILE_FORMAT = "flipdot-scene"
FILE_VERSION = 1


class Scene:
    """
    One full screen's worth of content, built from elements (text, graphics...).
    Nothing is drawn until render() is called, so elements can be changed,
    moved or removed freely in between.
    """
    def __init__(self, width=112, height=16, elements=None, name="Untitled"):
        self.name = name
        self.width = width
        self.height = height
        self.elements: list[Element] = list(elements) if elements else []

    def add(self, element: Element) -> Element:
        """Add an element on top of the existing ones. Returns it so it can be edited later."""
        self.elements.append(element)
        return element

    def remove(self, element: Element):
        self.elements.remove(element)

    def move(self, element: Element, dx=0, dy=0):
        """Move an element by a number of pixels, e.g. move(el, dx=1) for one step right.

        Elements may move partly or fully off-screen; the parts outside are not drawn.
        """
        element.x += dx
        element.y += dy

    def center(self, element: Element, horizontal=True, vertical=True):
        """Center an element on the screen, based on its visible pixels.

        Uses the lit pixels rather than the full bitmap, so a text's trailing
        letter spacing and the room below the line for g, j etc. don't push it
        off-center. Where the space left over is odd, the extra pixel goes on
        the right or bottom side.
        """
        bitmap = element.render()
        bounds = bitmap.ink_bounds() or (0, 0, bitmap.width, bitmap.height)
        left, top, width, height = bounds
        if horizontal:
            element.x = (self.width - width) // 2 - left
        if vertical:
            element.y = (self.height - height) // 2 - top

    def render(self) -> Bitmap:
        """Draw every element, in order, onto a blank full-screen bitmap."""
        frame = Bitmap(self.width, self.height)
        for element in self.elements:
            frame.blit(element.render(), element.x, element.y)
        return frame

    # --- Saving and loading -------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "format": FILE_FORMAT,
            "version": FILE_VERSION,
            "name": self.name,
            "width": self.width,
            "height": self.height,
            "elements": [element.to_dict() for element in self.elements],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Scene":
        if data.get("format") != FILE_FORMAT:
            raise ValueError("This is not a flipdot scene file.")
        if data.get("version", 1) > FILE_VERSION:
            raise ValueError(
                f"Scene file version {data['version']} is newer than this code supports ({FILE_VERSION})."
            )
        return cls(
            name=data.get("name", "Untitled"),
            width=data.get("width", 112),
            height=data.get("height", 16),
            elements=[Element.from_dict(element) for element in data.get("elements", [])],
        )

    def save(self, path=None) -> Path:
        """Save as JSON. Without a path, saves to scenes/<name>.json. Returns the path used."""
        path = Path(path) if path is not None else SCENES_DIR / (filename_for(self.name) + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return path

    @classmethod
    def load(cls, path) -> "Scene":
        """Load a scene from a JSON file path, or by name from the scenes/ folder."""
        path = Path(path)
        if not path.is_file():
            by_name = find_scene(str(path))
            if by_name is None:
                raise FileNotFoundError(f"No scene file or saved scene named {str(path)!r}")
            path = by_name
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))


def filename_for(name: str) -> str:
    """Turn a scene name into a safe file name, e.g. "Next stop: Ön" -> "next-stop-ön"."""
    cleaned = "".join(char if char.isalnum() else "-" for char in name.strip().lower())
    return "-".join(part for part in cleaned.split("-") if part) or "untitled"


def list_scenes(folder=SCENES_DIR) -> list[tuple[str, Path]]:
    """Return (name, path) for every saved scene in a folder, sorted by name."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    scenes = []
    for path in folder.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("format") == FILE_FORMAT:
            scenes.append((data.get("name", path.stem), path))
    return sorted(scenes, key=lambda scene: scene[0].lower())


def find_scene(name: str, folder=SCENES_DIR) -> Path | None:
    """Find a saved scene by its name (not case-sensitive)."""
    for scene_name, path in list_scenes(folder):
        if scene_name.lower() == name.lower():
            return path
    return None
