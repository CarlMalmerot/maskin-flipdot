"""Loading BDF bitmap fonts and rendering text into Bitmaps."""

from functools import lru_cache
from pathlib import Path

from Bitmap import Bitmap

FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"


def list_fonts():
    """Names of the fonts in the project's fonts/ folder, e.g. ["5x7", "7x14", "9x15"]."""
    return sorted(path.stem for path in FONTS_DIR.glob("*.bdf"))


def resolve_font_path(font):
    """Accept a font name like "7x14" or a path to a .bdf file.

    Names are looked up in the project's fonts/ folder, so scenes don't depend
    on which directory the program is started from.
    """
    path = Path(font)
    if path.is_file():
        return path.resolve()
    name = path.name if path.suffix == ".bdf" else path.name + ".bdf"
    candidate = FONTS_DIR / name
    if candidate.is_file():
        return candidate
    raise FileNotFoundError(f"Font not found: {font!r} (looked in {FONTS_DIR})")


@lru_cache(maxsize=None)
def load_bdf_font(font):
    """Parse a BDF font once and cache it. Returns (glyphs, fallback, ascent, line_height)."""
    path = resolve_font_path(font)
    lines = path.read_text(encoding="ascii").splitlines()

    properties = {}
    glyphs = {}
    default_char = ord("?")
    index = 0
    while index < len(lines):
        parts = lines[index].split()
        if not parts:
            index += 1
            continue

        if parts[0] == "FONT_ASCENT":
            properties["ascent"] = int(parts[1])
        elif parts[0] == "FONT_DESCENT":
            properties["descent"] = int(parts[1])
        elif parts[0] == "FONTBOUNDINGBOX":
            properties["bounding_box"] = tuple(map(int, parts[1:5]))
        elif parts[0] == "DEFAULT_CHAR":
            default_char = int(parts[1])
        elif parts[0] == "STARTCHAR":
            glyph = {}
            index += 1
            while index < len(lines):
                glyph_parts = lines[index].split()
                if glyph_parts:
                    key = glyph_parts[0]
                    if key == "ENCODING":
                        encoding = int(glyph_parts[1])
                        if encoding < 0 and len(glyph_parts) > 2:
                            encoding = int(glyph_parts[2])
                        glyph["encoding"] = encoding
                    elif key == "DWIDTH":
                        glyph["advance"] = int(glyph_parts[1])
                    elif key == "BBX":
                        glyph["box"] = tuple(map(int, glyph_parts[1:5]))
                    elif key == "BITMAP":
                        width, height, _, _ = glyph["box"]
                        index += 1
                        rows = lines[index : index + height]
                        if len(rows) != height:
                            raise ValueError("Incomplete BDF bitmap for glyph.")
                        glyph["pixels"] = [
                            tuple(
                                (int(row, 16) >> (len(row) * 4 - 1 - x)) & 1
                                for x in range(width)
                            )
                            for row in rows
                        ]
                        index += height
                        continue
                    elif key == "ENDCHAR":
                        encoding = glyph.get("encoding", -1)
                        if encoding >= 0 and "pixels" in glyph:
                            glyphs[encoding] = glyph
                        break
                index += 1
        index += 1

    bounding_box = properties.get("bounding_box")
    if not glyphs or bounding_box is None:
        raise ValueError("The font file is not a supported BDF bitmap font.")

    _, box_height, _, box_y = bounding_box
    ascent = properties.get("ascent", box_height + box_y)
    descent = properties.get("descent", -box_y)
    line_height = ascent + descent
    if line_height <= 0:
        raise ValueError("The BDF font has invalid line metrics.")

    fallback = glyphs.get(ord("?")) or glyphs.get(default_char)
    return glyphs, fallback, ascent, line_height


def render_text(text, font, size=None):
    """Render text with a BDF font into a Bitmap.

    ``size`` is the output line height in pixels. If omitted, the font's
    native line height is used.
    """
    glyphs, fallback, ascent, line_height = load_bdf_font(str(font))
    if size is None:
        size = line_height
    if not isinstance(size, int) or size <= 0:
        raise ValueError("size must be a positive whole number of pixels.")

    text_lines = text.splitlines() or [""]
    native_height = line_height * len(text_lines)
    native_width = 0
    placements = []

    for line_index, line in enumerate(text_lines):
        cursor_x = 0
        baseline = line_index * line_height + ascent
        for character in line:
            glyph = glyphs.get(ord(character), fallback)
            if glyph is None:
                raise ValueError("The BDF font has no glyph for this text.")

            glyph_width, glyph_height, glyph_x, glyph_y = glyph["box"]
            left = cursor_x + glyph_x
            top = baseline - glyph_y - glyph_height
            placements.append((left, top, glyph))
            native_width = max(native_width, left + glyph_width)
            cursor_x += glyph["advance"]
        native_width = max(native_width, cursor_x)

    native_bitmap = Bitmap(native_width, native_height)
    for left, top, glyph in placements:
        glyph_width, glyph_height, _, _ = glyph["box"]
        for y in range(glyph_height):
            target_y = top + y
            if not 0 <= target_y < native_height:
                continue
            for x in range(glyph_width):
                target_x = left + x
                if (
                    0 <= target_x < native_width
                    and glyph["pixels"][y][x]
                ):
                    native_bitmap.pixels[target_y][target_x] = True

    if size == line_height:
        return native_bitmap

    scaled_width = (
        max(1, (native_width * size + line_height // 2) // line_height)
        if native_width
        else 0
    )
    scaled_height = size * len(text_lines)
    bitmap = Bitmap(scaled_width, scaled_height)
    for y in range(scaled_height):
        source_y = y * native_height // scaled_height
        for x in range(scaled_width):
            source_x = x * native_width // scaled_width
            bitmap.pixels[y][x] = native_bitmap.pixels[source_y][source_x]
    return bitmap
