"""A Tk canvas that shows a flipdot screen as a grid of square pixels."""

import tkinter as tk

OFF_COLOR = "#142019"
ON_COLOR = "#f2c84b"
GRID_COLOR = "#26382c"
SELECTION_COLOR = "#4fc3f7"


class PixelCanvas(tk.Canvas):
    """Shows a grid of on/off pixels. Only pixels that change are redrawn, so updating is cheap."""

    def __init__(self, master, columns=112, rows=16, pixel_size=8, **options):
        super().__init__(
            master,
            width=columns * pixel_size,
            height=rows * pixel_size,
            background=OFF_COLOR,
            highlightthickness=0,
            **options,
        )
        self.columns = columns
        self.rows = rows
        self.pixel_size = pixel_size
        self._lit = [[False] * columns for _ in range(rows)]
        self._items = [
            [
                self.create_rectangle(
                    x * pixel_size,
                    y * pixel_size,
                    (x + 1) * pixel_size,
                    (y + 1) * pixel_size,
                    fill=OFF_COLOR,
                    outline=GRID_COLOR,
                )
                for x in range(columns)
            ]
            for y in range(rows)
        ]
        self._selection = None

    def set_pixels(self, pixels):
        """Show a grid addressed as pixels[y][x]. Missing rows or columns are shown as off."""
        for y in range(self.rows):
            row = pixels[y] if y < len(pixels) else ()
            for x in range(self.columns):
                lit = bool(row[x]) if x < len(row) else False
                if lit != self._lit[y][x]:
                    self._lit[y][x] = lit
                    self.itemconfigure(self._items[y][x], fill=ON_COLOR if lit else OFF_COLOR)

    def set_frame(self, bitmap):
        """Show a Bitmap, e.g. the result of Scene.render()."""
        self.set_pixels(bitmap.pixels)

    def clear(self):
        self.set_pixels([])

    def set_selection(self, box):
        """Draw a dashed box around (x, y, width, height) in screen pixels, or remove it with None."""
        if self._selection is not None:
            self.delete(self._selection)
            self._selection = None
        if box is None:
            return
        x, y, width, height = box
        size = self.pixel_size
        self._selection = self.create_rectangle(
            x * size - 1,
            y * size - 1,
            (x + width) * size + 1,
            (y + height) * size + 1,
            outline=SELECTION_COLOR,
            width=2,
            dash=(4, 2),
        )

    def pixel_at(self, canvas_x, canvas_y):
        """Convert a mouse position on the canvas to screen pixel coordinates."""
        return canvas_x // self.pixel_size, canvas_y // self.pixel_size
