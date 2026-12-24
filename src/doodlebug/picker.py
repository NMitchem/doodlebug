"""Nothing was copied, so show the pictures you probably mean: the newest screenshots, and the simulator if one is running."""
import os, subprocess, sys, time

from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError

from . import fonts
from .editor import BACK, BLUE, DIM, SOFT, TEXT, draw_button

KINDS = (".png", ".jpg", ".jpeg", ".webp")
MOST = 24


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
    typing, message, grain = None, "", 1.0

    def __init__(self, paths, look=lambda: [], now=None):
        self.paths, self.look, self.now = list(paths), look, now or time.time()
        self.at, self.picked, self.top, self.over, self.done = 0, [], 0, None, None
        self.area, self.unit, self.small, self.spots, self.bar = (1, 1), 1.0, {}, [], 0

    def resize(self, w, h, unit=None):
        self.area, self.unit = (max(1, w), max(1, h)), unit or self.unit
        self.small, self.bar = {}, round(min(h * 0.3, 48 * self.unit))
        self.follow()

    # ---- where things are

    @property
    def grid(self):
        """(columns, rows on screen, width and height of a place)."""
        w, h = self.area[0], self.area[1] - self.bar
        most = max(1, min(4, int(w // (230 * self.unit))))
        # As large as they can be with all of them on screen, and otherwise as many as can still be told apart.
        cols = next((c for c in range(1, most) if -(-len(self.paths) // c) * min(w / c * 0.78, h) <= h), most)
        wide = w / cols
        tall = min(wide * 0.78, h)
        return cols, max(1, int(h // tall)), wide, tall

    def box(self, i):
        cols, _, wide, tall = self.grid
        return i % cols * wide, self.bar + (i // cols - self.top) * tall, wide, tall

    def follow(self):
        cols, rows, *_ = self.grid
        row = self.at // cols
        self.top = min(max(self.top, row - rows + 1), row)

    def under(self, x, y):
        got = next(((what, value) for x0, y0, x1, y1, what, value in reversed(self.spots) if x0 <= x < x1 and y0 <= y < y1), None)
        if got or y < self.bar:
            return got
        for i in range(len(self.paths)):
            a, b, w, h = self.box(i)
            if a <= x < a + w and b <= y < b + h:
                return "open", i

    # ---- acting

    def press(self, x, y, button=0):
        what, i = self.under(x, y) or (None, None)
        if what == "do":
            {"open": lambda: self.key("enter"), "again": self.again, "close": lambda: self.key("escape")}[i]()
        elif what:
            self.at = i
            self.toggle() if what == "pick" or button or self.picked else self.key("enter")

    def move(self, x, y):
        over = self.under(x, y)
        changed, self.over = over != self.over, over
        if over and over[0] != "do":
            self.at = over[1]
        return changed

    def release(self, x, y):
        pass

    def wheel(self, x, y, up):
        cols, rows, *_ = self.grid
        last = max(0, -(-len(self.paths) // cols) - rows)
        self.top = min(last, max(0, self.top + (-1 if up else 1)))

    def toggle(self):
        if self.paths:
            p = self.paths[self.at]
            self.picked.remove(p) if p in self.picked else self.picked.append(p)

    def again(self):
        got = self.look()
        if len(got) == 1:                                       # something was copied meanwhile
            self.done = got
        else:
            self.paths, self.at, self.top, self.picked = got or self.paths, 0, 0, []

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
                self.at, self.over = to, None
                self.follow()

    def text(self, t):
        for c in t:
            if c == "q":
                self.done = []
            elif c == " ":
                self.toggle()
            elif c == "r":
                self.again()

    # ---- what is on screen

    def thumbnail(self, path, w, h):
        if path not in self.small:
            try:
                with Image.open(path) as im:
                    im.draft("RGB", (w, h))
                    im = ImageOps.exif_transpose(im).convert("RGBA")
                    im.thumbnail((w, h), Image.LANCZOS, reducing_gap=2.0)
                    flat = Image.new("RGB", im.size, (255, 255, 255))
                    flat.paste(im, (0, 0), im)
                    self.small[path] = flat
            except (OSError, UnidentifiedImageError, ValueError):
                self.small[path] = None                         # not one this can read
        return self.small[path]

    def draw(self):
        im = Image.new("RGB", self.area, BACK)
        g, u = ImageDraw.Draw(im), self.unit
        self.spots = []
        cols, rows, wide, tall = self.grid
        name, note = fonts.font(13 * u, 500), fonts.font(12 * u)
        for i in range(self.top * cols, min(len(self.paths), (self.top + rows + 1) * cols)):
            path = self.paths[i]
            x, y, *_ = self.box(i)
            pad, foot = round(12 * u), round(40 * u)
            w, h = max(1, round(wide - 2 * pad)), max(1, round(tall - 2 * pad - foot))
            small, left, low = self.thumbnail(path, w, h), x + pad, y + pad + h
            if small:
                at = round(left), round(low - small.height)
                im.paste(small, at)
                on, here, e = path in self.picked, i == self.at, 3 * u
                g.rectangle((at[0] - 1, at[1] - 1, at[0] + small.width, at[1] + small.height), outline=(70, 70, 74))
                if on or here:
                    g.rounded_rectangle((at[0] - e - 1, at[1] - e - 1, at[0] + small.width + e, at[1] + small.height + e), 3 * u, outline=BLUE if on else TEXT, width=max(2, round(2 * u)))
                    # a round box to pick several, as in a photo library
                    cx, cy, r = at[0] + small.width - 15 * u, at[1] + 15 * u, 9 * u
                    if small.width > 40 * u and small.height > 30 * u:
                        g.ellipse((cx - r, cy - r, cx + r, cy + r), fill=BLUE if on else (40, 40, 43), outline=(255, 255, 255), width=max(2, round(1.6 * u)))
                        if on:
                            g.line((cx - 4 * u, cy, cx - 1 * u, cy + 3.4 * u, cx + 4.4 * u, cy - 3.6 * u), fill=(255, 255, 255), width=max(2, round(2 * u)))
                        self.spots.append((cx - 1.6 * r, cy - 1.6 * r, cx + 1.6 * r, cy + 1.6 * r, "pick", i))
            fonts.draw(g, left, low + 17 * u, fonts.cut(os.path.basename(path), name, w), name, TEXT if i == self.at else SOFT)
            when = "on screen now" if os.path.basename(path) == "simulator.png" else ago(self.now - os.path.getmtime(path)) if os.path.exists(path) else "gone"
            fonts.draw(g, left, low + 33 * u, when, note, DIM)
        g.rectangle((0, 0, self.area[0], self.bar), fill=BACK)
        right, y, n = self.area[0] - 12 * u, (self.bar - 28 * u) / 2, len(self.picked)
        for label, what, fill in ([(f"Open {n}", "open", BLUE)] if n else []) + [("Look again", "again", None), ("Close", "close", None)]:
            right -= draw_button(self, g, right, y, label, "do", what, fill) + 8 * u
        title = "Nothing is copied. Which of these do you mean?" if self.paths else "Nothing is copied. Copy a picture, then click Look again."
        bold = fonts.font(15 * u, 600)
        fonts.draw(g, 12 * u, self.bar / 2 + 5.5 * u, fonts.cut(title, bold, right - 20 * u), bold, TEXT)
        return im

    def footer(self):
        n = len(self.picked)
        return [("click", "pick another", None), ("Enter", f"open {n}", "enter"), ("Esc", "close", "escape")] if n else \
            [("click", "open it", None)] * bool(self.paths) + [("circle", "pick several", None)] * (len(self.paths) > 1) + \
            [("scroll", "older ones", None)] * (-(-len(self.paths) // self.grid[0]) > self.grid[1]) + [("Esc", "close", "escape")]
