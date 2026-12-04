"""Scene elements: descriptions of what to draw and where.

An element stores its settings (text, font, position...) rather than finished
pixels, so it can be edited and re-rendered at any time. Each element turns
itself into a Bitmap with render(); the Scene decides where that goes using
the element's x and y.

Each element type also converts to and from a plain dict (to_dict/from_dict),
which is how it is stored in a scene's JSON file. The "type" key says which
class to use when loading.
"""

from dataclasses import dataclass
from typing import ClassVar

from Bitmap import Bitmap
from fonts import render_text


@dataclass
class Element:
    x: int = 0
    y: int = 0

    type: ClassVar[str] = ""  # Name used in saved files, set by each subclass

    def render(self) -> Bitmap:
        raise NotImplementedError

    def bitmap_size(self) -> tuple[int, int]:
        """(width, height) of the element's bitmap, including any empty margins."""
        bitmap = self.render()
        return bitmap.width, bitmap.height

    def to_dict(self) -> dict:
        return {"type": self.type, "x": self.x, "y": self.y}

    @staticmethod
    def from_dict(data: dict) -> "Element":
        """Create the right kind of element from a dict loaded from a scene file."""
        element_type = data.get("type")
        if element_type not in ELEMENT_TYPES:
            raise ValueError(f"Unknown element type: {element_type!r}")
        return ELEMENT_TYPES[element_type]._from_dict(data)


@dataclass
class TextElement(Element):
    text: str = ""
    font: str = "7x14"      # Font name in fonts/ or a path to a .bdf file
    size: int | None = None  # Line height in pixels; None = the font's own size

    type: ClassVar[str] = "text"

    def render(self) -> Bitmap:
        return render_text(self.text, self.font, self.size)

    def to_dict(self) -> dict:
        return {**super().to_dict(), "text": self.text, "font": self.font, "size": self.size}

    @classmethod
    def _from_dict(cls, data: dict) -> "TextElement":
        return cls(
            x=data.get("x", 0),
            y=data.get("y", 0),
            text=data.get("text", ""),
            font=data.get("font", "7x14"),
            size=data.get("size"),
        )


@dataclass
class BitmapElement(Element):
    """Fixed pixel art: a drawing from designs.py, an imported PNG, or later the GUI's pixel editor."""
    bitmap: Bitmap | None = None

    type: ClassVar[str] = "bitmap"

    def render(self) -> Bitmap:
        if self.bitmap is None:
            return Bitmap(0, 0)
        return self.bitmap

    def to_dict(self) -> dict:
        pixels = self.bitmap.to_strings() if self.bitmap is not None else []
        return {**super().to_dict(), "pixels": pixels}

    @classmethod
    def _from_dict(cls, data: dict) -> "BitmapElement":
        pixels = data.get("pixels") or []
        if any(len(row) != len(pixels[0]) for row in pixels):
            raise ValueError("All pixel rows in a bitmap element must be the same length.")
        return cls(
            x=data.get("x", 0),
            y=data.get("y", 0),
            bitmap=Bitmap.from_strings(pixels) if pixels else None,
        )


# Element types that can appear in a scene file, by their "type" value.
ELEMENT_TYPES = {cls.type: cls for cls in (TextElement, BitmapElement)}
