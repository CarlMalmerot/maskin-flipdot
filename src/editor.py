""" Flipdot editor: design scenes, build sequences of them, and play them on the sign.

Run from the project root:
    python src/editor.py

Scene tab:    add text and images, move them with the arrow keys (Shift = 5 px),
              center them, then name the scene and save it.
Sequence tab: pick saved scenes, set how long each is shown (at least 10 s),
              and run the sequence. It loops until you press Stop.
"""

import math
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import designs
from Bitmap import Bitmap
from elements import BitmapElement, TextElement
from fonts import list_fonts
from pixel_canvas import PixelCanvas
from scene import SCENES_DIR, Scene, filename_for, find_scene, list_scenes
from sequence import (
    DEFAULT_SECONDS,
    MIN_SECONDS,
    Sequence,
    SequenceItem,
    default_path,
    find_sequence,
    list_sequences,
)
from sign_output import SignOutput, list_serial_ports, port_from_label
from special_screens import get_special_screen, key_for_label, special_label, special_labels

WIDTH, HEIGHT = 112, 16
PIXEL_SIZE = 12
MAX_SECONDS = 24 * 60 * 60
NOTHING_RETRY_SECONDS = 5  # With nothing to show (e.g. no trains at night), how often to look again
PROJECT_URL = "https://github.com/CarlMalmerot/maskin-flipdot"

# Widgets where the arrow keys already mean something, so they must not move elements
TEXT_INPUT_WIDGETS = (tk.Entry, ttk.Entry, tk.Spinbox, tk.Listbox, tk.Text, ttk.Treeview, ttk.Notebook)


def describe(element):
    """One-line label for the element list."""
    if isinstance(element, TextElement):
        return f'Text "{element.text}"  ({element.font})  at {element.x}, {element.y}'
    width, height = element.bitmap_size()
    return f"Image {width}×{height}  at {element.x}, {element.y}"


def visible_box(element):
    """(x, y, width, height) of an element's lit pixels on the screen, or None if it is empty."""
    bitmap = element.render()
    bounds = bitmap.ink_bounds()
    if bounds is None:
        if bitmap.width == 0 or bitmap.height == 0:
            return None
        bounds = (0, 0, bitmap.width, bitmap.height)
    left, top, width, height = bounds
    return element.x + left, element.y + top, width, height


def design_names():
    """Names of the drawings in designs.py."""
    return [
        name
        for name, value in vars(designs).items()
        if not name.startswith("_")
        and isinstance(value, list)
        and value
        and isinstance(value[0], list)
    ]


def item_label(item):
    """How a sequence item is named in the list: the scene's name, or "★ ..." for a special screen."""
    return special_label(item.special) if item.special else item.scene


def ask_to_save(kind, name):
    """Ask whether to save unsaved changes. Returns True (save), False (discard) or None (cancel)."""
    return messagebox.askyesnocancel(
        "Unsaved changes", f"The {kind} \"{name}\" has unsaved changes. Save them first?"
    )


class EditorApp:
    def __init__(self, root):
        self.root = root
        root.title("Flipdot editor")
        self.output = SignOutput()

        connection = ttk.Frame(root, padding=(10, 10, 10, 0))
        connection.pack(fill=tk.X)
        ttk.Label(connection, text="Sign serial port:").pack(side=tk.LEFT)
        self.port_var = tk.StringVar()
        # Editable, so a port that isn't detected (e.g. /dev/ttyS0) can still be typed in
        self.port_box = ttk.Combobox(
            connection, textvariable=self.port_var, width=36, postcommand=lambda: self.scan_ports(quiet=True)
        )
        self.port_box.pack(side=tk.LEFT, padx=(5, 2))
        # There's no separate "set" step: the chosen port is used from the next frame sent. Say so.
        self.port_box.bind("<<ComboboxSelected>>", lambda _event: self._confirm_port())
        self.port_box.bind("<Return>", lambda _event: self._confirm_port())
        self.port_box.bind("<FocusOut>", lambda _event: self._confirm_port(only_if_changed=True))
        self._confirmed_port = None
        ttk.Button(connection, text="Scan", width=6, command=self.scan_ports).pack(side=tk.LEFT, padx=(0, 12))
        ttk.Label(connection, text="Screen address:").pack(side=tk.LEFT)
        self.address_var = tk.StringVar(value="0x06")
        ttk.Entry(connection, textvariable=self.address_var, width=6).pack(side=tk.LEFT, padx=5)
        ttk.Label(connection, text="(standard address: 0x06)").pack(side=tk.LEFT)

        credits = ttk.Frame(connection)
        credits.pack(side=tk.RIGHT)
        ttk.Label(credits, text="Made by Carl Malmerot, Technoklubben 2026/27", foreground="#666").pack(anchor=tk.E)
        link = ttk.Label(credits, text=f"More info at {PROJECT_URL}", foreground="#1a6fb3", cursor="hand2")
        link.pack(anchor=tk.E)
        link.bind("<Button-1>", lambda _event: webbrowser.open(PROJECT_URL))

        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.scene_tab = SceneTab(self.notebook, self)
        self.sequence_tab = SequenceTab(self.notebook, self)
        self.notebook.add(self.scene_tab, text="Scene")
        self.notebook.add(self.sequence_tab, text="Sequence")

        self.status = tk.StringVar(value="Ready")
        ttk.Label(root, textvariable=self.status, padding=(10, 0, 10, 8)).pack(fill=tk.X)

        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(200, self._poll_output)
        self.scan_ports()

    def set_status(self, text):
        self.status.set(text)

    def scan_ports(self, quiet=False):
        """Fill the port dropdown with the serial ports found. Picks a USB adapter if none is chosen yet."""
        try:
            ports = list_serial_ports()
        except Exception as error:  # e.g. pySerial missing or the OS refusing to list ports
            self.set_status(f"Couldn't scan for serial ports: {error}")
            return
        labels = [label for _, label, _ in ports]
        self.port_box.configure(values=labels)
        usb_labels = [label for _, label, is_usb in ports if is_usb]
        if usb_labels and not self.port_var.get().strip():
            self.port_var.set(usb_labels[0])
        if not quiet:
            chosen = port_from_label(self.port_var.get())
            self._confirmed_port = chosen
            if ports and chosen:
                self.set_status(f"Found {len(ports)} serial port(s). Using {chosen}; pick another in the list to change it.")
            elif ports:
                self.set_status(f"Found {len(ports)} serial port(s). Pick the sign's port in the list.")
            else:
                self.set_status("No serial ports found. Is the USB adapter plugged in?")

    def _confirm_port(self, only_if_changed=False):
        port = port_from_label(self.port_var.get())
        if only_if_changed and port == self._confirmed_port:
            return
        self._confirmed_port = port
        if port:
            self.set_status(f"Sign port set to {port}. Frames will be sent there.")
        else:
            self.set_status("No sign port chosen. Pick one in the list at the top.")

    def send_frame(self, frame):
        """Send a frame to the sign in the background. Returns False if the settings are invalid."""
        port = port_from_label(self.port_var.get())
        if not port:
            self.set_status("Choose the sign's serial port at the top (press Scan to look for ports).")
            return False
        try:
            address = int(self.address_var.get().strip(), 0)
            if not 0 <= address <= 0xFF:
                raise ValueError
        except ValueError:
            self.set_status("The address must be a number from 0 to 255, e.g. 6 or 0x06.")
            return False
        self.output.send(frame, port, address)
        return True

    def _poll_output(self):
        while not self.output.messages.empty():
            _, text = self.output.messages.get_nowait()
            self.set_status(text)
        self.root.after(200, self._poll_output)

    def close(self):
        if self.scene_tab.confirm_discard() and self.sequence_tab.confirm_discard():
            self.sequence_tab.stop()
            self.root.destroy()


class SceneTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=10)
        self.app = app
        self.scene = Scene(WIDTH, HEIGHT, name="Untitled")
        self.selected = None
        self.dirty = False
        self.saved_name = None  # Name the scene had when last loaded or saved
        self._syncing = False   # True while filling in widgets from code, so their traces don't fire edits

        # --- Name, new, open, save
        top = ttk.Frame(self)
        top.pack(fill=tk.X)
        ttk.Label(top, text="Scene name:").pack(side=tk.LEFT)
        self.name_var = tk.StringVar(value=self.scene.name)
        self.name_var.trace_add("write", self._on_name_changed)
        ttk.Entry(top, textvariable=self.name_var, width=24).pack(side=tk.LEFT, padx=5)
        ttk.Button(top, text="Save", command=self.save).pack(side=tk.LEFT)
        ttk.Button(top, text="New", command=self.new).pack(side=tk.LEFT, padx=(5, 20))
        self.open_var = tk.StringVar()
        self.open_box = ttk.Combobox(top, textvariable=self.open_var, state="readonly", width=24)
        self.open_box.configure(
            postcommand=lambda: self.open_box.configure(values=[name for name, _ in list_scenes()])
        )
        ttk.Label(top, text="Saved scenes:").pack(side=tk.LEFT)
        self.open_box.pack(side=tk.LEFT)
        ttk.Button(top, text="Open", command=self.open).pack(side=tk.LEFT, padx=5)

        # --- Screen preview
        self.canvas = PixelCanvas(self, WIDTH, HEIGHT, PIXEL_SIZE, takefocus=True)
        self.canvas.pack(pady=10)
        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<B1-Motion>", self._on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", lambda _event: setattr(self, "_drag_from", None))
        self._drag_from = None  # Screen pixel under the mouse while dragging an element, else None

        bottom = ttk.Frame(self)
        bottom.pack(fill=tk.BOTH, expand=True)

        # --- Element list and add/delete buttons
        elements = ttk.LabelFrame(bottom, text="Elements", padding=8)
        elements.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.element_list = tk.Listbox(elements, height=8, exportselection=False, activestyle="none")
        self.element_list.pack(fill=tk.BOTH, expand=True)
        self.element_list.bind("<<ListboxSelect>>", self._on_list_select)

        add_row = ttk.Frame(elements)
        add_row.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(add_row, text="Add text", command=self.add_text).pack(side=tk.LEFT)
        ttk.Button(add_row, text="Add image…", command=self.add_image).pack(side=tk.LEFT, padx=5)
        self.design_var = tk.StringVar()
        names = design_names()
        if names:
            self.design_var.set(names[0])
        ttk.Combobox(add_row, textvariable=self.design_var, values=names, state="readonly", width=12).pack(
            side=tk.LEFT, padx=(10, 0)
        )
        ttk.Button(add_row, text="Add drawing", command=self.add_design).pack(side=tk.LEFT, padx=5)
        ttk.Button(add_row, text="Delete", command=self.delete_selected).pack(side=tk.RIGHT)

        # --- Selected element: position and text settings
        props = ttk.LabelFrame(bottom, text="Selected element", padding=8)
        props.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 0))
        self.position_label = ttk.Label(props, text="Nothing selected")
        self.position_label.grid(row=0, column=0, columnspan=4, sticky=tk.W)

        arrows = ttk.Frame(props)
        arrows.grid(row=1, column=0, columnspan=4, sticky=tk.W, pady=5)
        self.move_buttons = [
            ttk.Button(arrows, text="◀", width=3, command=lambda: self.move(-1, 0)),
            ttk.Button(arrows, text="▲", width=3, command=lambda: self.move(0, -1)),
            ttk.Button(arrows, text="▼", width=3, command=lambda: self.move(0, 1)),
            ttk.Button(arrows, text="▶", width=3, command=lambda: self.move(1, 0)),
            ttk.Button(arrows, text="Center", command=lambda: self.center(True, True)),
            ttk.Button(arrows, text="Center ↔", command=lambda: self.center(True, False)),
            ttk.Button(arrows, text="Center ↕", command=lambda: self.center(False, True)),
        ]
        for button in self.move_buttons:
            button.pack(side=tk.LEFT, padx=1)

        self.text_frame = ttk.Frame(props)
        self.text_frame.grid(row=2, column=0, columnspan=4, sticky=tk.W)
        self.text_var = tk.StringVar()
        self.font_var = tk.StringVar()
        self.size_var = tk.StringVar()
        ttk.Label(self.text_frame, text="Text:").grid(row=0, column=0, sticky=tk.W)
        self.text_entry = ttk.Entry(self.text_frame, textvariable=self.text_var, width=30)
        self.text_entry.grid(row=0, column=1, columnspan=3, sticky=tk.W, pady=2)
        ttk.Label(self.text_frame, text="Font:").grid(row=1, column=0, sticky=tk.W)
        ttk.Combobox(
            self.text_frame, textvariable=self.font_var, values=list_fonts(), state="readonly", width=20
        ).grid(row=1, column=1, sticky=tk.W, pady=2)
        ttk.Label(self.text_frame, text="Height (px):").grid(row=1, column=2, sticky=tk.W, padx=(10, 2))
        ttk.Spinbox(self.text_frame, textvariable=self.size_var, from_=1, to=64, width=5).grid(
            row=1, column=3, sticky=tk.W
        )
        ttk.Label(self.text_frame, text="Leave height empty to use the font's own size.").grid(
            row=2, column=0, columnspan=4, sticky=tk.W
        )
        for variable in (self.text_var, self.font_var, self.size_var):
            variable.trace_add("write", self._on_text_settings)

        ttk.Label(
            props,
            text="Click the screen, then use the arrow keys to move (Shift: 5 px).",
            foreground="#666",
        ).grid(row=3, column=0, columnspan=4, sticky=tk.W, pady=(8, 0))
        ttk.Button(props, text="Send scene to sign", command=self.send_to_sign).grid(
            row=4, column=0, columnspan=4, sticky=tk.W, pady=(8, 0)
        )

        root = self.winfo_toplevel()
        for key, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, -1), ("Down", 0, 1)):
            root.bind_all(f"<KeyPress-{key}>", lambda event, dx=dx, dy=dy: self._on_arrow(event, dx, dy))
            root.bind_all(
                f"<Shift-KeyPress-{key}>", lambda event, dx=dx, dy=dy: self._on_arrow(event, dx * 5, dy * 5)
            )

        self.select(None)

    # --- Drawing the preview and lists

    def refresh(self):
        try:
            frame = self.scene.render()
        except (OSError, ValueError) as error:
            self.app.set_status(f"Can't draw the scene: {error}")
            return
        self.canvas.set_frame(frame)
        self.canvas.set_selection(visible_box(self.selected) if self.selected else None)

        self.element_list.delete(0, tk.END)
        for element in self.scene.elements:
            self.element_list.insert(tk.END, describe(element))
        if self.selected is not None:
            index = self.scene.elements.index(self.selected)
            self.element_list.selection_set(index)
            self.element_list.see(index)
            self.position_label.configure(text=f"Position: x = {self.selected.x}, y = {self.selected.y}")
        else:
            self.position_label.configure(text="Nothing selected")

    def changed(self):
        self.dirty = True
        self.refresh()

    def select(self, element):
        self.selected = element
        state = tk.NORMAL if element is not None else tk.DISABLED
        for button in self.move_buttons:
            button.configure(state=state)

        if isinstance(element, TextElement):
            self._syncing = True
            self.text_var.set(element.text)
            self.font_var.set(element.font)
            self.size_var.set("" if element.size is None else str(element.size))
            self._syncing = False
            self.text_frame.grid()
        else:
            self.text_frame.grid_remove()
        self.refresh()

    # --- Events

    def _on_list_select(self, _event):
        selection = self.element_list.curselection()
        if selection:
            self.select(self.scene.elements[selection[0]])
            self.canvas.focus_set()  # So the arrow keys move the element, not the list selection

    def _on_canvas_click(self, event):
        self.canvas.focus_set()
        x, y = self.canvas.pixel_at(event.x, event.y)
        for element in reversed(self.scene.elements):  # Topmost first
            box = visible_box(element)
            if box and box[0] <= x < box[0] + box[2] and box[1] <= y < box[1] + box[3]:
                self.select(element)
                self._drag_from = (x, y)  # Holding the button down and moving drags it
                return
        self._drag_from = None
        self.select(None)

    def _on_canvas_drag(self, event):
        if self._drag_from is None or self.selected is None:
            return
        x, y = self.canvas.pixel_at(event.x, event.y)
        dx, dy = x - self._drag_from[0], y - self._drag_from[1]
        if dx or dy:  # Only redraw when the mouse has reached another sign pixel
            self._drag_from = (x, y)
            self.move(dx, dy)

    def _on_arrow(self, event, dx, dy):
        if self.app.notebook.select() != str(self) or self.selected is None:
            return
        # Widgets Tk didn't create through tkinter (like dropdown lists) arrive as strings
        if isinstance(event.widget, str) or isinstance(event.widget, TEXT_INPUT_WIDGETS):
            return
        self.move(dx, dy)
        return "break"

    def _on_text_settings(self, *_):
        if self._syncing or not isinstance(self.selected, TextElement):
            return
        element = self.selected
        size_text = self.size_var.get().strip()
        if size_text:
            try:
                size = int(size_text)
            except ValueError:
                return  # Still typing; keep the previous size
            if size <= 0:
                return
        else:
            size = None
        element.text = self.text_var.get()
        element.font = self.font_var.get() or element.font
        element.size = size
        self.changed()

    def _on_name_changed(self, *_):
        if not self._syncing:
            self.dirty = True

    # --- Element actions

    def add_text(self):
        fonts = list_fonts()
        font = "7x14" if "7x14" in fonts else (fonts[0] if fonts else "7x14")
        element = self.scene.add(TextElement(text="TEXT", font=font))
        self.dirty = True
        self.select(element)
        self.text_entry.focus_set()
        self.text_entry.select_range(0, tk.END)

    def add_image(self):
        path = filedialog.askopenfilename(
            title="Choose an image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.gif"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            bitmap = Bitmap.from_png(path)
            if bitmap.width > WIDTH or bitmap.height > HEIGHT:
                scale = min(WIDTH / bitmap.width, HEIGHT / bitmap.height)
                size = (max(1, round(bitmap.width * scale)), max(1, round(bitmap.height * scale)))
                bitmap = Bitmap.from_png(path, size=size)
                self.app.set_status(f"The image was scaled down to {size[0]}×{size[1]} to fit the screen.")
        except OSError as error:
            messagebox.showerror("Can't open image", str(error))
            return
        self._add_element(BitmapElement(bitmap=bitmap))

    def add_design(self):
        name = self.design_var.get()
        if name:
            self._add_element(BitmapElement(bitmap=Bitmap.from_rows(getattr(designs, name))))

    def _add_element(self, element):
        self.scene.add(element)
        self.dirty = True
        self.select(element)
        self.canvas.focus_set()

    def delete_selected(self):
        if self.selected is not None:
            self.scene.remove(self.selected)
            self.dirty = True
            self.select(None)

    def move(self, dx, dy):
        if self.selected is not None:
            self.scene.move(self.selected, dx, dy)
            self.changed()

    def center(self, horizontal, vertical):
        if self.selected is not None:
            self.scene.center(self.selected, horizontal, vertical)
            self.changed()

    def send_to_sign(self):
        try:
            frame = self.scene.render()
        except (OSError, ValueError) as error:
            self.app.set_status(f"Can't draw the scene: {error}")
            return
        if self.app.send_frame(frame):
            self.app.set_status("Sending scene to the sign…")

    # --- Scene files

    def _set_scene(self, scene):
        self.scene = scene
        self._syncing = True
        self.name_var.set(scene.name)
        self._syncing = False
        self.saved_name = scene.name
        self.dirty = False
        self.select(None)

    def new(self):
        if self.confirm_discard():
            self._set_scene(Scene(WIDTH, HEIGHT, name="Untitled"))
            self.saved_name = None

    def open(self):
        name = self.open_var.get()
        if not name or not self.confirm_discard():
            return
        path = find_scene(name)
        try:
            if path is None:
                raise FileNotFoundError(f"No saved scene named {name!r}.")
            scene = Scene.load(path)
        except (OSError, ValueError) as error:
            messagebox.showerror("Can't open scene", str(error))
            return
        self._set_scene(scene)
        self.app.set_status(f"Opened scene \"{scene.name}\".")

    def save(self):
        """Save the scene under the name in the name box. Returns True if it was saved."""
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror("No name", "Give the scene a name before saving it.")
            return False
        target = SCENES_DIR / (filename_for(name) + ".json")
        same_scene = self.saved_name is not None and filename_for(self.saved_name) == filename_for(name)
        if target.exists() and not same_scene:
            if not messagebox.askyesno("Replace scene?", f"A saved scene already uses the file {target.name}. Replace it?"):
                return False
        self.scene.name = name
        try:
            path = self.scene.save(target)
        except OSError as error:
            messagebox.showerror("Can't save scene", str(error))
            return False
        self.saved_name = name
        self.dirty = False
        self.app.set_status(f"Saved scene \"{name}\" to {path.name}.")
        return True

    def confirm_discard(self):
        """True if it's fine to replace the current scene (it was saved, or the user agreed)."""
        if not self.dirty:
            return True
        answer = ask_to_save("scene", self.name_var.get().strip() or "Untitled")
        if answer is None:
            return False
        return self.save() if answer else True


class SequenceTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=10)
        self.app = app
        self.sequence = Sequence(name="Untitled")
        self.dirty = False
        self.saved_name = None
        self._syncing = False

        self.running = False
        self.index = 0
        self.next_at = 0.0
        self.redraw_at = math.inf  # When to redraw the special screen being shown
        self.showing_nothing = False  # True while no item has anything to show
        self.frame = None  # The frame last shown
        self._after_id = None

        # --- Name, new, open, save
        top = ttk.Frame(self)
        top.pack(fill=tk.X)
        ttk.Label(top, text="Sequence name:").pack(side=tk.LEFT)
        self.name_var = tk.StringVar(value=self.sequence.name)
        self.name_var.trace_add("write", self._on_name_changed)
        ttk.Entry(top, textvariable=self.name_var, width=24).pack(side=tk.LEFT, padx=5)
        ttk.Button(top, text="Save", command=self.save).pack(side=tk.LEFT)
        ttk.Button(top, text="New", command=self.new).pack(side=tk.LEFT, padx=(5, 20))
        self.open_var = tk.StringVar()
        self.open_box = ttk.Combobox(top, textvariable=self.open_var, state="readonly", width=24)
        self.open_box.configure(
            postcommand=lambda: self.open_box.configure(values=[name for name, _ in list_sequences()])
        )
        self.open_box.pack(side=tk.LEFT)
        ttk.Button(top, text="Open", command=self.open).pack(side=tk.LEFT, padx=5)

        # --- The list of scenes in the sequence
        middle = ttk.Frame(self)
        middle.pack(fill=tk.BOTH, expand=True, pady=10)
        self.tree = ttk.Treeview(middle, columns=("scene", "seconds"), show="headings", height=8, selectmode="browse")
        self.tree.heading("scene", text="Scene")
        self.tree.heading("seconds", text="Seconds")
        self.tree.column("scene", width=300)
        self.tree.column("seconds", width=80, anchor=tk.CENTER)
        self.tree.tag_configure("playing", background="#f2c84b")
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        side = ttk.Frame(middle)
        side.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 0))
        ttk.Button(side, text="Move up", command=lambda: self.move_selected(-1)).pack(fill=tk.X)
        ttk.Button(side, text="Move down", command=lambda: self.move_selected(1)).pack(fill=tk.X, pady=5)
        ttk.Button(side, text="Remove", command=self.remove_selected).pack(fill=tk.X)
        ttk.Label(side, text="Seconds for selected:").pack(anchor=tk.W, pady=(15, 0))
        self.edit_seconds_var = tk.StringVar()
        self.edit_seconds_var.trace_add("write", self._on_edit_seconds)
        self.edit_seconds = ttk.Spinbox(
            side, textvariable=self.edit_seconds_var, from_=MIN_SECONDS, to=MAX_SECONDS, width=8
        )
        self.edit_seconds.pack(anchor=tk.W)
        self.edit_seconds.bind("<FocusOut>", lambda _event: self._sync_edit_seconds())

        # --- Adding scenes
        add_row = ttk.Frame(self)
        add_row.pack(fill=tk.X)
        ttk.Label(add_row, text="Add scene:").pack(side=tk.LEFT)
        self.add_scene_var = tk.StringVar()
        self.add_scene_box = ttk.Combobox(add_row, textvariable=self.add_scene_var, state="readonly", width=24)
        self.add_scene_box.configure(
            postcommand=lambda: self.add_scene_box.configure(
                values=[name for name, _ in list_scenes()] + special_labels()
            )
        )
        self.add_scene_box.pack(side=tk.LEFT, padx=5)
        ttk.Label(add_row, text="(★: special screen) ").pack(side=tk.LEFT)
        ttk.Label(add_row, text="for").pack(side=tk.LEFT)
        self.add_seconds_var = tk.StringVar(value=str(DEFAULT_SECONDS))
        ttk.Spinbox(add_row, textvariable=self.add_seconds_var, from_=MIN_SECONDS, to=MAX_SECONDS, width=8).pack(
            side=tk.LEFT, padx=5
        )
        ttk.Label(add_row, text=f"seconds (minimum {MIN_SECONDS})").pack(side=tk.LEFT)
        ttk.Button(add_row, text="Add", command=self.add_item).pack(side=tk.LEFT, padx=10)

        # --- Running
        run_row = ttk.Frame(self)
        run_row.pack(fill=tk.X, pady=(15, 5))
        self.run_button = ttk.Button(run_row, text="▶ Run sequence", command=self.toggle_run)
        self.run_button.pack(side=tk.LEFT)
        self.send_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(run_row, text="Send to sign", variable=self.send_var).pack(side=tk.LEFT, padx=10)
        self.run_status = ttk.Label(run_row, text="Not running")
        self.run_status.pack(side=tk.LEFT, padx=10)

        self.canvas = PixelCanvas(self, WIDTH, HEIGHT, PIXEL_SIZE)
        self.canvas.pack(pady=5)

    # --- The list

    def refresh(self):
        selected = self._selected_index()
        self.tree.delete(*self.tree.get_children())
        for index, item in enumerate(self.sequence.items):
            self.tree.insert("", tk.END, iid=str(index), values=(item_label(item), item.seconds))
            if item.special:
                get_special_screen(item.special)  # Starts its data fetching now, so it's ready when Run is pressed
        if selected is not None and selected < len(self.sequence.items):
            self.tree.selection_set(str(selected))
        self._mark_playing()

    def _mark_playing(self):
        """Highlight the row being shown, without rebuilding the list (which would disturb editing)."""
        for row in self.tree.get_children():
            playing = self.running and not self.showing_nothing and row == str(self.index)
            self.tree.item(row, tags=("playing",) if playing else ())

    def changed(self):
        self.dirty = True
        self.refresh()

    def _selected_index(self):
        selection = self.tree.selection()
        return int(selection[0]) if selection else None

    def _on_tree_select(self, _event):
        self._sync_edit_seconds()

    def _sync_edit_seconds(self):
        """Show the selected item's time in the spinbox (also resets anything invalid typed there)."""
        index = self._selected_index()
        self._syncing = True
        self.edit_seconds_var.set("" if index is None else str(self.sequence.items[index].seconds))
        self._syncing = False

    def _on_edit_seconds(self, *_):
        index = self._selected_index()
        if self._syncing or index is None:
            return
        try:
            seconds = int(self.edit_seconds_var.get())
        except ValueError:
            return
        if not MIN_SECONDS <= seconds <= MAX_SECONDS:
            self.app.set_status(f"Each scene must be shown for at least {MIN_SECONDS} seconds.")
            return
        if self.sequence.items[index].seconds != seconds:
            self.sequence.items[index].seconds = seconds
            self.changed()

    def add_item(self):
        name = self.add_scene_var.get()
        if not name:
            self.app.set_status("Choose a saved scene to add.")
            return
        try:
            seconds = int(self.add_seconds_var.get())
        except ValueError:
            seconds = 0
        if not MIN_SECONDS <= seconds <= MAX_SECONDS:
            messagebox.showerror("Too short", f"Each scene must be shown for at least {MIN_SECONDS} seconds.")
            return
        special = key_for_label(name)
        if special:
            self.sequence.items.append(SequenceItem(special=special, seconds=seconds))
        else:
            self.sequence.items.append(SequenceItem(scene=name, seconds=seconds))
        self.changed()
        self.tree.selection_set(str(len(self.sequence.items) - 1))

    def remove_selected(self):
        index = self._selected_index()
        if index is not None:
            del self.sequence.items[index]
            self.tree.selection_set(())
            self.changed()
            self._sync_edit_seconds()

    def move_selected(self, step):
        index = self._selected_index()
        if index is None:
            return
        target = index + step
        items = self.sequence.items
        if 0 <= target < len(items):
            items[index], items[target] = items[target], items[index]
            self.changed()
            self.tree.selection_set(str(target))

    # --- Running

    def toggle_run(self):
        if self.running:
            self.stop()
        else:
            self.start()

    def start(self):
        items = self.sequence.items
        if not items:
            messagebox.showinfo("Empty sequence", "Add at least one scene first.")
            return
        # Looking up special screens also starts their data fetching, so it's ready soon after Run
        missing = sorted({
            item_label(item) for item in items
            if (get_special_screen(item.special) is None if item.special else find_scene(item.scene) is None)
        })
        if missing:
            messagebox.showerror("Missing scenes", "These scenes aren't saved:\n" + "\n".join(missing))
            return
        self.running = True
        self.index = 0
        self.frame = None
        self.run_button.configure(text="■ Stop")
        self._show_current()
        self._tick()

    def stop(self):
        self.running = False
        if self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None
        self.run_button.configure(text="▶ Run sequence")
        self.run_status.configure(text="Not running")
        self._mark_playing()

    def _render_item(self, item):
        """The frame for an item, or None for a special screen with nothing to show right now.

        Scenes are re-read from disk, so saved edits show up while running.
        Raises OSError or ValueError if a scene can't be loaded.
        """
        if item.special:
            screen = get_special_screen(item.special)
            if screen is None:
                raise ValueError("there's no special screen by that name")
            return screen.render() if screen.has_content() else None
        path = find_scene(item.scene)
        if path is None:
            raise FileNotFoundError("it isn't saved")
        return Scene.load(path).render()

    def _put_frame(self, frame, force=False):
        """Show a frame in the preview and on the sign. Unless forced, only if it changed, to spare the dots."""
        if not force and frame == self.frame:
            return
        self.frame = frame
        self.canvas.set_frame(frame)
        if self.send_var.get():
            self.app.send_frame(frame)

    def _show_current(self):
        """Show the item at self.index, or the first one after it that has something to show."""
        items = self.sequence.items
        if not items:
            self.stop()
            return
        for _ in range(len(items)):
            self.index %= len(items)
            item = items[self.index]
            try:
                frame = self._render_item(item)
            except (OSError, ValueError) as error:
                self.app.set_status(f"Skipping \"{item_label(item)}\": {error}")
                frame = None
            if frame is not None:
                self._put_frame(frame, force=True)
                now = time.monotonic()
                self.next_at = now + item.seconds
                self.redraw_at = now + get_special_screen(item.special).refresh_seconds if item.special else math.inf
                self.showing_nothing = False
                self._mark_playing()
                return
            self.index += 1
        # Nothing has anything to show, e.g. a sequence of only departures at night:
        # blank the sign and look again soon
        self.index %= len(items)
        self._put_frame(Bitmap(WIDTH, HEIGHT))
        self.showing_nothing = True
        self.next_at = time.monotonic() + NOTHING_RETRY_SECONDS
        self.redraw_at = math.inf
        self._mark_playing()

    def _redraw_special(self):
        """Redraw the special screen being shown, or move on if it has run out of things to show."""
        item = self.sequence.items[self.index]
        screen = get_special_screen(item.special) if item.special else None
        if screen is None:  # The list was changed while running
            self.redraw_at = math.inf
            return
        if not screen.has_content():
            self.index += 1
            self._show_current()
            return
        self._put_frame(screen.render())
        self.redraw_at = time.monotonic() + screen.refresh_seconds

    def _tick(self):
        if not self.running:
            return
        items = self.sequence.items
        if not items:
            self.stop()
            return
        self.index %= len(items)  # In case scenes were removed while running
        now = time.monotonic()
        if now >= self.next_at:
            if not self.showing_nothing:
                self.index += 1
            self._show_current()
        elif now >= self.redraw_at:
            self._redraw_special()
        if self.running:
            items = self.sequence.items
            remaining = max(0, round(self.next_at - time.monotonic()))
            if self.showing_nothing:
                text = f"Nothing to show right now, looking again in {remaining} s"
            else:
                text = f"Showing {self.index + 1} of {len(items)}: \"{item_label(items[self.index])}\", next in {remaining} s"
            self.run_status.configure(text=text)
            self._after_id = self.after(200, self._tick)

    # --- Sequence files

    def _set_sequence(self, sequence):
        self.stop()
        self.sequence = sequence
        self._syncing = True
        self.name_var.set(sequence.name)
        self._syncing = False
        self.saved_name = sequence.name
        self.dirty = False
        self.tree.selection_set(())
        self.refresh()
        self._sync_edit_seconds()

    def _on_name_changed(self, *_):
        if not self._syncing:
            self.dirty = True

    def new(self):
        if self.confirm_discard():
            self._set_sequence(Sequence(name="Untitled"))
            self.saved_name = None

    def open(self):
        name = self.open_var.get()
        if not name or not self.confirm_discard():
            return
        path = find_sequence(name)
        try:
            if path is None:
                raise FileNotFoundError(f"No saved sequence named {name!r}.")
            sequence = Sequence.load(path)
        except (OSError, ValueError) as error:
            messagebox.showerror("Can't open sequence", str(error))
            return
        self._set_sequence(sequence)
        self.app.set_status(f"Opened sequence \"{sequence.name}\".")

    def save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror("No name", "Give the sequence a name before saving it.")
            return False
        target = default_path(name)
        same = self.saved_name is not None and filename_for(self.saved_name) == filename_for(name)
        if target.exists() and not same:
            if not messagebox.askyesno("Replace sequence?", f"A saved sequence already uses the file {target.name}. Replace it?"):
                return False
        self.sequence.name = name
        try:
            path = self.sequence.save(target)
        except OSError as error:
            messagebox.showerror("Can't save sequence", str(error))
            return False
        self.saved_name = name
        self.dirty = False
        self.app.set_status(f"Saved sequence \"{name}\" to {path.name}.")
        return True

    def confirm_discard(self):
        if not self.dirty:
            return True
        answer = ask_to_save("sequence", self.name_var.get().strip() or "Untitled")
        if answer is None:
            return False
        return self.save() if answer else True


def main():
    root = tk.Tk()
    EditorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
