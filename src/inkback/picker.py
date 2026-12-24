"""Nothing was copied, so show the pictures you probably mean: the newest screenshots, and the simulator if one is running."""
import os, subprocess, sys, time

from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError

from .editor import BACK
from .review import font

KINDS = (".png", ".jpg", ".jpeg", ".webp")
MOST = 24
INK, SOFT, DIM, PICKED = (238, 238, 238), (178, 178, 178), (124, 124, 124), (51, 140, 237)


def folders():
    """Where screenshots go on this Mac, then the desktop and downloads."""
    out = []
    if sys.platform == "darwin":
        r = subprocess.run(["defaults", "read", "com.apple.screencapture", "location"], capture_output=True, text=True)
        out.append(os.path.expanduser(r.stdout.strip()) if r.returncode == 0 else "")
    out += [os.path.expanduser(p) for p in ("~/Desktop", "~/Pictures/Screenshots", "~/Downloads")]
    return list(dict.fromkeys(os.path.realpath(p) for p in out if p))


def newest(places, most=MOST):
    """The newest pictures in some folders. A folder that can't be read is skipped."""
    found = {}
    for place in places:
        try:
            with os.scandir(place) as entries:
                for e in entries:
                    if e.name.lower().endswith(KINDS) and not e.name.startswith(".") and e.is_file():
                        found[e.path] = e.stat().st_mtime
        except OSError:
            continue
    return sorted(found, key=found.get, reverse=True)[:most]


def ago(seconds):
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            n = int(seconds // size)
            return f"{n} {name}{'s' * (n != 1)} ago"
    return "just now"


class Picker:
    """A grid of pictures. It has the editor's methods, so the same screen can show it."""
    typing = None

    def __init__(self, paths, look=lambda: [], now=None):
        self.paths, self.look, self.now = list(paths), look, now or time.time()
        self.at, self.picked, self.top, self.done = 0, [], 0, None
        self.area, self.unit, self.small = (1, 1), 1.0, {}

    def resize(self, w, h, unit=None):
        self.area, self.unit = (max(1, w), max(1, h)), unit or self.unit
        self.small = {}
        self.follow()

    # ---- where things are

    @property
    def grid(self):
        """(columns, rows on screen, width and height of a place)."""
        w, h = self.area
        cols = max(1, min(4, int(w // (230 * self.unit))))
        if len(self.paths) <= 2:
            cols = max(1, len(self.paths))
        wide = w / cols
        tall = min(wide * 0.78, h)
        return cols, max(1, int(h // tall)), wide, tall

    def box(self, i):
        cols, _, wide, tall = self.grid
        return i % cols * wide, (i // cols - self.top) * tall, wide, tall

    def follow(self):
        cols, rows, *_ = self.grid
        row = self.at // cols
        self.top = min(max(self.top, row - rows + 1), row)

    # ---- acting

    def press(self, x, y, button=0):
        for i in range(len(self.paths)):
            a, b, w, h = self.box(i)
            if a <= x < a + w and b <= y < b + h:
                self.at = i
                self.toggle() if button or self.picked else self.key("enter")
                return

    def move(self, x, y):
        pass

    release = move

    def wheel(self, x, y, up):
        cols, rows, *_ = self.grid
        last = max(0, -(-len(self.paths) // cols) - rows)
        self.top = min(last, max(0, self.top + (-1 if up else 1)))

    def toggle(self):
        if self.paths:
            p = self.paths[self.at]
            self.picked.remove(p) if p in self.picked else self.picked.append(p)

    def key(self, k):
        cols = self.grid[0]
        if k in ("quit", "escape"):
            self.done = []
        elif not self.paths:
            return
        elif k == "enter":
            self.done = self.picked or [self.paths[self.at]]
        elif k in ("left", "right", "up", "down", "tab"):
            to = self.at + {"left": -1, "right": 1, "tab": 1, "up": -cols, "down": cols}[k]
            if 0 <= to < len(self.paths):
                self.at = to
                self.follow()

    def text(self, t):
        for c in t:
            if c == "q":
                self.done = []
            elif c in " x":
                self.toggle()
            elif c == "r":
                got = self.look()
                if len(got) == 1:                               # something was copied meanwhile
                    self.done = got
                    return
                self.paths = got or self.paths
                self.at = self.top = 0
            elif c in "hjkl":
                self.key(dict(h="left", j="down", k="up", l="right")[c])

    # ---- what is on screen

    def thumbnail(self, path, w, h):
        if path not in self.small:
            try:
                with Image.open(path) as im:
                    im.draft("RGB", (w, h))
                    size = im.size
                    im = ImageOps.exif_transpose(im).convert("RGBA")
                    im.thumbnail((w, h), Image.LANCZOS, reducing_gap=2.0)
                    flat = Image.new("RGB", im.size, (255, 255, 255))
                    flat.paste(im, (0, 0), im)
                    self.small[path] = flat, size
            except (OSError, UnidentifiedImageError, ValueError):
                self.small[path] = None, None                   # not one this can read
        return self.small[path]

    def draw(self):
        im = Image.new("RGB", self.area, BACK)
        g, u = ImageDraw.Draw(im), self.unit
        cols, rows, wide, tall = self.grid
        name, note = font(round(13 * u)), font(round(12 * u))
        for i in range(self.top * cols, min(len(self.paths), (self.top + rows + 1) * cols)):
            path = self.paths[i]
            x, y, *_ = self.box(i)
            pad, foot = round(10 * u), round(40 * u)
            w, h = max(1, round(wide - 2 * pad)), max(1, round(tall - 2 * pad - foot))
            small, size = self.thumbnail(path, w, h)
            left, low = x + pad, y + pad + h
            if small:
                at = round(left), round(low - small.height)
                im.paste(small, at)
                g.rectangle((at[0] - 1, at[1] - 1, at[0] + small.width, at[1] + small.height), outline=(70, 70, 74))
                on = path in self.picked
                if on or i == self.at:
                    e = 3 * u
                    g.rounded_rectangle((at[0] - e - 1, at[1] - e - 1, at[0] + small.width + e, at[1] + small.height + e), 3 * u, outline=PICKED if on else INK, width=max(2, round(2 * u)))
            said = os.path.basename(path)
            while g.textlength(said, name) > w and len(said) > 4:
                said = said[:-2].rstrip("… ") + "…"
            g.text((left, low + 17 * u), said, INK if i == self.at else SOFT, name, anchor="ls")
            when = "now" if os.path.basename(path) == "simulator.png" else ago(self.now - os.path.getmtime(path)) if os.path.exists(path) else "gone"
            g.text((left, low + 33 * u), when + (f"   {size[0]} x {size[1]}" if size else ""), DIM, note, anchor="ls")
        return im

    def header(self):
        return [("No picture is copied. Which one do you mean?" if self.paths else "No picture is copied, and there are no recent screenshots", True)]

    def footer(self):
        n = len(self.picked)
        copy = "Or copy one (Control-Shift-Command-4 copies part of the screen) and press r."
        return copy if not n else f"{n} picked. Enter opens {'it' if n == 1 else 'them'}.", "click or Enter: mark it up   space: pick several   r: look again   q: close"
