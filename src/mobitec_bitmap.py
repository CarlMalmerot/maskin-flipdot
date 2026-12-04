"""Example: build a Scene from text and graphics and send it to the sign.

Run from the project root:
    python src/mobitec_bitmap.py

COM setup for the emulator: download https://sourceforge.net/projects/com0com/
and set up a virtual COM port pair with the option "use Ports class".
Then run `python src/screen_emulator.py` on the other end of the pair.
"""

import designs
from Bitmap import Bitmap
from elements import BitmapElement, TextElement
from MobitecDisplay import MobitecDisplay
from scene import Scene


def example_scene():
    logo = Bitmap.from_rows(designs.standard_m)

    scene = Scene(112, 16)
    scene.add(BitmapElement(x=2, y=2, bitmap=logo))
    scene.add(BitmapElement(x=82, y=2, bitmap=logo))
    scene.add(TextElement(x=32, y=1, text="SMÖRJIS", font="7x14", size=14))
    return scene


if __name__ == "__main__":
    port = "/dev/ttyS0"  # Pi Zero W
    # port = "COM8"      # PC

    print("Running...")
    flipdot = MobitecDisplay(port, address=0x06, width=112, height=16)

    print("Clearing")
    flipdot.clear_display()

    print("Displaying")
    flipdot.print_image(example_scene().render())
    flipdot.display()
