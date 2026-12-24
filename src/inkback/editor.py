"""What every click and key does. It never touches the terminal, so all of it can be tested."""
from PIL import Image

from .review import Mark, paint

BACK = (25, 25, 25)
TOOLS = {"b": "box", "a": "arrow", "d": "draw"}


class Editor:
    def __init__(self, review, unit=1.0):
        self.review, self.unit = review, unit
        self.i, self.tool = 0, "box"
        self.typing = None          # the mark whose note is being typed, or "overall"
        self.down = None            # where the button went down, in picture pixels
        self.live = None            # the mark being dragged out
        self.pan = None
        self.message, self.sure = "", False
        self.done = None            # "sent" or "cancelled"
        self.area = (1, 1)
        self.views, self.cache = {}, None

    # ---- where the picture sits in the pane

    def resize(self, w, h, unit=None):
        self.area, self.unit = (max(1, w), max(1, h)), unit or self.unit
        self.views, self.cache = {}, None

    @property
    def picture(self):
        return self.review.pictures[self.i]

    @property
    def view(self):
        """(scale, x, y): how big the picture is drawn and where its corner is."""
        if self.i not in self.views:
            (w, h), im = self.area, self.picture.image
            s = min(w / im.width, h / im.height, 2.0 * self.unit)
            self.views[self.i] = s, (w - im.width * s) / 2, (h - im.height * s) / 2
        return self.views[self.i]

    def place(self, s, x, y):
        out = []
        for at, room, size in zip((x, y), self.area, self.picture.image.size):
            out.append((room - size * s) / 2 if size * s <= room else min(0, max(room - size * s, at)))
        self.views[self.i] = s, *out

    def spot(self, x, y):
        """A point in the pane as a point in the picture, kept inside it."""
        s, dx, dy = self.view
        w, h = self.picture.image.size
        return min(max((x - dx) / s, 0), w - 1), min(max((y - dy) / s, 0), h - 1)

    def inside(self, x, y):
        s, dx, dy = self.view
        w, h = self.picture.image.size
        return dx <= x < dx + w * s and dy <= y < dy + h * s

    def zoom(self, x, y, by):
        s, dx, dy = self.view
        del self.views[self.i]
        least = self.view[0]                        # the size that fits
        new = min(max(s * by, least), max(8 * self.unit, least))
        self.place(new, x - (x - dx) * new / s, y - (y - dy) * new / s)

    # ---- mouse, in pane pixels

    def press(self, x, y, button=0):
        self.message, self.sure = "", False
        if button in (1, 2):
            self.pan = x, y
            return
        self.typing = None
        hit = self.badge_at(x, y)
        if hit:
            self.typing = hit
        elif self.inside(x, y):
            self.down = x, y
            self.live = Mark(self.tool, self.i, [self.spot(x, y)])

    def move(self, x, y):
        if self.pan:
            s, dx, dy = self.view
            self.place(s, dx + x - self.pan[0], dy + y - self.pan[1])
            self.pan = x, y
        elif self.live:
            p = self.spot(x, y)
            if self.live.kind == "draw":
                self.live.points.append(p)
            else:
                self.live.points[1:] = [p]

    def release(self, x, y):
        self.pan = None
        if not self.live:
            return
        self.move(x, y)
        m, self.live = self.live, None
        s = self.view[0]
        reach = max(abs(a - b) * s for p in m.points for a, b in zip(p, m.points[0]))
        if reach < 6 * self.unit:                   # it hardly moved, so it was a click
            m.kind, m.points = "pin", m.points[:1]
        self.review.marks.append(m)
        self.typing = m

    def wheel(self, x, y, up):
        self.zoom(x, y, 1.15 if up else 1 / 1.15)

    def badge_at(self, x, y):
        s, dx, dy = self.view
        for _, m in reversed(self.review.on(self.i)):
            px, py = m.points[0] if m.kind != "box" else (min(p[0] for p in m.points), min(p[1] for p in m.points))
            if (px * s + dx - x) ** 2 + (py * s + dy - y) ** 2 <= (14 * self.unit) ** 2:
                return m

    # ---- keys

    @property
    def note(self):
        return self.review.overall if self.typing == "overall" else self.typing.note if self.typing else ""

    @note.setter
    def note(self, text):
        if self.typing == "overall":
            self.review.overall = text
        else:
            self.typing.note = text

    def text(self, t):
        while t and not self.typing and not self.done:
            self.command(t[0])
            t = t[1:]
        if self.typing:
            self.note += " ".join(t.splitlines()) if "\n" in t or "\r" in t else t

    def key(self, k):
        """enter, escape, backspace, tab, left, right, undo, clear, word or quit"""
        if k == "quit":
            self.done = "cancelled"
        elif k == "undo":
            self.undo()
        elif self.typing:
            if k in ("enter", "tab"):
                self.typing = None
            elif k == "escape":
                if not self.note and self.typing != "overall" and self.typing is self.review.marks[-1]:
                    self.undo()
                self.typing = None
            elif k == "backspace":
                self.note = self.note[:-1]
            elif k == "clear":
                self.note = ""
            elif k == "word":
                self.note = self.note.rstrip().rpartition(" ")[0]
        elif k == "enter":
            self.done = "sent"
        elif k in ("right", "tab", "left"):
            self.i = (self.i + (-1 if k == "left" else 1)) % len(self.review.pictures)
        elif k == "escape":
            self.command("q")

    def command(self, c):
        sure, self.message, self.sure = self.sure, "", False
        if c in TOOLS:
            self.tool = TOOLS[c]
        elif c == "g":
            self.typing = "overall"
        elif c == "u":
            self.undo()
        elif c == "0":
            self.views.pop(self.i, None)
        elif c == "p" and len(self.review.pictures) > 1:
            self.picture.picked = not self.picture.picked
        elif c.isdigit() and 1 <= int(c) <= len(self.review.pictures):
            self.i = int(c) - 1
        elif c == "q":
            n = len(self.review.marks)
            if sure or not (n or self.review.overall):
                self.done = "cancelled"
            else:
                self.sure, self.message = True, f"Press q again to throw away {f'{n} mark' + 's' * (n != 1) if n else 'your comment'}, or Enter to send."

    def undo(self):
        self.live = self.typing = None
        if self.review.marks:
            self.i = self.review.marks.pop().picture

    # ---- what is on screen

    def draw(self):
        """The picture area, as an RGB image."""
        s, dx, dy = self.view
        (w, h), im = self.area, self.picture.image
        key = self.i, s, dx, dy, w, h
        if not self.cache or self.cache[0] != key:
            base = Image.new("RGB", (w, h), BACK)
            x0, y0, x1, y1 = max(0, round(dx)), max(0, round(dy)), min(w, round(dx + im.width * s)), min(h, round(dy + im.height * s))
            if x1 > x0 and y1 > y0:
                box = [min(max(v, 0), m) for v, m in (((x0 - dx) / s, im.width), ((y0 - dy) / s, im.height), ((x1 - dx) / s, im.width), ((y1 - dy) / s, im.height))]
                how = Image.NEAREST if s > 3 * self.unit else Image.LANCZOS
                base.paste(im.resize((x1 - x0, y1 - y0), how, box=box, reducing_gap=2.0 if s < 1 else None), (x0, y0))
            self.cache = key, base
        marks = self.review.on(self.i) + ([(len(self.review.marks) + 1, self.live)] if self.live and len(self.live.points) > 1 else [])
        return paint(self.cache[1].copy(), marks, s, dx, dy, self.unit, notes=True)

    def header(self):
        r = self.review
        if len(r.pictures) == 1:
            return [(r.question or self.picture.name, True)]
        return ([(r.question + "  ", True)] if r.question else []) + [
            (f" {i + 1} {p.name}{' ✓ picked' if p.picked else ''} ", i == self.i) for i, p in enumerate(r.pictures)]

    def footer(self):
        """(the line you type on, the line of keys)"""
        many = len(self.review.pictures) > 1
        if self.typing:
            what = "Overall" if self.typing == "overall" else f"Note {next(n for n, m in enumerate(self.review.marks, 1) if m is self.typing)}"
            return f"{what}: {self.note}▏", "Enter: done   Esc: " + ("remove the mark" if not self.note and self.typing != "overall" else "done")
        n = len(self.review.marks)
        first = self.message or ("Overall: " + self.review.overall if self.review.overall else
                                 f"{n} mark{'s' * (n != 1)}" if n else "Click to pin a note, or drag to draw.")
        return first, ("←/→: image   p: pick   " if many else "") + "".join(
            f"{k}: {'[' + t + ']' if t == self.tool else t}   " for k, t in TOOLS.items()) + "g: overall note   u: undo   Enter: send   q: close"
