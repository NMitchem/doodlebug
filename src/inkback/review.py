"""Pictures, the marks on them, and what gets handed back to the agent. Nothing here knows about terminals."""
import functools, json, math, os
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFont, ImageOps

INK, HALO, LABEL, PAPER = (255, 59, 48), (255, 255, 255), (28, 28, 30), (255, 255, 255)


@dataclass
class Mark:
    kind: str                   # pin, box, arrow or draw
    picture: int                # which picture it is on
    points: list                # in that picture's own pixels
    note: str = ""

    def where(self):
        xs, ys = [round(p[0]) for p in self.points], [round(p[1]) for p in self.points]
        if self.kind == "pin":
            return f"at {xs[0]},{ys[0]}"
        if self.kind == "arrow":
            return f"arrow from {xs[0]},{ys[0]} to {xs[-1]},{ys[-1]}"
        return f"{'box' if self.kind == 'box' else 'drawing'} from {min(xs)},{min(ys)} to {max(xs)},{max(ys)}"


@dataclass
class Picture:
    path: str
    image: Image.Image
    picked: bool = False

    @property
    def name(self):
        return os.path.basename(self.path)


def load(path):
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            im = im.convert("RGBA")
            im = Image.alpha_composite(Image.new("RGBA", im.size, PAPER + (255,)), im)
        return Picture(os.path.abspath(path), im.convert("RGB"))


@functools.lru_cache(maxsize=256)
def font(size):
    return ImageFont.load_default(size)


@functools.lru_cache(maxsize=256)
def badge(number, r):
    """A numbered dot, drawn large and shrunk so its edge is smooth."""
    k, d = 4, 2 * r + 2
    im = Image.new("RGBA", (d * k, d * k), INK + (0,))
    g = ImageDraw.Draw(im)
    g.ellipse((0, 0, d * k - 1, d * k - 1), fill=HALO + (255,))
    g.ellipse((k * 1.5, k * 1.5, d * k - 1 - k * 1.5, d * k - 1 - k * 1.5), fill=INK + (255,))
    g.text((d * k / 2, d * k / 2), str(number), HALO + (255,), font(round(r * k * (1.25 if number < 10 else 1.0))), anchor="mm")
    return im.resize((d, d), Image.LANCZOS)


def paint(im, marks, scale=1.0, dx=0.0, dy=0.0, unit=1.0, notes=False):
    """Draw (number, mark) pairs on an image that shows the picture at this scale and offset."""
    g = ImageDraw.Draw(im)
    w, r = max(2, round(3 * unit)), max(8, round(12 * unit))
    for number, m in marks:
        p = [(x * scale + dx, y * scale + dy) for x, y in m.points]
        for color, extra in ((HALO, max(2, round(2 * unit))), (INK, 0)):
            if m.kind == "box":
                x0, x1 = sorted((p[0][0], p[-1][0]))
                y0, y1 = sorted((p[0][1], p[-1][1]))
                e = extra / 2
                g.rounded_rectangle((x0 - e, y0 - e, x1 + e, y1 + e), r / 2, outline=color, width=w + extra)
            elif m.kind == "draw":
                g.line(p, color, w + extra, "curve")
            elif m.kind == "arrow":
                (ax, ay), (bx, by) = p[0], p[-1]
                turn, h = math.atan2(by - ay, bx - ax), 5 * w + extra
                g.line((ax, ay, bx - h * 0.6 * math.cos(turn), by - h * 0.6 * math.sin(turn)), color, w + extra)
                tip = (bx + extra / 2 * math.cos(turn), by + extra / 2 * math.sin(turn))
                g.polygon([tip] + [(bx - h * math.cos(turn + s), by - h * math.sin(turn + s)) for s in (0.45, -0.45)], color)
        x, y = p[0] if m.kind != "box" else (min(p[0][0], p[-1][0]), min(p[0][1], p[-1][1]))
        b = badge(number, r)
        im.paste(b, (round(x - b.width / 2), round(y - b.height / 2)), b)
        if notes and m.note:
            text = m.note if len(m.note) <= 60 else "…" + m.note[-59:]
            f = font(round(14 * unit))
            wide = g.textlength(text, f) + 14 * unit
            left = x + r + 5 * unit
            if left + wide > im.width:
                left = max(0, x - r - 5 * unit - wide)
            g.rounded_rectangle((left, y - r, left + wide, y + r), r / 2, fill=LABEL)
            g.text((left + 7 * unit, y), text, HALO, f, anchor="lm")
    return im


@dataclass
class Review:
    pictures: list
    question: str = ""
    marks: list = field(default_factory=list)
    overall: str = ""

    def on(self, i):
        return [(n, m) for n, m in enumerate(self.marks, 1) if m.picture == i]

    def save(self, out):
        """Write the marked copies and the review into a folder, and return the review as text."""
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
            marks, copy = self.on(i), None
            lines.append(f"\nImage {i + 1}: {p.path} ({p.image.width}×{p.image.height}){', picked' if p.picked else ''}")
            if marks:
                copy = os.path.join(out, f"{i + 1}-{os.path.splitext(p.name)[0]}-marked.png")
                paint(p.image.copy(), marks, unit=max(1.0, max(p.image.size) / 1100)).save(copy)
                lines.append(f"  Marked copy: {copy}")
            lines += [f"  {n}. {m.where()}: {m.note or '(no note, look at the marked copy)'}" for n, m in marks]
            data.append({"path": p.path, "size": p.image.size, "picked": p.picked, "marked": copy,
                         "marks": [{"number": n, "kind": m.kind, "points": [[round(x), round(y)] for x, y in m.points], "note": m.note} for n, m in marks]})
        if self.marks:
            lines.append("\nPositions are in the original image's pixels. The numbers match the marked copies.")
        text = "\n".join(lines).strip() + "\n"
        with open(os.path.join(out, "review.json"), "w") as f:
            json.dump({"question": self.question, "overall": self.overall, "images": data}, f, indent=1)
        with open(os.path.join(out, "review.txt"), "w") as f:
            f.write(text)
        return text
