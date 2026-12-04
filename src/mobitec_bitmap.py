"""Example: build a Scene from text and graphics and send it to the sign.

Run from the project root:
    python src/mobitec_bitmap.py                  # shows the built-in example scene
    python src/mobitec_bitmap.py "Example"        # shows a saved scene, by name
    python src/mobitec_bitmap.py scenes/x.json    # shows a saved scene, by file
    python src/mobitec_bitmap.py --list           # lists saved scenes

COM setup for the emulator: download https://sourceforge.net/projects/com0com/
and set up a virtual COM port pair with the option "use Ports class".
Then run `python src/screen_emulator.py` on the other end of the pair.
"""

import sys

import designs
from Bitmap import Bitmap
from elements import BitmapElement, TextElement
from MobitecDisplay import MobitecDisplay
from scene import Scene, list_scenes


def example_scene():
    logo = Bitmap.from_rows(designs.standard_m)

    scene = Scene(112, 16, name="Example")
    scene.add(BitmapElement(x=2, y=2, bitmap=logo))
    scene.add(BitmapElement(x=82, y=2, bitmap=logo))
    scene.add(TextElement(x=32, y=1, text="SMÖRJIS", font="7x14", size=14))
    return scene


if __name__ == "__main__":
    if sys.argv[1:] == ["--list"]:
        for name, path in list_scenes():
            print(f"{name}  ({path.name})")
        sys.exit()

    scene = Scene.load(sys.argv[1]) if len(sys.argv) > 1 else example_scene()

    port = "/dev/ttyS0"  # Pi Zero W
    # port = "COM8"      # PC

    print(f"Running scene: {scene.name}")
    flipdot = MobitecDisplay(port, address=0x06, width=112, height=16)

    print("Clearing")
    flipdot.clear_display()

    print("Displaying")
    flipdot.print_image(scene.render())
    flipdot.display()
