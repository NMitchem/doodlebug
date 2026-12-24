"""What every click and key does. It never touches the terminal, so all of it can be tested.

There is one pen. A click marks the thing under the pointer, a drag draws around something, and the shape of the stroke says
whether it is a box, an arrow or a drawing. What a click would do is outlined before it happens."""
import copy, math

from PIL import Image, ImageDraw

from . import fonts
from .review import Mark, closed, paint

BACK, CARD, EDGE = (25, 25, 25), (44, 44, 47), (84, 84, 88)
TEXT, SOFT, DIM, BLUE = (238, 238, 238), (190, 190, 192), (140, 140, 144), (51, 140, 237)
VERDICTS = "Remove", "Bigger", "Smaller", "Wrong", "Good"           # a note in one click
NEXT = {"box": "arrow", "arrow": "draw", "draw": "box"}
SHAPES = {"box": "a box", "arrow": "an arrow", "draw": "a drawing"}


def recognize(points, unit=1.0, grain=1.0):
    """What a stroke is: around something and back is a drawing, corner to corner is a box, and a thin straight one is an arrow."""
    if closed(points):
        return "draw"
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    (ax, ay), (bx, by) = points[0], points[-1]
    ends = abs(bx - ax) >= 0.8 * w - grain and abs(by - ay) >= 0.8 * h - grain       # it ends across from where it began
    if not ends or sum(map(math.dist, points, points[1:])) > 1.35 * (w + h) + 2 * grain:
        return "draw"
    return "arrow" if min(w, h) < max(0.15 * max(w, h), grain) and max(w, h) > 24 * unit else "box"


class Editor:
    def __init__(self, review, unit=1.0, asked=False, can_hide=True):
        self.review, self.unit = review, unit
        self.asked, self.can_hide = asked, can_hide     # an agent asked, so "looks good" is an answer, and it already has the pictures
        self.one = 0 if len(review.pictures) == 1 else None     # the picture that fills the pane, or None for all of them
        self.magnify, self.center = 1.0, (0.5, 0.5)     # shared, so that every picture shows the same part
        self.typing = None                              # the mark that is selected, or "overall" for a comment on everything
        self.down = self.live = self.grab = self.pan = self.over = None
        self.message, self.sure, self.done = "", "", None       # done is "sent" or "cancelled"
        self.off, self.past, self.new, self.kept, self.again, self.grain = (0, 0), [], False, False, False, 1.0      # grain: how coarse the mouse is, in pixels
        self.area, self.cache, self.spots, self.seats, self.bar = (1, 1), {}, [], {}, 0

    # ---- where the pictures sit in the pane

    def resize(self, w, h, unit=None):
        self.area, self.unit = (max(1, w), max(1, h)), unit or self.unit
        self.cache = {}
        self.arrange()

    def arrange(self):
        """The cells for the pictures: one that fills the pane, or all of them as large as they can be together."""
        u, (w, h) = self.unit, self.area
        self.lines = fonts.wrap(self.title(), fonts.font(15 * u, 600), max(40, w - 230 * u), 5)
        self.bar = round(min(h * 0.4, max(44 * u, len(self.lines) * 20 * u + 20 * u)))
        shown = [self.one] if self.one is not None else list(range(len(self.review.pictures)))
        name, gap = (36 * u if len(self.review.pictures) > 1 else 0), (14 * u if len(shown) > 1 else 0)
        room, best = h - self.bar, None
        for cols in range(1, len(shown) + 1):
            rows = -(-len(shown) // cols)
            cw, ch = (w - gap * (cols - 1)) / cols, (room - gap * (rows - 1)) / rows - name
            if cw < 1 or ch < 1:
                continue
            size = sum((im.width * s) * (im.height * s) for im in (self.review.pictures[i].image for i in shown) for s in [self.fit(im, cw, ch)])
            if not best or size > best[0]:
                best = size, cols, cw, ch
        _, cols, cw, ch = best or (0, len(shown), w / len(shown), room)
        name, gap = (name, gap) if best else (0, 0)         # hardly any room at all
        self.cells = {i: (n % cols * (cw + gap), self.bar + n // cols * (ch + name + gap), cw, ch) for n, i in enumerate(shown)}
        self.name = name

    def fit(self, im, w, h):
        return min(w / im.width, h / im.height, max(2 * self.unit, min(8 * self.unit, 400 * self.unit / max(im.size))))

    def view(self, i):
        """(scale, x, y): how big a picture is drawn and where its corner is."""
        x, y, w, h = self.cells[i]
        im = self.review.pictures[i].image
        s, out = self.fit(im, w, h) * self.magnify, []
        for at, room, size, c in ((x, w, im.width * s, self.center[0]), (y, h, im.height * s, self.center[1])):
            out.append(at + (room - size) / 2 if size <= room else min(at, max(at + room - size, at + room / 2 - c * size)))
        return s, *out

    def picture_at(self, x, y):
        for i, (cx, cy, w, h) in self.cells.items():
            s, dx, dy = self.view(i)
            im = self.review.pictures[i].image
            if max(cx, dx) <= x < min(cx + w, dx + im.width * s) and max(cy, dy) <= y < min(cy + h, dy + im.height * s):
                return i

    def spot(self, i, x, y):
        """A point in the pane as a point in a picture, kept inside it."""
        s, dx, dy = self.view(i)
        w, h = self.review.pictures[i].image.size
        return min(max((x - dx) / s, 0), w - 1), min(max((y - dy) / s, 0), h - 1)

    def place(self, i, p):
        s, dx, dy = self.view(i)
        return p[0] * s + dx, p[1] * s + dy

    def frame(self, m):
        """A mark's box in the pane."""
        return *self.place(m.picture, m.box[:2]), *self.place(m.picture, m.box[2:])

    def wheel(self, x, y, up):
        i = self.picture_at(x, y)
        if i is None and self.cells:
            i = next(iter(self.cells))
        before, (cx, cy, w, h) = self.spot(i, x, y), self.cells[i]
        im = self.review.pictures[i].image
        self.magnify = min(max(self.magnify * (1.15 if up else 1 / 1.15), 1.0), max(1.0, 10 * self.unit / self.fit(im, w, h)))
        if self.magnify < 1.02:
            self.magnify = 1.0
        s = self.fit(im, w, h) * self.magnify
        self.center = ((before[0] * s - (x - cx - w / 2)) / (im.width * s), (before[1] * s - (y - cy - h / 2)) / (im.height * s))
        self.center = tuple(min(1.0, max(0.0, c)) for c in self.center)
        self.over = None

    # ---- what is under the pointer

    def under(self, x, y):
        """What a click here would do, as (what, value)."""
        u = self.unit
        for x0, y0, x1, y1, what, value in reversed(self.spots):
            if x0 <= x < x1 and y0 <= y < y1:
                return what, value
        m = self.typing
        if isinstance(m, Mark) and m.picture in self.cells:
            for n, p in enumerate(self.handles(m)):
                if math.dist(p, (x, y)) <= max(10 * u, self.grain * 0.7):
                    return "handle", (m, n)
        for m in reversed(self.review.marks):
            if m.picture in self.cells and self.on_line(m, x, y):
                return "mark", m
        i = self.picture_at(x, y)
        if i is None:
            return None
        m = self.typing
        if isinstance(m, Mark) and m.picture == i and len(m.around) > 1:
            (x0, y0, x1, y1), (px, py) = m.box, self.spot(i, x, y)
            if x0 <= px <= x1 and y0 <= py <= y1:
                return "more", m
        around = tuple(self.review.pictures[i].things.at(*self.spot(i, x, y)))
        if around and isinstance(m, Mark) and m.picture == i and len(m.around) > 1 and alike(m.box, around[0]):
            return "more", m                                # just beside the text that is marked
        return "thing", (i, around)

    def handles(self, m):
        """The points of a mark that can be dragged, in the pane."""
        if m.kind in ("box", "hide"):
            (x0, y0, x1, y1), e = self.frame(m), 4 * self.unit      # on the line, which goes around the thing
            return [(x0 - e, y0 - e), (x1 + e, y0 - e), (x1 + e, y1 + e), (x0 - e, y1 + e)]
        return [self.place(m.picture, p) for p in (m.points[0], m.points[-1])] if m.kind == "arrow" else []

    def on_line(self, m, x, y):
        near = max(6 * self.unit, self.grain * 0.4)
        if m.kind in ("box", "hide"):
            x0, y0, x1, y1 = self.frame(m)
            inside = x0 - near <= x <= x1 + near and y0 - near <= y <= y1 + near
            return inside and (m.kind == "hide" or not (x0 + near < x < x1 - near and y0 + near < y < y1 - near))
        if m.kind == "pin":
            return False                                    # its number is what can be clicked
        p = [self.place(m.picture, q) for q in m.points]
        return any(away((x, y), a, b) <= near for a, b in zip(p, p[1:]))

    # ---- mouse, in pane pixels

    def press(self, x, y, button=0):
        self.message = ""
        if button in (1, 2):
            self.pan = x, y
            return
        what, value = self.under(x, y) or (None, None)
        if what != "do":
            self.sure = ""                                  # the second click on Close is the one that closes
        if what in ("do", "verdict", "pick", "zoom"):
            self.act(what, value)
        elif what == "overall":
            self.select("overall")
        elif what == "handle":
            (m, n), self.kept = value, False
            hx, hy = self.place(m.picture, corner(m, n))
            self.grab, self.off = ("handle", m, n, (x, y)), (hx - x, hy - y)
        elif what == "mark":
            self.again = value is self.typing and len(value.around) > 1
            self.select(value)
            self.grab, self.kept = ("move", value, list(value.points), (x, y)), False
        elif what in ("thing", "more"):
            self.down = x, y, what, value
            self.live = None
        elif what is None:
            self.select(None)                               # a click on a card ("card") changes nothing

    def move(self, x, y):
        """True if anything on screen changes."""
        if self.pan:
            i = next(iter(self.cells))
            s = self.view(i)[0]
            im = self.review.pictures[i].image
            self.center = tuple(min(1.0, max(0.0, c - (a - b) / (n * s))) for c, a, b, n in zip(self.center, (x, y), self.pan, im.size))
            self.pan = x, y
            return True
        if self.grab:
            how, m, start, (ax, ay) = self.grab
            if not self.kept:
                if math.dist((ax, ay), (x, y)) < 3 * self.unit:
                    return False
                self.kept = True
                self.remember()
            if how == "handle":
                self.stretch(m, start, x, y)
            else:
                s, (w, h) = self.view(m.picture)[0], self.review.pictures[m.picture].image.size
                xs, ys = [p[0] for p in start], [p[1] for p in start]
                dx = min(max((x - ax) / s, -min(xs)), w - 1 - max(xs))
                dy = min(max((y - ay) / s, -min(ys)), h - 1 - max(ys))
                m.points, m.around, m.path = [(a + dx, b + dy) for a, b in start], [], []
            return True
        if self.down:
            if not self.live and math.dist(self.down[:2], (x, y)) < max(6 * self.unit, self.grain * 0.9):
                return False
            i = self.down[3].picture if self.down[2] == "more" else self.down[3][0]
            if not self.live:
                self.live = Mark("box", i, [], path=[self.down[:2]])
            self.live.path.append((x, y))
            self.guess(self.live)
            return True
        over = self.under(x, y)
        changed, self.over = seen(over) != seen(self.over), over
        return changed

    def guess(self, m, kind=None):
        """Set a mark's kind and points from its stroke, which is in the pane until the button goes up."""
        kind = kind or recognize(m.path, self.unit, self.grain)
        m.kind, m.points = kind, [self.spot(m.picture, *p) for p in (m.path if kind == "draw" else (m.path[0], m.path[-1]))]

    def stretch(self, m, n, x, y):
        p = self.spot(m.picture, x + self.off[0], y + self.off[1])
        if m.kind == "arrow":
            m.points[0 if n == 0 else -1] = p
        else:
            m.points = [corner(m, (n + 2) % 4), p]
            self.grab = "handle", m, min(range(4), key=lambda k: math.dist(corner(m, k), p)), self.grab[3]
        m.around, m.path = [], []

    def release(self, x, y):
        if self.pan or self.grab:
            grab, self.pan, self.grab = self.grab, None, None
            if grab and grab[0] == "move" and not self.kept and self.again:
                self.grow(grab[1])
            return
        if not self.down:
            return
        self.move(x, y)
        (ax, ay, what, value), self.down, m = self.down, None, self.live
        self.live = None
        if m:
            m.path = [self.spot(m.picture, *p) for p in m.path]
        elif what == "more":
            return self.grow(value)
        else:
            i, around = value
            same = around and next((k for k in self.review.marks if k.picture == i and k.kind == "box" and alike(k.box, around[0])), None)
            if same:
                return self.select(same)
            if not around and self.typing:
                return self.select(None)                    # a click on nothing only finishes what was selected
            m = Mark("box", i, corners(around[0]), around=list(around)) if around else Mark("pin", i, [self.spot(i, ax, ay)])
        self.remember()
        self.review.marks.append(m)
        self.select(m)
        self.new = True

    def grow(self, m):
        """Mark the next larger thing around the same click, and after the largest the smallest again."""
        self.remember()
        m.level = (m.level + 1) % len(m.around)
        m.points = corners(m.around[m.level])
        self.select(m)

    # ---- acting

    def select(self, what):
        if what is not self.typing:
            self.new = False
        self.typing, self.over = what, None
        if isinstance(what, Mark) and self.one is not None and self.one != what.picture:
            self.show(what.picture)

    def show(self, one):
        self.one, self.over = one if len(self.review.pictures) > 1 else 0, None
        self.arrange()

    def remember(self):
        """Keep how things are now, so that the next change can be undone."""
        self.past = self.past[-60:] + [(copy.deepcopy(self.review.marks), self.review.overall, [p.picked for p in self.review.pictures])]

    def undo(self):
        self.live = self.down = self.grab = None
        self.select(None)
        if self.past:
            self.review.marks, self.review.overall, picked = self.past.pop()
            for p, on in zip(self.review.pictures, picked):
                p.picked = on

    def act(self, what, value):
        if what == "verdict":
            self.remember()
            if value == "hide":
                self.typing.kind, self.typing.note = "hide", ""
                (x0, y0, x1, y1), (w, h) = self.typing.box, self.review.pictures[self.typing.picture].image.size
                pad = max(2, round(max(w, h) / 600))            # soft edges can still be read
                self.typing.points = corners((max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad)))
            elif value == "unhide":
                self.typing.kind = "box"
            else:
                self.typing.note = value
        elif what == "pick":
            self.remember()
            self.review.pictures[value].picked ^= True
        elif what == "zoom":
            self.select(None)
            self.show(None if self.one is not None else value)
        elif what == "do":
            {"send": self.send, "close": lambda: self.close(), "delete": self.delete}[value]()

    def delete(self):
        if isinstance(self.typing, Mark):
            self.remember()
            self.review.marks.remove(self.typing)
        elif self.typing == "overall":
            self.remember()
            self.review.overall = ""
        self.select(None)

    @property
    def empty(self):
        return not (self.review.marks or self.review.overall or any(p.picked for p in self.review.pictures))

    def send(self):
        if self.empty and self.asked and len(self.review.pictures) == 1:
            self.review.overall = "Looks good."
        elif self.empty and self.sure != "send":
            self.sure = "send"
            self.message = "Click what you mean first" + (", or Pick under the one you want" if len(self.review.pictures) > 1 else "") + "."
            return
        self.done = "sent"

    def close(self):
        n = len(self.review.marks)
        if self.empty or self.sure == "close":
            self.done = "cancelled"
        else:
            what = f"{n} mark{'s' * (n != 1)}" if n else "answer"
            self.sure, self.message = "close", f"Your {what} {'are' if n > 1 else 'is'} not sent yet. Close again to throw {'them' if n > 1 else 'it'} away."

    # ---- keys

    @property
    def note(self):
        return self.review.overall if self.typing == "overall" else self.typing.note if self.typing else ""

    @note.setter
    def note(self, text):
        if self.typing == "overall":
            self.review.overall = text
        elif self.typing.kind != "hide":
            self.typing.note = text

    def text(self, t):
        """Typing is always a note: on the selected mark, or on everything if none is."""
        t = " ".join(t.splitlines()) if "\n" in t or "\r" in t else t
        if not self.typing:
            if t == " " and len(self.review.pictures) > 1:
                i = self.one if self.one is not None else self.over[1][0] if self.over and self.over[0] == "thing" else None
                return self.act("pick", i) if i is not None else None
            if t == "q":                                    # closes, as in every other tool, unless it turns out to be a word
                if self.sure == "q":
                    self.done = "cancelled"
                elif self.empty:
                    self.message = "Press q again to close."
                else:
                    self.close()
                self.sure = "q"
                return
            if self.sure == "q":
                t = "q" + t
            t = t.lstrip()
            if not t:
                return
            self.remember()
            self.typing = "overall"
            if self.note and not self.note.endswith(" "):
                t = " " + t                                 # going on with the comment
        self.message, self.sure = "", ""
        self.note += t

    def key(self, k):
        """enter, escape, backspace, delete, tab, left, right, undo, clear, word or quit"""
        sure, self.message = self.sure, ""
        self.sure = sure if k in ("escape", "enter") else ""
        if k == "quit":
            self.done = "cancelled"
        elif k == "undo":
            self.undo()
        elif k == "delete":
            self.delete()
        elif self.typing:
            if k == "enter":
                self.select(None)
            elif k == "escape":
                if self.new and not self.note and self.typing.kind != "hide":
                    self.undo()
                self.select(None)
            elif k == "tab":
                self.reshape()
            elif k == "backspace" and not self.note:
                self.delete()
            elif k in ("backspace", "clear", "word"):
                self.note = {"backspace": self.note[:-1], "clear": "", "word": self.note.rstrip().rpartition(" ")[0]}[k]
        elif k == "enter":
            self.send()
        elif k in ("right", "tab", "left") and len(self.review.pictures) > 1:
            n, step = len(self.review.pictures), -1 if k == "left" else 1
            self.show((self.one + step) % n if self.one is not None else 0 if step > 0 else n - 1)
        elif k == "escape":
            if self.magnify > 1:
                self.magnify, self.center = 1.0, (0.5, 0.5)
            elif self.one is not None and len(self.review.pictures) > 1:
                self.show(None)
            else:
                if sure == "q":
                    self.sure = "close"
                self.close()

    def reshape(self):
        """The mark isn't what was meant: try the next thing it could be."""
        m = self.typing
        if not isinstance(m, Mark) or m.kind not in NEXT:
            return
        if m.around:
            return self.grow(m) if len(m.around) > 1 else None
        self.remember()
        x0, y0, x1, y1 = m.box
        path, m.kind = m.path or [m.points[0], m.points[-1]], NEXT[m.kind]
        m.points = list(path) if m.kind == "draw" else corners((x0, y0, x1, y1)) if m.kind == "box" else [path[0], path[-1]]

    # ---- what is on screen

    def title(self):
        n = len(self.review.pictures)
        return self.review.question or ("Click what you want to change" if n == 1 else "Pick one, or click what you want to change")

    def draw(self):
        """The whole pane above the line of keys, as an RGB image."""
        u, im = self.unit, Image.new("RGB", self.area, BACK)
        self.spots, self.seats = [], {}
        for i in self.cells:
            self.cell(im, i)
        g = ImageDraw.Draw(im)
        self.top(g)
        if self.typing or self.review.overall:
            self.note_card(im, g)
        return im

    def cell(self, im, i):
        """One picture with its marks, cut off at the edges of its cell."""
        u, (x, y, w, h), (s, dx, dy) = self.unit, self.cells[i], self.view(i)
        p = self.review.pictures[i]
        x0, y0, x1, y1 = round(x), round(y), round(x + w), round(y + h)
        key, had = (s, dx, dy, x0, y0, x1, y1), self.cache.get(i)
        if not had or had[0] != key:
            base = Image.new("RGB", (max(1, x1 - x0), max(1, y1 - y0)), BACK)
            a, b, c, d = max(x0, round(dx)), max(y0, round(dy)), min(x1, round(dx + p.image.width * s)), min(y1, round(dy + p.image.height * s))
            if c > a and d > b:
                box = [min(max(v, 0), m) for v, m in (((a - dx) / s, p.image.width), ((b - dy) / s, p.image.height), ((c - dx) / s, p.image.width), ((d - dy) / s, p.image.height))]
                how = Image.NEAREST if s > 3 * u else Image.LANCZOS
                base.paste(p.image.resize((c - a, d - b), how, box=box, reducing_gap=2.0 if s < 1 else None), (a - x0, b - y0))
            self.cache[i] = had = key, base
        cell = had[1].copy()
        marks = self.review.on(i)
        if self.live and self.live.picture == i and self.live.points:
            marks.append((sum(m.kind != "hide" for m in self.review.marks) + 1, self.live))
        over = self.over[1] if self.over and self.over[0] == "mark" else None
        seats = paint(cell, marks, s, dx - x0, dy - y0, u, notes=True, lit=self.typing, over=over)
        self.hint(cell, i, x0, y0)
        im.paste(cell, (x0, y0))
        self.seats |= {m: (x0 + a, y0 + b) for m, (a, b) in seats.items()}
        r = max(13 * u, self.grain * 0.7)
        self.spots += [(x0 + a - r, y0 + b - r, x0 + a + r, y0 + b + r, "mark", m) for m, (a, b) in seats.items() if m is not self.live]
        if self.name:
            self.caption(im, i, x0, y1, x1)

    def hint(self, cell, i, x0, y0):
        """An outline around what a click would mark."""
        what, value = self.over or (None, None)
        box = None
        if what == "thing" and value[0] == i and value[1]:
            box = value[1][0]
        elif (what == "more" or what == "mark" and value is self.typing) and value.picture == i and len(value.around) > 1:
            box = value.around[(value.level + 1) % len(value.around)]
        if not box or self.live or self.grab:
            return
        (ax, ay), (bx, by), u = self.place(i, box[:2]), self.place(i, box[2:]), self.unit
        area = [round(v) for v in (max(0, ax - x0), max(0, ay - y0), min(cell.width, bx - x0), min(cell.height, by - y0))]
        if area[2] - area[0] < 2 or area[3] - area[1] < 2:
            return
        inside = cell.crop(area)
        cell.paste(Image.blend(inside, Image.new("RGB", inside.size, BLUE), 0.16), area[:2])
        ImageDraw.Draw(cell).rounded_rectangle((area[0] - 2 * u, area[1] - 2 * u, area[2] + 2 * u, area[3] + 2 * u), 3 * u, outline=BLUE, width=max(2, round(2 * u)))

    def caption(self, im, i, x0, y, x1):
        """A picture's name, and the button that picks it."""
        u, g, p = self.unit, ImageDraw.Draw(im), self.review.pictures[i]
        s, dx, _ = self.view(i)
        left, right = max(x0, dx), min(x1, dx + p.image.width * s)
        if right - left < 170 * u:
            left, right = x0, x1
        left, right = max(left, 10 * u), min(right, self.area[0] - 10 * u)
        wide = self.button(g, right, y + 5 * u, "Picked" if p.picked else "Pick this one", "pick", i, fill=BLUE if p.picked else (62, 62, 66), small=True)
        f = fonts.font(13 * u, 500)
        name = fonts.cut(f"{i + 1}   {p.name}", f, right - left - wide - 12 * u)
        fonts.draw(g, left, y + 21 * u, name, f, TEXT if self.over == ("zoom", i) else SOFT)
        self.spots.append((left, y, right - wide - 4 * u, y + 30 * u, "zoom", i))
        if p.picked:
            (cx, cy, w, h), (_, dx, dy) = self.cells[i], self.view(i)
            g.rectangle((max(cx, dx) - 2, max(cy, dy) - 2, min(cx + w, dx + p.image.width * s) + 1, min(cy + h, dy + p.image.height * s) + 1), outline=BLUE, width=max(3, round(3 * u)))

    def button(self, g, right, y, label, what, value, fill=None, small=False, ink=TEXT):
        return draw_button(self, g, right, y, label, what, value, fill, small, ink)

    def top(self, g):
        u, w = self.unit, self.area[0]
        g.rectangle((0, 0, w, self.bar - 1), fill=BACK)
        f, y = fonts.font(15 * u, 600), (self.bar - len(self.lines) * 20 * u) / 2
        for n, line in enumerate(self.lines):
            fonts.draw(g, 12 * u, y + (n + 0.74) * 20 * u, line, f, TEXT)
        right, y = w - 12 * u, (self.bar - 28 * u) / 2
        n = sum(m.kind != "hide" for m in self.review.marks)
        ready = not self.empty or self.asked and len(self.review.pictures) == 1
        label = "Looks good" if self.empty and ready else f"Send {n} mark{'s' * (n != 1)}" if n else "Send"
        right -= self.button(g, right, y, label, "do", "send", fill=BLUE if ready else None, ink=TEXT if ready else DIM) + 8 * u
        self.button(g, right, y, "Close", "do", "close", ink=SOFT)

    def note_card(self, im, g):
        """The note being written, right beside its mark, with the most common ones a click away."""
        u, (w, h), m = self.unit, self.area, self.typing if isinstance(self.typing, Mark) else None
        if m and m.picture not in self.cells:
            return
        overall = not m
        text = self.review.overall if overall else m.note
        f, wide = fonts.font(15 * u, 450), min(330 * u, w - 16 * u)
        chips = [] if overall or text else ["unhide"] if m.kind == "hide" else [*VERDICTS] + (["hide"] if self.can_hide and (m.kind == "box" or m.loop) else [])
        rows, x, cf = [[]], 0, fonts.font(13 * u, 500)
        labels = {c: {"hide": "Hide it", "unhide": "Show it again"}.get(c, c) for c in chips}
        if chips:
            wide = min(w - 16 * u, max(wide, sum(fonts.width(t, cf) + 24 * u for t in labels.values()) + 16 * u))
        lines = fonts.wrap(text, f, wide - 52 * u, 6, end=True) if text else [""]
        for c, label in labels.items():
            n = fonts.width(label, cf) + 18 * u
            if x + n > wide - 20 * u:
                rows.append([])
                x = 0
            rows[-1].append((c, label, x, n))
            x += n + 6 * u
        high = 22 * u + len(lines) * 21 * u + (len(rows) * 30 * u if chips else 0)
        if overall:
            x, y = (w - wide) / 2, max(b + d for _, b, _, d in self.cells.values()) - high - 14 * u
        else:
            x, y = self.beside(m, wide, high)
        g.rounded_rectangle((x, y, x + wide, y + high), 10 * u, fill=CARD, outline=EDGE, width=max(1, round(u)))
        self.spots.append((x, y, x + wide, y + high, "card", None))
        cy = y + 11 * u
        hidden = m and m.kind == "hide"
        for n, line in enumerate(lines):
            base = cy + (n + 0.74) * 21 * u
            blank = {"hide": "The agent won't see this part"}.get(m and m.kind, "What should change?")
            fonts.draw(g, x + 14 * u, base, line or (blank if not text else ""), f, TEXT if text else DIM)
            if n == len(lines) - 1 and self.typing and not hidden:
                cx = x + 14 * u + fonts.width(line, f) + (1.5 * u if line else -2 * u)
                g.rectangle((cx, base - 14 * u, cx + max(1, round(1.6 * u)), base + 4 * u), fill=BLUE)
        # a cross that takes the mark away
        bx, by, k = x + wide - 18 * u, y + 21 * u, 4.2 * u
        ink = TEXT if self.over == ("do", "delete") else DIM
        if self.typing:
            for a, b in ((-k, -k), (-k, k)):
                g.line((bx + a, by + b, bx - a, by - b), fill=ink, width=max(2, round(1.8 * u)))
            self.spots.append((bx - 13 * u, by - 13 * u, bx + 13 * u, by + 13 * u, "do", "delete"))
        else:
            self.spots.append((x, y, x + wide, y + high, "overall", None))
        for r, row in enumerate(rows if chips else []):
            for c, label, dx, n in row:
                a, b = x + 11 * u + dx, cy + len(lines) * 21 * u + 6 * u + r * 30 * u
                on = self.over == ("verdict", c)
                g.rounded_rectangle((a, b, a + n, b + 24 * u), 12 * u, fill=(74, 74, 79) if on else (58, 58, 62))
                fonts.draw(g, a + 9 * u, b + 16.5 * u, label, cf, TEXT)
                self.spots.append((a, b, a + n, b + 24 * u, "verdict", c))
        if m and m.kind in ("box", "hide", "arrow"):
            for hx, hy in self.handles(m):
                k = 4 * u
                if not (x - k < hx < x + wide + k and y - k < hy < y + high + k):
                    g.rounded_rectangle((hx - k, hy - k, hx + k, hy + k), 2 * u, fill=(255, 255, 255), outline=(255, 59, 48), width=max(2, round(1.6 * u)))

    def beside(self, m, wide, high):
        """A place for a card next to a mark that covers neither the mark nor its number."""
        u, (w, h) = self.unit, self.area
        x0, y0, x1, y1 = self.frame(m)
        cx, cy, cw, ch = self.cells[m.picture]
        x0, y0, x1, y1 = max(x0, cx), max(y0, cy), min(x1, cx + cw), min(y1, cy + ch)
        gap, tag = 12 * u, 34 * u
        low = y1 + (tag if self.seats.get(m, (0, 0))[1] > y1 else gap)
        across, along = min(max(x0, 6 * u), w - wide - 6 * u), min(max(y0, self.bar + 4 * u), h - high - 6 * u)
        for x, y in ((across, low), (x1 + gap, along), (x0 - gap - wide, along), (across, y0 - tag - high)):
            if x >= 0 and x + wide <= w and y >= self.bar and y + high <= h:
                return x, y
        return across, h - high - 10 * u                    # it fills the pane, so the card has to be on it

    def footer(self):
        """What can be done now, as (key, words, the key a click stands for). Never more than five."""
        if self.message:
            return [("", self.message, None)]
        many, m = len(self.review.pictures) > 1, self.typing
        if m == "overall":
            return [("Enter", "done", "enter"), ("Delete", "remove", "delete")]
        if m:
            out = [] if m.kind == "hide" else [("type", "a note", None)]
            if m.around and len(m.around) > 1:
                out.append(("click it again", "a bigger part" if m.level < len(m.around) - 1 else "the smallest part", "tab"))
            elif not m.around and m.kind in NEXT:
                out.append(("Tab", f"make it {SHAPES[NEXT[m.kind]]}", "tab"))
            return out + [("Delete", "remove", "delete"), ("Enter", "done", "enter")]
        out = [("click", "mark it", None), ("drag", "draw around it", None)]
        if many:
            out.append(("→", "one at a time", "right") if self.one is None else ("← →", "flip", "right"))
        else:
            out.append(("type", "a comment", None))
        if not self.empty:
            out.append(("Enter", "send", "enter"))
        elif self.asked and not many:
            out.append(("Enter", "looks good", "enter"))
        return out + [("Esc", "zoom out" if self.magnify > 1 else "see all" if many and self.one is not None else "close", "escape")]


def draw_button(app, g, right, y, label, what, value, fill=None, small=False, ink=TEXT):
    """A button that ends at x = right, on an editor or a picker. Returns its width."""
    u = app.unit
    f, high = fonts.font((13 if small else 14) * u, 600), (23 if small else 28) * u
    wide = fonts.width(label, f) + (22 if small else 28) * u
    on = app.over == (what, value)
    fill = lighter(fill) if on and fill else (62, 62, 66) if on else fill
    g.rounded_rectangle((right - wide, y, right, y + high), high / 2, fill=fill, outline=None if fill else EDGE, width=max(1, round(u)))
    fonts.draw(g, right - wide + (wide - fonts.width(label, f)) / 2, y + high / 2 + 5 * u, label, f, ink)
    app.spots.append((right - wide, y, right, y + high, what, value))
    return wide


def seen(over):
    """What of the thing under the pointer shows on screen."""
    if over and over[0] == "thing":
        return over[1][0], over[1][1][:1]
    return over and (over[0], id(over[1][0]) if isinstance(over[1], tuple) else over[1] if not isinstance(over[1], Mark) else id(over[1]))


def corner(m, n):
    """The point of a mark that its nth handle moves."""
    if m.kind == "arrow":
        return m.points[0 if n == 0 else -1]
    x0, y0, x1, y1 = m.box
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)][n]


def corners(box):
    return [(box[0], box[1]), (box[2], box[3])]


def alike(a, b):
    """Two boxes that a person would call the same."""
    area = lambda x: max(1, x[2] - x[0]) * max(1, x[3] - x[1])
    both = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return both > 0.8 * max(area(a), area(b))


def away(p, a, b):
    """How far a point is from a line between two others."""
    long = math.dist(a, b) ** 2
    t = min(1, max(0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / long)) if long else 0
    return math.dist(p, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))


def lighter(c):
    return tuple(min(255, v + 24) for v in c)
