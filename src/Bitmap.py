class Bitmap:
    """
    A plain grid of on/off pixels. It has no position: where it ends up on the
    display is decided by the element that places it (see elements.py).
    Attributes:
        width (int): Bitmap width.
        height (int): Bitmap height.
        pixels (list of lists of bool): Addressed like this: pixels[y][x]
    """
    def __init__(self, width, height, pixels=None):
        self.width = width
        self.height = height
        if pixels is None:
            self.pixels = [[False] * width for _ in range(height)]
        else:
            if len(pixels) != height or any(len(row) != width for row in pixels):
                raise ValueError("pixels must be a height x width grid.")
            self.pixels = [[bool(p) for p in row] for row in pixels]

    @classmethod
    def from_rows(cls, rows):
        """Build a bitmap from a list of rows, e.g. the 0/1 lists in designs.py."""
        height = len(rows)
        width = len(rows[0]) if rows else 0
        return cls(width, height, rows)

    @classmethod
    def from_strings(cls, rows, on="#"):
        """Build a bitmap from text rows like ["#..#", ".##."]. Used for saved scenes."""
        return cls.from_rows([[char == on for char in row] for row in rows])

    def to_strings(self, on="#", off="."):
        """Pixels as text rows, one string per row. Readable and editable in a JSON file."""
        return ["".join(on if pixel else off for pixel in row) for row in self.pixels]

    @classmethod
    def from_png(cls, image_path, size=None, threshold=128):
        """Load an image file. Dark pixels become 'on'. Optionally resize to (width, height)."""
        from PIL import Image

        image = Image.open(image_path).convert("L")  # Greyscale
        if size is not None:
            image = image.resize(size)
        width, height = image.size
        bitmap = cls(width, height)
        for y in range(height):
            for x in range(width):
                bitmap.pixels[y][x] = image.getpixel((x, y)) < threshold
        return bitmap

    def blit(self, source, x, y):
        """Draw the 'on' pixels of another bitmap onto this one at (x, y), clipping at the edges."""
        for source_y in range(source.height):
            target_y = y + source_y
            if not 0 <= target_y < self.height:
                continue
            target_row = self.pixels[target_y]
            source_row = source.pixels[source_y]
            for source_x in range(source.width):
                target_x = x + source_x
                if 0 <= target_x < self.width and source_row[source_x]:
                    target_row[target_x] = True

    def ink_bounds(self):
        """The box around the 'on' pixels, as (left, top, width, height).

        Ignores empty margins, such as the spacing after the last letter of a
        text. Returns None if no pixels are on.
        """
        rows = [y for y, row in enumerate(self.pixels) if any(row)]
        if not rows:
            return None
        columns = [x for x in range(self.width) if any(row[x] for row in self.pixels)]
        left, top = columns[0], rows[0]
        return left, top, columns[-1] - left + 1, rows[-1] - top + 1

    def convert_to_sm(self):
        """Converts a regular bitmap to subcolumn matrix."""
        subcolumn_matrix = []
        for full_bands in range(self.height//5):
            band = []
            for subcolumns in range(self.width):
                subcolumn = []
                for subcolumn_pixel in range(5):
                    subcolumn.append(self.pixels[full_bands * 5 + subcolumn_pixel][subcolumns])
                band.append(subcolumn)
            subcolumn_matrix.append(band)
        if self.height%5 != 0:
            band = []
            for subcolumns in range(self.width):
                subcolumn = []
                for subcolumn_pixel in range(self.height - self.height%5, self.height):
                    subcolumn.append(self.pixels[subcolumn_pixel][subcolumns])
                band.append(subcolumn)
            subcolumn_matrix.append(band)
        return subcolumn_matrix

    def __eq__(self, other):
        if not isinstance(other, Bitmap):
            return NotImplemented
        return (
            self.width == other.width
            and self.height == other.height
            and self.pixels == other.pixels
        )

    def __repr__(self):
        return f"Bitmap({self.width}x{self.height})"
