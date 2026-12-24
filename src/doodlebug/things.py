"""What is under the pointer: a word, a button, a card. Found from the pixels alone.

A thing is a box whose four sides cross nothing: along each side the color doesn't change. Starting from the pointer, a box
grows until that is true. Growing on past the empty space around it gives the next thing, the one that holds the first."""
from PIL import Image, ImageChops

STEPS = 7, 22                   # a change of color between neighbors that counts, out of 255: first strict, then for photos and shadows
LONG = 3000                     # a bigger picture is searched at half size, a third, ...


class Things:
    """All the things in a picture. Asking what is at a point takes about a millisecond."""

    def __init__(self, image):
        by = max(1, -(-max(image.size) // LONG))
        small = image.reduce(by) if by > 1 else image
        self.by, self.size, self.maps = by, image.size, [Edges(small, step) for step in STEPS]

    def at(self, x, y):
        """The boxes around a point of the picture, the smallest first, in the picture's own pixels. Empty if there are none."""
        n, (w, h) = self.by, self.size
        found = [(m, got) for m in self.maps for got in [m.around(int(x / n), int(y / n))] if got]
        if found:
            got = found[0][1]
            # A button's label stands for the button, which may only show with one of the two maps.
            got = next((boxes[k:] for m, boxes in found for k, b in enumerate(boxes) if any(m.hugs(b, a) for a in (got[0], *boxes[:k]))), got)
            return [(max(0, a * n), max(0, b * n), min(w, (c + 1) * n), min(h, (d + 1) * n)) for a, b, c, d in got]
        return []


class Edges:
    """Where the color changes in a picture, kept so that asking whether a line crosses anything is one search in memory."""

    def __init__(self, small, step):
        self.small = small
        self.w, self.h = small.size
        self.same = 5 if step == STEPS[0] else 1.5 * step
        self.unit = max(1.0, max(small.size) / 1400)    # screenshots of dense screens have bigger letters and gaps
        # "Across" marks pixels unlike the one to their left, "down" those unlike the one above, turned so that a column is a row.
        self.across = changes(small, step)
        self.down = changes(small.transpose(Image.Transpose.TRANSPOSE), step)

    def row(self, y, x0, x1):
        return self.across.find(b"\xff", y * self.w + x0 + 1, y * self.w + x1 + 1) < 0

    def column(self, x, y0, y1):
        return self.down.find(b"\xff", x * self.h + y0 + 1, x * self.h + y1 + 1) < 0

    def close(self, x0, y0, x1, y1):
        """The smallest box around this one whose sides cross nothing, or None if that is the whole picture."""
        while True:
            still = True
            while not self.row(y0, x0, x1):
                y0, still = y0 - 1, False
                if y0 < 0:
                    return None
            while not self.row(y1, x0, x1):
                y1, still = y1 + 1, False
                if y1 >= self.h:
                    return None
            while not self.column(x0, y0, y1):
                x0, still = x0 - 1, False
                if x0 < 0:
                    return None
            while not self.column(x1, y0, y1):
                x1, still = x1 + 1, False
                if x1 >= self.w:
                    return None
            if still:
                return x0, y0, x1, y1

    def leak(self, box):
        """The side that crosses something so softly that no single step shows it, such as a rounded corner, or None."""
        x0, y0, x1, y1 = box
        lines = (x0, y0, x0 + 1, y1 + 1), (x0, y0, x1 + 1, y0 + 1), (x1, y0, x1 + 1, y1 + 1), (x0, y1, x1 + 1, y1 + 1)
        worst = [max(b - a for a, b in self.small.crop(line).getextrema()) for line in lines]
        return worst.index(max(worst)) if max(worst) >= 3 * self.same else None

    def gaps(self, box):
        """How far each side can move out before the box meets something: left, up, right, down. None past the edge of the picture."""
        x0, y0, x1, y1 = box
        return [self.toward(self.across, self.w, self.column, x0, y0, y1, -1), self.toward(self.down, self.h, self.row, y0, x0, x1, -1),
                self.toward(self.across, self.w, self.column, x1, y0, y1, 1), self.toward(self.down, self.h, self.row, y1, x0, x1, 1)]

    @staticmethod
    def toward(marks, long, clear, at, a, b, way):
        """Both ends of a moving side draw a line, and the side itself sweeps between them. Any of the three can meet something."""
        limit = None
        for line in {a, b}:
            if way < 0:
                hit = marks.rfind(b"\xff", line * long + 1, line * long + at + 1)
                hit = hit - line * long - 1 if hit >= 0 else None
                limit = hit if limit is None else limit if hit is None else max(limit, hit)
            else:
                hit = marks.find(b"\xff", line * long + at + 1, (line + 1) * long)
                hit = hit - line * long if hit >= 0 else None
                limit = hit if limit is None else limit if hit is None else min(limit, hit)
        end = limit if limit is not None else -1 if way < 0 else long
        i = at + way
        while i != end and 0 <= i < long:
            if not clear(i, a, b):
                return abs(i - at)
            i += way
        return abs(end - at) if limit is not None else None

    def trim(self, box):
        """Without the empty margin inside its sides."""
        x0, y0, x1, y1 = box
        while y0 < y1 and self.row(y0 + 1, x0, x1):
            y0 += 1
        while y1 > y0 and self.row(y1 - 1, x0, x1):
            y1 -= 1
        while x0 < x1 and self.column(x0 + 1, y0, y1):
            x0 += 1
        while x1 > x0 and self.column(x1 - 1, y0, y1):
            x1 -= 1
        return x0, y0, x1, y1

    def around(self, x, y):
        """The same in this picture's pixels."""
        x, y, u = min(self.w - 1, max(0, x)), min(self.h - 1, max(0, y)), self.unit
        box, out, across = (x, y, x, y), [], 0
        beside = self.gaps(box)
        first = min((g * (1.6 if side % 2 else 1) for side, g in enumerate(beside) if g is not None), default=0)
        for _ in range(400):
            # Up and down count for more: words on one line belong together sooner than lines do.
            near = min(((g * (1.6 if side % 2 else 1), side, g) for side, g in enumerate(self.gaps(box)) if g is not None), default=None)
            inner, grown = self.trim(box), list(box)
            high, wide = inner[3] - inner[1], inner[2] - inner[0]
            if min(high, wide) > 5 * u and high < 12 * wide and inner[0] - 2 <= x <= inner[2] + 2 and inner[1] - 2 <= y <= inner[3] + 2:
                # A big bold letter can pass for a filled shape. But the next letter is right beside it, and nothing is inside it,
                # or only the hollow of an o, where what is behind the letter shows.
                letter = near is not None and near[2] < 0.3 * high and high < 90 * u and (
                    not out or len(out) == 1 and wide < 1.5 * high and self.hollow(out[0], inner))
                if letter:
                    out.clear()
                shape = not letter and self.shape(inner)
                if shape or near is None or near[0] >= max(4 * u, 0.6 * min(high, wide, 60 * u)):
                    side = self.leak(box)
                    if side is not None:
                        near = 0, side, 1               # not all the way around yet
                    # In the open, far from everything, only a button or a card around the point counts. The hollow of a big letter
                    # is not the open: there is something on three sides.
                    elif out or shape or high * wide < 0.4 * self.w * self.h and (
                            first <= 12 * u or high < 160 * u and sum(g is not None and g < 0.8 * high for g in beside) > 2):
                        tall = out[0][3] - out[0][1] if len(out) == 1 and not shape and not self.shape(out[0]) else 0
                        if self.keep(out, inner):
                            if high < 1.6 * tall and across < 0.9 * tall:
                                del out[0]              # it was only a word of this line
                            across = 0
            if near is None or len(out) == 4:
                break
            _, side, gap = near
            across = max(across, gap)
            grown[side] += gap if side > 1 else -gap
            if grown[0] < 0 or grown[1] < 0 or grown[2] >= self.w or grown[3] >= self.h:
                break
            box = self.close(*grown)
            if box is None:
                break
        if len(out) > 1 and out[1][3] - out[1][1] < 90 * u and not self.shape(out[1]) and self.hollow(out[0], out[1]):
            del out[0]                              # its letters touch, so the o was never seen on its own
        return out

    def hollow(self, box, around):
        """Whether a box is the hollow of a letter: it lies on the letter, and what is behind the letter shows in it."""
        x0, y0, x1, y1 = box
        return self.alike(((x0 + x1) // 2, (y0 + y1) // 2), around[:2]) and not self.alike((x0, y0), around[:2])

    def hugs(self, box, label):
        """Whether a box is a button or a tag around these words."""
        wide, high = label[2] - label[0], label[3] - label[1]
        inside = box != label and box[0] <= label[0] and box[1] <= label[1] and box[2] >= label[2] and box[3] >= label[3]
        return inside and box[3] - box[1] < 4.2 * high and box[2] - box[0] < wide + 14 * high and self.shape(box) and not self.shape(label)

    def alike(self, a, b):
        return max(abs(m - n) for m, n in zip(self.small.getpixel(a), self.small.getpixel(b))) < self.same

    def shape(self, box):
        """A filled or outlined shape, such as a button or a card, and not letters: its color reaches all four sides."""
        x0, y0, x1, y1 = box
        w, h = x1 - x0, y1 - y0
        if min(w, h) < 14 * self.unit:
            return False
        def differs(deep, parts):
            spots = [q for f in parts for q in ((x0 + deep, y0 + h * f), (x1 - deep, y0 + h * f), (x0 + w * f, y0 + deep), (x0 + w * f, y1 - deep))]
            return all(not self.alike((int(a), int(b)), (x0, y0)) for a, b in spots)
        edge = [d for d in (1, 2, 3) if differs(d, (0.3, 0.5, 0.7))]
        return bool(edge) or differs(3, (0.5,)) and differs(min(w, h) * 0.2, (0.5,))

    def keep(self, out, box):
        area = lambda b: (b[2] - b[0]) * (b[3] - b[1])
        if area(box) > 0.8 * self.w * self.h or max(b - a for a, b in self.small.crop(box).getextrema()) < 24:
            return                                          # the whole picture, or only a shadow
        if not out or area(box) > 1.3 * area(out[-1]):
            out.append(box)
            return True


def changes(image, step):
    """255 where a pixel differs from its left neighbor in any color, else 0, as bytes."""
    moved = Image.new("RGB", image.size)
    moved.paste(image, (1, 0))
    moved.paste(image.crop((0, 0, 1, image.height)), (0, 0))
    r, g, b = ImageChops.difference(image, moved).split()
    most = ImageChops.lighter(ImageChops.lighter(r, g), b)
    return most.point([255 if v >= step else 0 for v in range(256)]).tobytes()
