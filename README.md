# maskin-flipdot

<p align="center">
  <img src="1009.jpg" width="67%" height="67%">
</p>

Python code and documentation for driving Mobitec flipdot displays over serial.

## About this fork

This is a fork of [Nosen92/maskin-flipdot](https://github.com/Nosen92/maskin-flipdot). The original drives the sign with its built-in fonts, cursor positions and a separate image mode, and there's a lot of protocol detail to keep track of.

This fork takes a simpler approach: **everything on the sign is a bitmap**. You build a screen from elements such as text and simple graphics. The code draws them into one 112×16 picture and sends that to the sign. Text is drawn with our own fonts, so the sign's internal fonts aren't used.

The goal is a **GUI where you design screens visually**, with text and graphics, and save them. The sign then plays them back. The GUI isn't built yet. See [Roadmap](#roadmap).
The plan is to have an ESP32-based PCB made that acts as a serial bridge and relays the serial data from a PC out to several signs, each with an ESP based board and RS485 converter. The final PCB design will be made available here. 

The original Python scripts, Arduino sketches and Pico web UI are kept in [legacy/](legacy/).
BDF fonts found under maskin-flipdot/fonts can be found at: https://ha1tch.github.io/bdf-fonts/font_catalogue.html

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

### The editor

Start the editor from the project root:

```
python src/editor.py
```

- **Scene tab:** add text, an image file, or a drawing from `designs.py`. New elements start at the top-left corner. Drag an element with the mouse to move it, or click it and use the arrow keys (hold Shift for 5 pixels) or the Center buttons. Name the scene and press Save.
- **Sequence tab:** add saved scenes and set how long each is shown. The minimum is 10 seconds. Press Run, and the sequence loops until you press Stop. Sequences are saved as JSON in `sequences/`.
- **Special screens:** the Sequence tab's add list also has special screens, marked with ★. They are drawn by code from live data, so they can't be changed in the editor. While one is shown it is redrawn regularly, and sent to the sign only when the picture changes. When it has nothing to show, for example no trains at night, the sequence skips it. There are three so far:
  - `★ Avgångar: Tekniska högskolan`: the next tube departures in each direction, from SL's API. Try it on its own with `python src/departures.py`.
  - `★ Väder: just nu`: the current weather from MET Norway's nowcast API: the conditions, the temperature and what it feels like, wind speed and precipitation. Try it with `python src/weather.py`.
  - `★ Spotify: spelas nu`: the song playing in the Spotify desktop app on the PC running the editor, with the song on the top row and the artist below. It reads Spotify's window title, so it needs no Spotify login, but it only works on Windows. Try it with `python src/spotify.py`.

  Each of these scripts also takes a serial port, for example `python src/weather.py COM9`, to send the screen to the sign.

Enter the sign's serial port and address at the top of the window to send to the sign. Sending happens in the background, so the window never freezes.

### From code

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

### Saving and loading scenes

Give a scene a name, then save it as JSON in the [scenes/](scenes/) folder. You can load it again by name or by file path:

```python
scene = Scene(112, 16, name="Next stop")
scene.save()                     # -> scenes/next-stop.json
scene = Scene.load("Next stop")  # or Scene.load("scenes/next-stop.json")
```

`list_scenes()` returns the name and path of every saved scene. In a scene file, bitmap graphics are stored as rows of `#` (on) and `.` (off), so you can read and edit them by hand. See [scenes/example.json](scenes/example.json).

A full example is in [src/mobitec_bitmap.py](src/mobitec_bitmap.py). Run it from the project root with `python src/mobitec_bitmap.py`. Add a scene name to show a saved scene, for example `python src/mobitec_bitmap.py "Example"`. Use `--list` to see all saved scenes.

### Testing without a sign

[src/screen_emulator.py](src/screen_emulator.py) shows what the sign would display, in a window on your PC. It listens on a serial port. On Windows, create a virtual COM port pair with [com0com](https://sourceforge.net/projects/com0com/), then point the emulator at one port and the code at the other.

## Project layout

| File | What it does |
| --- | --- |
| `src/Bitmap.py` | A grid of on/off pixels |
| `src/fonts.py` | Loads BDF fonts and renders text into bitmaps |
| `src/elements.py` | Things you can put on a screen: `TextElement`, `BitmapElement` |
| `src/scene.py` | A full screen made of elements, rendered into one bitmap. Saves and loads scenes as JSON |
| `scenes/` | Saved scenes |
| `src/sequence.py` | A list of saved scenes with a time for each, saved as JSON in `sequences/` |
| `src/special_screens.py` | Screens drawn by code from live data, which sequences can show by name |
| `src/departures.py` | The departures board: fetches tube departures from SL's API and draws them |
| `src/weather.py` | The weather screen: fetches the current weather from MET Norway and draws it |
| `src/spotify.py` | The now-playing screen: reads the song from the Spotify desktop app and draws it |
| `src/editor.py` | The editor window, for scenes and sequences |
| `src/pixel_canvas.py` | The pixel-grid preview used by the editor and the emulator |
| `src/sign_output.py` | Sends frames to the sign on a background thread |
| `src/MobitecDisplay.py` | Encodes a bitmap in the [Mobitec protocol](protocol.md) and sends it over serial |
| `src/screen_emulator.py` | Shows Mobitec packets in a window, for testing without the sign |
| `src/designs.py` | Hand-drawn pixel graphics, including bar-themed ones: a beer, cheers, wine, a cocktail, smileys, a heart and music notes |

## Roadmap

1. ~~Elements and scenes rendered into one bitmap~~
2. ~~Save and load scenes as JSON files~~
3. Simplify the serial output and add tests
4. ~~Sequences: show several scenes in turn, in a loop~~. Transition effects between scenes are still to do
5. ~~A GUI for designing scenes~~ (Tk editor, `src/editor.py`)
6. Live content that updates: ~~departures, weather and now playing on Spotify~~. A clock is still to do

## Contributing

If you would like to contribute to this project, please open an issue or submit a pull request on GitHub.

## License

This project is licensed under the MIT License. See the `LICENSE` file for more information.

## Further reading

The controller board inside the sign is documented in prefixFelix's [controller.md](https://github.com/prefixFelix/mobitec-flipdot/blob/main/docs/controller.md).
