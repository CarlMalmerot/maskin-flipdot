# maskin-flipdot

<p align="center">
  <img src="1009.jpg" width="67%" height="67%">
</p>

Python code and documentation for driving Mobitec flipdot displays over serial.

## About this fork

This is a fork of [Nosen92/maskin-flipdot](https://github.com/Nosen92/maskin-flipdot). The original drives the sign with its built-in fonts, cursor positions and a separate image mode, and there's a lot of protocol detail to keep track of.

This fork takes a simpler approach: **everything on the sign is a bitmap**. You build a screen from elements such as text and simple graphics. The code draws them into one 112×16 picture and sends that to the sign. Text is drawn with our own fonts, so the sign's internal fonts aren't used.

The goal is a **GUI where you design screens visually**, with text and graphics, and save them. The sign then plays them back. The GUI isn't built yet. See [Roadmap](#roadmap).

The original Python scripts, Arduino sketches and Pico web UI are kept in [legacy/](legacy/).

## Hardware

This library is tested with a MAX485 module for converting the TTL serial signals to RS-485. Serial communication has been tested and confirmed working using: Raspberry Pi (see hookup diagram below), USB-to-TTL dongles with CP2102 chipsets, and Wemos D1 mini with CH340 chipsets.

<p align="center">
  <img src="schematic.png" width="33%" height="33%">
</p>


The pinout from the mobitec flipdot display is:

- Red — +24V
- Black — Ground
- White — RS-485 D+ (A)
- Green — RS-485 D- (B)

See [protocol.md](protocol.md) documentation for more info about the mobitec protocol.

## Installation

To use this project, you'll need to do the following:

1. Clone the repository:

`cd ~`

`git clone https://github.com/CarlMalmerot/maskin-flipdot`

`cd maskin-flipdot`

2. Install the required dependencies:

`pip install -r requirements.txt`


## Usage

Build a `Scene` from elements, render it to a bitmap, and send it to the sign. The code lives in [src/](src/), so run this from there or add `src/` to your Python path:

```python
from Bitmap import Bitmap
from elements import BitmapElement, TextElement
from MobitecDisplay import MobitecDisplay
from scene import Scene
import designs

scene = Scene(112, 16)
scene.add(BitmapElement(x=2, y=2, bitmap=Bitmap.from_rows(designs.standard_m)))
scene.add(TextElement(x=32, y=1, text="SMÖRJIS", font="7x14", size=14))

sign = MobitecDisplay("/dev/ttyS0", address=0x06, width=112, height=16)
sign.print_image(scene.render())
sign.display()
```

Elements keep their settings instead of finished pixels. You can change one, for example `title.text = "NÄSTA"`, and call `render()` again.

The fonts are BDF bitmap fonts in [fonts/](fonts/). Refer to them by name, such as `"5x7"` or `"7x14"`. To make a bitmap from an image file, use `Bitmap.from_png("logo.png")`.

A full example is in [src/mobitec_bitmap.py](src/mobitec_bitmap.py). Run it from the project root with `python src/mobitec_bitmap.py`.

### Testing without a sign

[src/screen_emulator.py](src/screen_emulator.py) shows what the sign would display, in a window on your PC. It listens on a serial port. On Windows, create a virtual COM port pair with [com0com](https://sourceforge.net/projects/com0com/), then point the emulator at one port and the code at the other.

## Project layout

| File | What it does |
| --- | --- |
| `src/Bitmap.py` | A grid of on/off pixels |
| `src/fonts.py` | Loads BDF fonts and renders text into bitmaps |
| `src/elements.py` | Things you can put on a screen: `TextElement`, `BitmapElement` |
| `src/scene.py` | A full screen made of elements, rendered into one bitmap |
| `src/MobitecDisplay.py` | Encodes a bitmap in the [Mobitec protocol](protocol.md) and sends it over serial |
| `src/screen_emulator.py` | Shows Mobitec packets in a window, for testing without the sign |
| `src/designs.py` | Hand-drawn pixel graphics |

## Roadmap

1. ~~Elements and scenes rendered into one bitmap~~
2. Save and load scenes as JSON files
3. Simplify the serial output and add tests
4. Playlists: show several scenes in turn, with transitions
5. A GUI for designing scenes, probably a web editor served from the Raspberry Pi
6. Live content, such as clocks and other data that updates

## Contributing

If you would like to contribute to this project, please open an issue or submit a pull request on GitHub.

## License

This project is licensed under the MIT License. See the `LICENSE` file for more information.

## Further reading

The controller board inside the sign is documented in prefixFelix's [controller.md](https://github.com/prefixFelix/mobitec-flipdot/blob/main/docs/controller.md).
