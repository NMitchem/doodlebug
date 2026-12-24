"""Pictures, the marks on them, and what gets handed back to the agent. Nothing here knows about terminals."""
import functools, json, math, os
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageOps

from . import fonts

INK, HALO, LABEL, PAPER = (255, 59, 48), (255, 255, 255), (28, 28, 30), (255, 255, 255)
COVER = (18, 18, 20)                                # what a hidden part looks like


@dataclass(eq=False)
class Mark:
    kind: str                   # pin, box, arrow, draw, or hide for a part the agent mustn't see
    picture: int                # which picture it is on
    points: list                # in that picture's own pixels
    note: str = ""
    path: list = field(default_factory=list)        # the whole stroke, if it was drawn, so it can become another kind
    around: list = field(default_factory=list)      # the things around the click, if it was a click, the smallest first
    level: int = 0                                  # which of those it marks

    @property
    def box(self):
        xs, ys = [p[0] for p in self.points], [p[1] for p in self.points]
        return min(xs), min(ys), max(xs), max(ys)

    @property
    def loop(self):
        return self.kind == "draw" and closed(self.points)

    def where(self):
        x0, y0, x1, y1 = map(round, self.box)
        if self.kind == "pin":
            return f"at {x0},{y0}"
        if self.kind == "arrow":
            (ax, ay), (bx, by) = self.points[0], self.points[-1]
            return f"arrow from {round(ax)},{round(ay)} to {round(bx)},{round(by)}"
        return f"{'box' if self.kind == 'box' else 'circle drawn' if self.loop else 'drawing'} from {x0},{y0} to {x1},{y1}"


def closed(points):
    """Whether a stroke goes around something and comes back."""
    if len(points) < 4:
        return False
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    size = max(max(xs) - min(xs), max(ys) - min(ys)) or 1
    least = min(max(xs) - min(xs), max(ys) - min(ys))
    return math.dist(points[0], points[-1]) < 0.4 * size and least > 0.15 * size and sum(map(math.dist, points, points[1:])) > 1.9 * size


@dataclass
class Picture:
    path: str
    image: Image.Image
    picked: bool = False

    @property
    def name(self):
        return os.path.basename(self.path)

    @functools.cached_property
    def things(self):
        from .things import Things
        return Things(self.image)


def load(path):
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            im = im.convert("RGBA")
            im = Image.alpha_composite(Image.new("RGBA", im.size, PAPER + (255,)), im)
        return Picture(os.path.abspath(path), im.convert("RGB"))


# ---- drawing marks

@functools.lru_cache(maxsize=256)
def badge(number, r):
    """A numbered dot, drawn large and shrunk so its edge is smooth."""
    k, d = 4, 2 * r + 2
    im = Image.new("RGBA", (d * k, d * k), INK + (0,))
    g = ImageDraw.Draw(im)
    g.ellipse((0, 0, d * k - 1, d * k - 1), fill=HALO + (255,))
    g.ellipse((k * 1.5, k * 1.5, d * k - 1 - k * 1.5, d * k - 1 - k * 1.5), fill=INK + (255,))
    g.text((d * k / 2, d * k / 2), str(number), HALO + (255,), fonts.font(round(r * k * (1.25 if number < 10 else 1.0)), 700), anchor="mm")
    return im.resize((d, d), Image.LANCZOS)


def seat(im, mark, place, unit, notes=True):
    """Where a mark's number and note go: (x, y of the number, left and right of the note). Beside what is marked, and where
    the picture is emptiest, so that they cover as little as possible. place turns picture pixels into drawn ones."""
    r, (w, h) = 12 * unit, im.size
    x0, y0, x1, y1 = *place(mark.box[:2]), *place(mark.box[2:])
    wide = min(380 * unit, fonts.width(mark.note, fonts.font(14 * unit, 500))) + 14 * unit if notes and mark.note else 0
    if mark.kind == "pin":
        ways = [(x0, y0 - 1.75 * r, 1), (x0, y0 - 1.75 * r, -1), (x0, y0 + 1.75 * r, 1), (x0, y0 + 1.75 * r, -1)]
    elif mark.kind == "arrow":
        (ax, ay), (bx, by) = place(mark.points[0]), place(mark.points[-1])
        long = math.hypot(bx - ax, by - ay) or 1
        x, y = ax - (bx - ax) / long * 1.1 * r, ay - (by - ay) / long * 1.1 * r
        ways = [(x, y, -1 if bx > ax else 1), (x, y, 1 if bx > ax else -1)]
    else:
        up, low, mid = y0 - 1.45 * r, y1 + 1.45 * r, max(y0 + r * 0.8, r)
        ways = [(x0 + r * 0.8, up, 1), (x1 - r * 0.8, up, -1), (x0 + r * 0.8, low, 1), (x1 + 1.45 * r, mid, 1), (x0 - 1.45 * r, mid, -1)]
    best = None
    for x, y, way in ways:
        out = max(0, r - x) + max(0, x + r - w) + max(0, r - y) + max(0, y + r - h)
        x, y = min(max(x, r), max(r, w - r)), min(max(y, r), max(r, h - r))
        left = x + r + 3 * unit if way > 0 else x - r - 3 * unit - wide
        over = max(0, left + wide - w) + max(0, -left) if wide else 0
        left = max(0, min(left, w - wide))
        area = [max(0, int(min(left, x - r) if wide else x - r)), max(0, int(y - r)), min(w, int(max(left + wide, x + r) if wide else x + r) + 1), min(h, int(y + r) + 1)]
        busy = max((b - a for a, b in im.crop(area).getextrema()), default=0) if area[2] > area[0] and area[3] > area[1] else 0
        cost = out * 40 + over * 10 + max(0, busy - 40)
        if best is None or cost < best[0]:
            best = cost, (x, y, left, left + wide)
        if not cost:
            break
    return best[1]


def paint(im, marks, scale=1.0, dx=0.0, dy=0.0, unit=1.0, notes=False, lit=None, over=None):
    """Draw (number, mark) pairs on an image that shows the picture at this scale and offset. Hidden parts have no number.
    Returns where each number ended up: {mark: (x, y)}."""
    g = ImageDraw.Draw(im)
    place = lambda p: (p[0] * scale + dx, p[1] * scale + dy)
    seats = {m: seat(im, m, place, unit, notes) for _, m in marks if m.kind != "hide"}
    for number, m in marks:
        if m.kind == "hide":
            (x0, y0), (x1, y1) = place(m.box[:2]), place(m.box[2:])
            g.rectangle((math.floor(x0), math.floor(y0), math.ceil(x1), math.ceil(y1)), fill=COVER)
            f = fonts.font(12 * unit, 500)
            if notes and x1 - x0 > 60 * unit and y1 - y0 > 16 * unit:
                fonts.draw(g, (x0 + x1 - fonts.width("Hidden", f)) / 2, (y0 + y1) / 2 + 4.5 * unit, "Hidden", f, (150, 150, 154))
    for number, m in marks:
        if m.kind == "hide":
            continue
        p = [place(q) for q in m.points]
        w, r = max(2, round((4 if m is lit or m is over else 3) * unit)), max(8, round(12 * unit))
        x, y, left, right = seats[m]
        for color, extra in ((HALO, max(2, round(2 * unit))), (INK, 0)):
            if m.kind == "box":
                (x0, y0), (x1, y1) = place(m.box[:2]), place(m.box[2:])
                e = w + max(2, round(2 * unit)) / 2 + extra / 2     # around the thing, not over it, but still in the picture
                x0, y0 = max(0, x0 - e) if x0 >= 0 else x0 - e, max(0, y0 - e) if y0 >= 0 else y0 - e
                x1, y1 = min(im.width - 1, x1 + e) if x1 <= im.width else x1 + e, min(im.height - 1, y1 + e) if y1 <= im.height else y1 + e
                g.rounded_rectangle((x0, y0, max(x0, x1), max(y0, y1)), r / 2, outline=color, width=w + extra)
            elif m.kind == "draw":
                g.line(p, color, w + extra, "curve")
            elif m.kind == "arrow":
                (ax, ay), (bx, by) = p[0], p[-1]
                turn, h = math.atan2(by - ay, bx - ax), 5 * w + extra
                g.line((ax, ay, bx - h * 0.6 * math.cos(turn), by - h * 0.6 * math.sin(turn)), color, w + extra)
                tip = (bx + extra / 2 * math.cos(turn), by + extra / 2 * math.sin(turn))
                g.polygon([tip] + [(bx - h * math.cos(turn + s), by - h * math.sin(turn + s)) for s in (0.45, -0.45)], color)
            elif m.kind == "pin":
                (px, py), half = p[0], r * 0.55 + extra / 2
                g.polygon([(px, py + math.copysign(extra * 0.8, py - y)), (x - half, y), (x + half, y)], color)
        b = badge(number, r)
        im.paste(b, (round(x - b.width / 2), round(y - b.height / 2)), b)
        if notes and m.note and m is not lit:                       # the selected one's note is in its card
            f = fonts.font(14 * unit, 500)
            g.rounded_rectangle((left, y - r, right, y + r), r / 2, fill=LABEL, outline=(84, 84, 88), width=max(1, round(unit)))
            fonts.draw(g, left + 7 * unit, y + 5 * unit, fonts.cut(m.note, f, right - left - 13 * unit), f, HALO)
    return {m: at[:2] for m, at in seats.items()}


# ---- what the agent gets

@dataclass
class Review:
    pictures: list
    question: str = ""
    marks: list = field(default_factory=list)
    overall: str = ""

    def on(self, i):
        """A picture's marks with their numbers. Hidden parts have none."""
        out, n = [], 0
        for m in self.marks:
            n += m.kind != "hide"
            if m.picture == i:
                out.append((None if m.kind == "hide" else n, m))
        return out

    def save(self, out):
        """Write the marked copies, a close-up of each mark and the review into a folder, and return the review as text."""
        os.makedirs(out, exist_ok=True)
        lines, data = [], []
        if self.question:
            lines.append(f"Question: {self.question}")
        picks = [str(i) for i, p in enumerate(self.pictures, 1) if p.picked]
        if picks:
            lines.append(f"Picked: image {' and '.join(picks)}")
        if self.overall:
            lines.append(f"Overall: {self.overall}")
        if not (picks or self.overall or self.marks):
            lines.append("Sent back with no marks and no comment.")
        for i, p in enumerate(self.pictures):
            image, path, marks, copy = p.image, p.path, self.on(i), None
            hidden, marks = [m for n, m in marks if n is None], [(n, m) for n, m in marks if n]
            stem = f"{i + 1}-{os.path.splitext(p.name)[0]}"
            if hidden:
                # From here on only the covered picture exists. The original isn't named, and a copy doodlebug made itself is replaced.
                image = image.copy()
                paint(image, [(None, m) for m in hidden])
                own = os.path.dirname(os.path.realpath(path)) == os.path.realpath(out)
                path = path if own else os.path.join(os.path.abspath(out), f"{i + 1}-covered.png")
                stem = f"{i + 1}-covered"
                image.save(path)
            size = image.size
            lines.append(f"\nImage {i + 1}: {path} ({size[0]}×{size[1]}){', picked' if p.picked else ''}")
            if hidden:
                lines.append(f"  The user covered {'a part' if len(hidden) == 1 else f'{len(hidden)} parts'} of it on purpose. This is a copy; don't go looking for the original.")
            unit, near = max(1.0, max(size) / 1100), {}
            if marks:
                copy = os.path.join(out, f"{stem}-marked.png")
                marked = image.copy()
                paint(marked, marks, unit=unit)
                marked.save(copy)
                lines.append(f"  Marked copy: {copy}")
            for n, m in marks:
                near[n] = self.close_up(image, n, m, unit, os.path.join(out, f"{stem}-mark-{n}.png"))
                lines.append(f"  {n}. {m.where()}: {m.note or '(no note, look at the marked copy)'}" + (f"\n     Close-up: {near[n]}" if near[n] else ""))
            data.append({"path": path, "size": size, "picked": p.picked, "marked": copy, "hidden": [[round(v) for v in m.box] for m in hidden],
                         "marks": [{"number": n, "kind": m.kind, "points": [[round(x), round(y)] for x, y in m.points], "note": m.note,
                                    "box": [round(v) for v in m.box], "closeup": near[n]} for n, m in marks]})
        if any(m.kind != "hide" for m in self.marks):
            lines.append("\nPositions are in the image's own pixels. The numbers match the marked copy. Close-ups are cut from the image at full size.")
        text = "\n".join(lines).strip() + "\n"
        with open(os.path.join(out, "review.json"), "w") as f:
            json.dump({"question": self.question, "overall": self.overall, "images": data}, f, indent=1)
        with open(os.path.join(out, "review.txt"), "w") as f:
            f.write(text)
        return text

    @staticmethod
    def close_up(image, n, m, unit, path):
        """The marked thing alone at full size. A box is left clean, and the rest are drawn, since only the drawing says what is meant."""
        x0, y0, x1, y1 = m.box
        if m.kind == "box":
            pad = max(8, 0.06 * max(x1 - x0, y1 - y0))
        else:
            pad = max(40 * unit, (240 * unit - min(x1 - x0, y1 - y0)) / 2)
        area = max(0, int(x0 - pad)), max(0, int(y0 - pad)), min(image.width, int(x1 + pad) + 1), min(image.height, int(y1 + pad) + 1)
        if (area[2] - area[0]) * (area[3] - area[1]) > 0.6 * image.width * image.height:
            return None                                     # it would be the whole picture again
        cut = image.crop(area)
        if m.kind != "box":
            paint(cut, [(n, m)], 1.0, -area[0], -area[1], unit)
        cut.save(path)
        return path
