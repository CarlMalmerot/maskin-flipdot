"""Scene elements: descriptions of what to draw and where.

An element stores its settings (text, font, position...) rather than finished
pixels, so it can be edited and re-rendered at any time. Each element turns
itself into a Bitmap with render(); the Scene decides where that goes using
the element's x and y.
"""

from dataclasses import dataclass

from Bitmap import Bitmap
from fonts import render_text


@dataclass
class Element:
    x: int = 0
    y: int = 0

    def render(self) -> Bitmap:
        raise NotImplementedError


@dataclass
class TextElement(Element):
    text: str = ""
    font: str = "7x14"      # Font name in fonts/ or a path to a .bdf file
    size: int | None = None  # Line height in pixels; None = the font's own size

    def render(self) -> Bitmap:
        return render_text(self.text, self.font, self.size)


@dataclass
class BitmapElement(Element):
    """Fixed pixel art: a drawing from designs.py, an imported PNG, or later the GUI's pixel editor."""
    bitmap: Bitmap | None = None

    def render(self) -> Bitmap:
        if self.bitmap is None:
            return Bitmap(0, 0)
        return self.bitmap
