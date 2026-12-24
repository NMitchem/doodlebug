# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=11"]
# ///
"""Draw assets/demo.png: an invented app screen, marked up with inkback's own code.  uv run tools/make_picture.py"""
import os, sys

from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
from inkback.editor import BACK, Editor
from inkback.review import Picture, Review, font

shot = Image.new("RGB", (1179, 1560), (245, 245, 247))
g = ImageDraw.Draw(shot)
g.text((80, 90), "Checkout", (20, 20, 20), font(96))
for i, (what, price) in enumerate([("Running shoes", "$120.00"), ("Socks, 3 pack", "$18.00"), ("Shipping", "$0.00")]):
    y = 270 + i * 220
    g.rounded_rectangle((60, y, 1119, y + 180), 30, fill=(255, 255, 255))
    g.text((110, y + 60), what, (30, 30, 30), font(54))
    g.text((880, y + 60), price, (90, 90, 90), font(54))
g.rounded_rectangle((60, 1250, 1179, 1410), 40, fill=(0, 122, 255))
g.text((400, 1290), "Place order", (255, 255, 255), font(72))

e = Editor(Review([Picture("checkout.png", shot)], "Is this ready to ship?"))
e.resize(1300, 940, 1.3)
at = lambda x, y: (x * e.view[0] + e.view[1], y * e.view[0] + e.view[2])


def mark(a, b, note, tool="b"):
    e.key("enter") if e.typing else None
    e.text(tool)
    e.press(*at(*a))
    e.release(*at(*b))
    e.text(note)


mark((990, 1225), (1178, 1435), "Button runs off the edge")
mark((980, 790), (980, 790), "Say Free")
mark((330, 1110), (560, 920), "Too much space here", "a")
pane = Image.new("RGB", (1300, 1040), BACK)
pane.paste(e.draw(), (0, 34))
g = ImageDraw.Draw(pane)
g.text((14, 17), e.header()[0][0], (240, 240, 240), font(20), anchor="lm")
g.text((14, 994), e.footer()[0].replace("▏", "|"), (240, 240, 240), font(20), anchor="lm")
g.text((14, 1022), e.footer()[1], (140, 140, 140), font(18), anchor="lm")
pane.save(os.path.join(ROOT, "assets", "demo.png"))
