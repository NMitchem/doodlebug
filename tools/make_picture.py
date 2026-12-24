# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=11"]
# ///
"""Draw assets/demo.png: an invented app screen, marked up with doodlebug's own code.  uv run tools/make_picture.py"""
import os, sys

from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
from doodlebug import fonts
from doodlebug.editor import BACK, Editor
from doodlebug.review import Picture, Review

W, H, U, ROW = 1400, 1010, 1.4, 30
INKS = (22, 22, 24), (110, 110, 116)


def text(g, x, y, words, size, ink=INKS[0], weight=400, right=False):
    f = fonts.font(size, weight)
    fonts.draw(g, x - fonts.width(words, f) if right else x, y, words, f, ink)


# An invented checkout page, with a few things wrong with it.
shot = Image.new("RGB", (1500, 960), (255, 255, 255))
g = ImageDraw.Draw(shot)
g.rectangle((0, 0, 1500, 84), fill=(247, 247, 249))
text(g, 60, 54, "Fernhill Outdoor", 28, weight=700)
for x, words in ((1090, "Shop"), (1210, "Orders"), (1350, "Help")):
    text(g, x, 53, words, 22, INKS[1])
text(g, 60, 190, "Checkout", 56, weight=700)
for i, (what, note, price) in enumerate([("Trail shoes", "Size 42, green", "$120.00"), ("Wool socks", "3 pairs", "$18.00"), ("Shipping", "3 to 5 days", "$0.00")]):
    y = 250 + i * 150
    g.rounded_rectangle((60, y, 880, y + 126), 18, fill=(244, 245, 248))
    g.rounded_rectangle((84, y + 24, 162, y + 102), 12, fill=[(118, 160, 122), (222, 160, 92), (120, 150, 205)][i])
    text(g, 190, y + 58, what, 28, weight=600)
    text(g, 190, y + 94, note, 21, INKS[1])
    text(g, 850, y + 74, price, 28, right=True)
g.rounded_rectangle((960, 250, 1440, 640), 22, fill=(244, 245, 248))
text(g, 1000, 312, "Summary", 30, weight=700)
for i, (what, price) in enumerate([("Items", "$138.00"), ("Tax", "$11.04"), ("Total", "$149.04")]):
    text(g, 1000, 376 + i * 52, what, 24, INKS[i < 2], 700 if i == 2 else 400)
    text(g, 1400, 376 + i * 52, price, 24, INKS[i < 2], 700 if i == 2 else 400, right=True)
g.rounded_rectangle((1000, 540, 1400, 604), 14, fill=(0, 122, 255))
text(g, 1136, 582, "Place order", 26, (255, 255, 255), 600)
text(g, 60, 800, "Free returns for 30 days. Questions? Write to us any time.", 22, INKS[1])

e = Editor(Review([Picture("checkout.png", shot)], "Is this checkout page ready?"), asked=True, can_hide=False)
e.resize(W, H - ROW, U)
e.draw()


def do(note, *points):
    """Mark something as a person would, with the mouse."""
    points = [e.place(0, p) for p in points]
    e.press(*points[0])
    e.move(*points[-1])
    e.release(*points[-1])
    e.draw()
    if note:
        e.text(note)
        e.key("enter")
        e.draw()


do("Say Free", (810, 616))
do("Link to the contact form", (500, 880), (500, 818))
do("", (1200, 572))
e.over = None
pane = Image.new("RGB", (W, H), BACK)
pane.paste(e.draw(), (0, 0))
g, x = ImageDraw.Draw(pane), 14
f = fonts.font(18, 500)
for key, words, _ in e.footer():
    fonts.draw(g, x, H - 11, key + ": ", f, (200, 200, 202))
    fonts.draw(g, x + fonts.width(key + ": ", f), H - 11, words, f, (135, 135, 139))
    x += fonts.width(f"{key}: {words}", f) + 28
pane.save(os.path.join(ROOT, "assets", "demo.png"), optimize=True)
