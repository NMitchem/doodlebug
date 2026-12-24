import fcntl, itertools, json, math, os, pty, re, select, struct, subprocess, sys, termios, time

import pytest
from PIL import Image, ImageChops, ImageDraw, ImageFont

from doodlebug import __version__, cli, fonts, picker
from doodlebug.editor import Editor, recognize
from doodlebug.review import COVER, INK, Mark, Review, load, paint
from doodlebug.screen import clip
from doodlebug.things import Things


@pytest.fixture(autouse=True)
def nothing_is_kept(tmp_path, monkeypatch):
    """What a test sends must not end up among someone's own marked pictures."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))


@pytest.fixture
def shots(tmp_path):
    out = []
    for name, size in (("a.png", (400, 800)), ("b.png", (800, 400))):
        Image.new("RGB", size, (240, 240, 240)).save(tmp_path / name)
        out.append(str(tmp_path / name))
    return out


@pytest.fixture
def editor(shots):
    """One plain picture, on which there is nothing to find."""
    e = Editor(Review([load(shots[0])], "Is it right?"))
    e.resize(1000, 800)
    e.draw()
    return e


@pytest.fixture
def pair(shots):
    e = Editor(Review([load(p) for p in shots], "Which one?"), asked=True, can_hide=False)
    e.resize(1000, 800)
    e.draw()
    return e


BUTTON, CARD = (60, 300, 260, 360), (40, 240, 560, 420)


def screen():
    """An invented screen: a card with a title and a button that has a label."""
    im = Image.new("RGB", (800, 600), (255, 255, 255))
    g = ImageDraw.Draw(im)
    g.rectangle((CARD[0], CARD[1], CARD[2] - 1, CARD[3] - 1), fill=(236, 238, 242))
    g.rectangle((BUTTON[0], BUTTON[1], BUTTON[2] - 1, BUTTON[3] - 1), fill=(0, 110, 250))
    g.text((120, 318), "Buy now", (255, 255, 255), fonts.font(20))
    g.text((64, 256), "Two tickets to the lighthouse", (20, 20, 20), fonts.font(20))
    return im


@pytest.fixture
def app(tmp_path):
    screen().save(tmp_path / "app.png")
    e = Editor(Review([load(tmp_path / "app.png")]))
    e.resize(1000, 800)
    e.draw()
    return e


def at(e, x, y, i=0):
    return e.place(i, (x, y))


def drag(e, *points, i=0):
    e.press(*at(e, *points[0], i))
    for a, b in zip(points, points[1:]):
        for n in range(1, 9):
            e.move(*at(e, a[0] + (b[0] - a[0]) * n / 8, a[1] + (b[1] - a[1]) * n / 8, i))
    e.release(*at(e, *points[-1], i))
    e.draw()


def click(e, x, y, i=0):
    drag(e, (x, y), i=i)


def spot(e, what, value):
    """The middle of a button on screen."""
    x0, y0, x1, y1 = next(s[:4] for s in e.spots if s[4:] == (what, value))
    return (x0 + x1) / 2, (y0 + y1) / 2


def push(e, what, value):
    x, y = spot(e, what, value)
    e.press(x, y)
    e.release(x, y)
    e.draw()


def near(box, other, by=2):
    return all(abs(a - b) <= by for a, b in zip(box, other))


# ---- finding what is under the pointer

def test_a_click_finds_the_button_then_what_is_around_it():
    things = Things(screen())
    for x, y in ((160, 330), (70, 310), (250, 350)):                    # its label counts as the button
        assert near(things.at(x, y)[0], BUTTON)
    assert any(near(b, CARD) for b in things.at(160, 330)[1:])
    x0, y0, x1, y1 = things.at(100, 266)[0]
    assert 60 <= x0 <= 68 and x1 < 360 and y1 - y0 < 30                 # one line of text


def test_nothing_is_found_where_there_is_nothing():
    assert Things(screen()).at(700, 100) == [] and Things(Image.new("RGB", (300, 300), (9, 9, 9))).at(150, 150) == []
    assert Things(Image.effect_noise((300, 300), 90).convert("RGB")).at(150, 150) == []


@pytest.mark.parametrize("size, weight", [(18, 400), (28, 700), (44, 700), (72, 700)])
def test_a_click_on_a_letter_marks_its_word(size, weight):
    """Bold letters such as m, D and O look like filled shapes, and the hollow of a big C like empty space."""
    heavy = [ImageFont.truetype(p, size) for p in (fonts.MAC + "Supplemental/Arial Black.ttf", fonts.MAC + "Supplemental/Verdana Bold.ttf") if weight == 700 and size > 44 and os.path.exists(p)]
    for word, f in itertools.product(("Summary", "Checkout", "DOOM", "bold"), (fonts.font(size, weight), ImageFont.load_default(size), *heavy)):
        page = Image.new("RGB", (900, 300), (255, 255, 255))
        fonts.draw(ImageDraw.Draw(page), 100, 150, word, f, (22, 22, 24))
        things = Things(page)
        left, _, right, _ = ImageChops.invert(page).getbbox()
        for x in range(left + 3, right - 3, 3):
            found = things.at(x, 150 - size // 4)
            assert found and found[0][2] - found[0][0] > 0.85 * (right - left), (word, x, f.getname(), found)


def test_a_field_in_a_dark_button_is_not_the_hollow_of_a_letter():
    page = Image.new("RGB", (600, 200), (255, 255, 255))
    draw = ImageDraw.Draw(page)
    draw.rounded_rectangle((60, 60, 320, 116), 10, fill=(30, 30, 34))
    draw.rounded_rectangle((72, 70, 200, 106), 6, fill=(255, 255, 255))
    draw.rounded_rectangle((330, 60, 520, 116), 10, fill=(30, 30, 34))
    assert near(Things(page).at(130, 88)[0], (72, 70, 200, 106), 3)


def test_a_small_square_beside_others_is_still_a_thing():
    page = Image.new("RGB", (600, 200), (255, 255, 255))
    for i in range(4):
        ImageDraw.Draw(page).rectangle((40 + i * 34, 60, 40 + i * 34 + 23, 83), fill=[(200, 60, 60), (60, 160, 80), (60, 90, 200), (230, 170, 40)][i])
    things = Things(page)
    for i in range(4):
        x0, y0, x1, y1 = things.at(52 + i * 34, 72)[0]
        assert abs(x0 - (40 + i * 34)) <= 2 and abs(x1 - (63 + i * 34)) <= 2


@pytest.mark.parametrize("size", [(1, 1), (1, 400), (400, 1), (3, 3), (7000, 40)])
def test_any_size_of_picture_can_be_searched(size):
    things = Things(Image.effect_noise(size, 60).convert("RGB"))
    for x, y in ((0, 0), (size[0] - 1, size[1] - 1), (size[0] // 2, size[1] // 2)):
        assert all(0 <= a < c <= size[0] and 0 <= b < d <= size[1] for a, b, c, d in things.at(x, y))


def test_pointing_shows_what_a_click_would_mark(app):
    before = app.draw().tobytes()
    assert app.move(*at(app, 160, 330)) and app.draw().tobytes() != before
    assert not app.move(*at(app, 170, 335))                             # the same thing, so nothing to draw
    click(app, 160, 330)
    mark = app.review.marks[0]
    assert mark.kind == "box" and near(mark.box, BUTTON)
    click(app, 160, 330)                                                # again: what is around it
    assert len(app.review.marks) == 1 and near(mark.box, CARD)
    for _ in range(len(mark.around) - 1):
        click(app, 160, 330)
    assert near(mark.box, BUTTON)                                       # and round again


def test_clicking_a_marked_thing_again_later_selects_it(app):
    click(app, 160, 330)
    app.text("old")
    app.key("enter")
    click(app, 160, 330)
    assert len(app.review.marks) == 1 and app.typing is app.review.marks[0]
    app.key("clear")
    app.text("new")
    assert app.review.marks[0].note == "new"


def test_a_click_on_nothing_is_a_pin_or_finishes_a_note(app):
    click(app, 700, 100)
    assert app.review.marks[0].kind == "pin" and app.review.marks[0].points[0] == pytest.approx((700, 100), abs=0.01)
    app.text("empty here")
    click(app, 700, 500)
    assert len(app.review.marks) == 1 and app.typing is None


# ---- one pen

CIRCLE = [(200 + 90 * math.cos(t / 4), 300 + 80 * math.sin(t / 4)) for t in range(26)]


@pytest.mark.parametrize("stroke, kind", [
    ([(50, 60), (150, 260)], "box"), ([(150, 260), (50, 60)], "box"), ([(50, 300), (300, 306)], "arrow"), ([(200, 100), (195, 500)], "arrow"),
    (CIRCLE, "draw"), ([(50, 50), (300, 60), (60, 200), (300, 210)], "draw"), ([(50, 100), (120, 170), (200, 101), (280, 171), (350, 100)], "draw")])
@pytest.mark.parametrize("cell", [None, (14, 28)])
def test_the_stroke_says_what_it_is(stroke, kind, cell):
    fine = [(a[0] + (b[0] - a[0]) * n / 8, a[1] + (b[1] - a[1]) * n / 8) for a, b in zip(stroke, stroke[1:]) for n in range(9)]
    if cell:                                                            # as a terminal reports it that only knows cells
        fine = [((x // cell[0] + 0.5) * cell[0], (y // cell[1] + 0.5) * cell[1]) for x, y in fine]
    assert recognize(fine, 1.0, max(cell or (1, 1))) == kind


def test_a_wrong_guess_can_be_switched(editor):
    drag(editor, (50, 60), (150, 260))
    mark = editor.review.marks[0]
    assert (mark.kind, mark.where()) == ("box", "box from 50,60 to 150,260")
    editor.key("tab")
    assert mark.where() == "arrow from 50,60 to 150,260"
    editor.key("tab")
    assert mark.kind == "draw"
    editor.key("tab")
    assert mark.where() == "box from 50,60 to 150,260"


def test_positions_are_the_same_at_any_size(editor):
    for w, h in ((300, 300), (1000, 800), (2400, 1700)):
        editor.resize(w, h, w / 1000 + 0.5)
        drag(editor, (40, 80), (320, 700))
        assert editor.review.marks[-1].box == pytest.approx((40, 80, 320, 700), abs=0.01)
        editor.key("undo")


def test_positions_are_right_when_zoomed(editor):
    for _ in range(7):
        editor.wheel(*at(editor, 300, 700), up=True)
    assert editor.magnify > 2
    editor.draw()
    click(editor, 300, 700)
    assert editor.review.marks[0].points[0] == pytest.approx((300, 700), abs=0.01)
    editor.key("enter")
    assert editor.footer()[-1][1] == "zoom out"
    editor.key("escape")
    assert editor.magnify == 1.0 and editor.done is None


def test_drags_that_leave_the_picture_stop_at_its_edge(editor):
    editor.press(*at(editor, 100, 100))
    editor.release(5000, 5000)
    assert editor.review.marks[0].points[1] == (399, 799)
    editor.select(None)
    editor.press(1, 700)                            # beside the picture
    editor.release(1, 700)
    assert len(editor.review.marks) == 1


# ---- changing marks

def test_marks_are_moved_and_resized_and_stay_on_the_picture(editor):
    drag(editor, (100, 100), (200, 200))
    mark = editor.review.marks[0]
    drag(editor, (150, 200), (180, 250))                                # by its edge
    assert mark.box == pytest.approx((130, 150, 230, 250), abs=0.01)
    x, y = editor.handles(mark)[2]
    editor.press(x, y)
    editor.move(x + 30, y + 40)
    editor.release(x + 30, y + 40)
    s = editor.view(0)[0]
    assert mark.box == pytest.approx((130, 150, 230 + 30 / s, 250 + 40 / s), abs=0.01)
    x, y = editor.place(0, (180, 150))
    editor.press(x, y)
    editor.move(x - 5000, y - 5000)
    editor.release(x - 5000, y - 5000)
    assert mark.box[:2] == pytest.approx((0, 0), abs=0.01)
    editor.key("undo")
    editor.key("undo")
    assert editor.review.marks[0].box == pytest.approx((130, 150, 230, 250), abs=0.01)
    editor.key("undo")
    editor.key("undo")
    assert editor.review.marks == []


def test_a_corner_can_be_pulled_past_the_other(editor):
    drag(editor, (100, 100), (200, 200))
    x, y = editor.handles(editor.review.marks[0])[0]
    editor.press(x, y)
    for n in range(1, 11):
        editor.move(x + 20 * n, y + 20 * n)
    editor.release(x + 200, y + 200)
    s = editor.view(0)[0]
    assert editor.review.marks[0].box == pytest.approx((200, 200, 100 + 200 / s, 100 + 200 / s), abs=0.01)


def test_marks_are_removed_with_the_cross_or_the_keys(editor):
    for way in (lambda: push(editor, "do", "delete"), lambda: editor.key("delete"), lambda: editor.key("backspace"), lambda: editor.key("escape")):
        drag(editor, (10, 10), (100, 100))
        way()
        assert not editor.review.marks and not editor.typing
    drag(editor, (10, 10), (100, 100))
    editor.text("keep")
    editor.key("escape")
    assert editor.review.marks[0].note == "keep"
    editor.select(editor.review.marks[0])
    editor.key("delete")
    editor.key("undo")
    assert editor.review.marks[0].note == "keep"


def test_a_number_is_clicked_to_get_back_to_its_note(editor):
    drag(editor, (100, 100), (200, 200))
    editor.text("first")
    editor.key("enter")
    drag(editor, (250, 500), (350, 600))
    editor.key("enter")
    editor.draw()
    push(editor, "mark", editor.review.marks[0])
    assert editor.typing is editor.review.marks[0]


def test_common_notes_take_one_click(editor):
    drag(editor, (100, 100), (200, 200))
    push(editor, "verdict", "Bigger")
    assert editor.review.marks[0].note == "Bigger"
    assert not any(s[4] == "verdict" for s in editor.spots)             # they are only there while there is no note
    editor.text(" please")
    assert editor.review.marks[0].note == "Bigger please"


@pytest.mark.parametrize("size", [(1484, 1736, 1.55), (1260, 1820, 1.55), (500, 400, 1.0), (160, 90, 1.0)])
@pytest.mark.parametrize("box", [((0, 0), (799, 599)), ((2, 2), (60, 40)), ((740, 560), (799, 599)), ((300, 20), (500, 590))])
def test_the_note_is_on_screen_and_beside_its_mark(app, size, box):
    app.resize(*size)
    drag(app, *box)
    assert app.draw().size == size[:2]
    x0, y0, x1, y1 = next(s[:4] for s in app.spots if s[4] == "card")
    if size[0] < 1000:
        return
    assert x0 >= 0 and y0 >= app.bar and x1 <= size[0] and y1 <= size[1]
    a, b, c, d = app.frame(app.review.marks[0])
    if (c - a) * (d - b) < 0.3 * size[0] * size[1]:
        assert x1 <= a or x0 >= c or y1 <= b or y0 >= d


# ---- typing, sending and closing

def test_typing_is_always_a_note(editor):
    editor.text("bad")
    assert editor.review.overall == "bad"
    editor.key("enter")
    drag(editor, (10, 10), (100, 100))
    editor.text("two\nlines, ugh")
    editor.key("word")
    editor.key("enter")
    editor.text("day")
    assert editor.review.marks[0].note == "two lines," and editor.review.overall == "bad day" and not editor.done
    editor.key("enter")
    editor.key("enter")
    assert editor.done == "sent"


def test_q_closes_but_words_with_a_q_are_words(editor):
    editor.text("q")
    assert not editor.done and "again" in editor.footer()[0][1]
    editor.text("uite nice")
    assert editor.review.overall == "quite nice"
    editor.key("delete")
    editor.text("q")
    editor.text("q")
    assert editor.done == "cancelled"


@pytest.mark.parametrize("way", [lambda e: e.key("escape"), lambda e: push(e, "do", "close"), lambda e: e.text("q")])
def test_closing_with_marks_asks_first(editor, way):
    drag(editor, (10, 10), (100, 100))
    editor.key("enter")
    editor.draw()
    way(editor)
    assert not editor.done and "not sent" in editor.footer()[0][1]
    way(editor)
    assert editor.done == "cancelled"


def test_closing_with_nothing_to_lose_does_not_ask(editor):
    editor.key("escape")
    assert editor.done == "cancelled"


def test_an_agent_that_asked_can_be_told_that_it_is_fine(shots):
    e = Editor(Review([load(shots[0])], "All right?"), asked=True)
    e.resize(1000, 800)
    e.draw()
    push(e, "do", "send")
    assert e.done == "sent" and e.review.overall == "Looks good."


def test_sending_nothing_by_accident_is_caught(pair):
    pair.key("enter")
    assert not pair.done and "Pick" in pair.footer()[0][1]


def test_there_are_never_more_than_five_things_to_know(app, pair):
    seen = []
    for e in (app, pair):
        seen.append(e.footer())
        click(e, 160, 330)
        seen.append(e.footer())
        click(e, 160, 330)
        seen.append(e.footer())
        e.key("enter")
        seen.append(e.footer())
        e.text("fine")
        seen.append(e.footer())
        e.key("enter")
        e.wheel(500, 400, True)
        e.key("right")
        seen.append(e.footer())
    assert all(1 <= len(f) <= 5 and sum(len(k) + len(w) + 5 for k, w, _ in f) <= 106 for f in seen)


# ---- several pictures

def test_several_pictures_are_shown_together_and_picked(pair):
    assert set(pair.cells) == {0, 1}
    push(pair, "pick", 1)
    assert [p.picked for p in pair.review.pictures] == [False, True]
    pair.move(*at(pair, 200, 400, 0))
    pair.text(" ")                                                      # the one under the pointer
    assert [p.picked for p in pair.review.pictures] == [True, True]
    pair.key("undo")
    push(pair, "zoom", 0)
    assert set(pair.cells) == {0}
    pair.key("right")
    assert set(pair.cells) == {1}
    pair.key("escape")
    assert set(pair.cells) == {0, 1} and not pair.done


def test_marks_are_numbered_across_pictures(pair, tmp_path):
    drag(pair, (10, 10), (100, 100))
    pair.key("enter")
    drag(pair, (10, 10), (100, 100), i=1)
    pair.text("here")
    pair.key("enter")
    push(pair, "pick", 1)
    text = pair.review.save(tmp_path / "out")
    assert "Question: Which one?" in text and "Picked: image 2" in text
    assert "1. box from 10,10 to 100,100: (no note, look at the marked copy)" in text and "2. box from 10,10 to 100,100: here" in text
    data = json.loads((tmp_path / "out" / "review.json").read_text())
    assert [i["picked"] for i in data["images"]] == [False, True]
    marked = Image.open(data["images"][1]["marked"])
    assert marked.size == (800, 400) and INK in {c for _, c in marked.getcolors(1 << 20)}
    assert Image.open(pair.review.pictures[1].path).getcolors() == [(320000, (240, 240, 240))]          # the original is untouched


@pytest.mark.parametrize("n", [2, 3, 5])
@pytest.mark.parametrize("size", [(1484, 1736, 1.55), (1260, 1820, 1.55), (300, 200, 1.0), (40, 30, 1.0)])
def test_any_number_of_pictures_fits(shots, n, size):
    e = Editor(Review([load(shots[k % 2]) for k in range(n)]))
    e.resize(*size)
    assert e.draw().size == size[:2] and len(e.cells) == n
    for i, (x, y, w, h) in e.cells.items():
        assert x > -1 and y > -1 and x + w < size[0] + 1 and y + h < size[1] + 1


# ---- what the agent gets

def test_the_agent_gets_a_close_up_of_each_mark(app, tmp_path):
    click(app, 160, 330)
    app.text("Say the price")
    app.key("enter")
    drag(app, (600, 200), (600, 100))
    app.key("enter")
    text = app.review.save(tmp_path / "out")
    marks = json.loads((tmp_path / "out" / "review.json").read_text())["images"][0]["marks"]
    assert set(marks[0]) >= {"number", "kind", "points", "note", "box", "closeup"}
    box, arrow = (Image.open(m["closeup"]).convert("RGB") for m in marks)
    x0, y0, x1, y1 = marks[0]["box"]
    assert x1 - x0 < box.width < x1 - x0 + 60 and all(f"Close-up: {m['closeup']}" in text for m in marks)
    pad = (box.width - (x1 - x0)) // 2
    assert box.getpixel((pad + 10, pad + 5)) == (0, 110, 250) and INK not in {c for _, c in box.getcolors(1 << 20)}     # clean
    assert INK in {c for _, c in arrow.getcolors(1 << 20)}


def test_a_close_up_of_nearly_everything_is_left_out(editor, tmp_path):
    drag(editor, (5, 5), (390, 790))
    editor.review.save(tmp_path)
    assert json.loads((tmp_path / "review.json").read_text())["images"][0]["marks"][0]["closeup"] is None


def everything(folder):
    return b"".join(p.read_bytes() for p in folder.iterdir() if p.suffix != ".png").decode()


def test_hidden_parts_never_leave(app, tmp_path):
    click(app, 160, 330)
    push(app, "verdict", "hide")
    app.key("enter")
    drag(app, (30, 200), (500, 450))
    app.text("What is this?")
    text = app.review.save(tmp_path / "out")
    assert "app" not in text.replace(str(tmp_path), "") and str(tmp_path / "app.png") not in everything(tmp_path / "out")
    assert "covered a part" in text and "1. box from 30,200 to 500,450: What is this?" in text and "2." not in text
    blue = lambda path: any(c[2] > 200 and c[0] < 60 for _, c in Image.open(path).convert("RGB").getcolors(1 << 20))
    assert blue(tmp_path / "app.png") and not any(blue(p) for p in (tmp_path / "out").glob("*.png"))
    assert Image.open(tmp_path / "out" / "1-covered.png").getpixel((160, 330)) == COVER


def test_a_copied_picture_with_hidden_parts_is_replaced(tmp_path):
    screen().save(tmp_path / "clipboard.png")
    e = Editor(Review([load(tmp_path / "clipboard.png")]))
    e.review.marks.append(Mark("hide", 0, [BUTTON[:2], BUTTON[2:]]))
    text = e.review.save(tmp_path)
    assert str(tmp_path / "clipboard.png") in text and Image.open(tmp_path / "clipboard.png").getpixel((160, 330)) == COVER


def test_hiding_is_only_offered_when_the_agent_has_not_seen_it(pair, app):
    drag(pair, (10, 10), (100, 100))
    drag(app, (10, 10), (100, 100))
    assert not any(s[5] == "hide" for s in pair.spots) and any(s[5] == "hide" for s in app.spots)


def test_nothing_marked_says_so(editor, tmp_path):
    assert "no marks and no comment" in editor.review.save(tmp_path)


@pytest.mark.parametrize("kind, points", [("pin", [(0, 0)]), ("box", [(90, 90), (5, 5)]), ("arrow", [(5, 5), (5, 5)]), ("draw", [(1, 1), (50, 80), (99, 99)])])
def test_every_kind_draws_even_at_the_edges(kind, points):
    im = Image.new("RGB", (100, 100))
    paint(im, [(12, Mark(kind, 0, points, "a note"))], notes=True)
    assert INK in {c for _, c in im.getcolors(1 << 20)}


def test_a_box_goes_around_the_thing_and_not_over_it():
    im = Image.new("RGB", (400, 300))
    paint(im, [(1, Mark("box", 0, [(100, 100), (200, 200)]))])
    assert im.crop((100, 100, 200, 200)).getcolors() == [(10000, (0, 0, 0))]


def test_transparent_pictures_get_a_background(tmp_path):
    Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(tmp_path / "x.png")
    assert load(tmp_path / "x.png").image.getpixel((0, 0)) == (255, 255, 255)


def test_wide_letters_count_double():
    assert clip("日本語", 4) == "日本" and clip("abcdef", 3, end=True) == "def"


def test_ask_explains_itself_outside_rex(shots, monkeypatch):
    monkeypatch.delenv("REX_BLOCK", raising=False)
    with pytest.raises(SystemExit, match="needs Rex"):
        cli.ask([shots[0]])


def pictures(tmp_path, n):
    out = []
    for i in range(n):
        path = tmp_path / f"shot-{i}.png"
        Image.new("RGB", (300, 200 + 300 * (i % 2)), (40 * i % 255, 90, 160)).save(path)
        os.utime(path, (1000 * i, 1000 * i))
        out.append(str(path))
    return out


def test_the_newest_pictures_come_first_and_unreadable_folders_are_skipped(tmp_path):
    paths = pictures(tmp_path, 5)
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / ".hidden.png").write_bytes(b"")
    assert picker.newest([str(tmp_path), str(tmp_path / "none")], 3) == paths[:1:-1]


@pytest.mark.parametrize("size", [(1484, 1700), (700, 500), (200, 120)])
def test_choosing_a_recent_picture(tmp_path, size):
    paths = pictures(tmp_path, 9)
    p = picker.Picker(paths, now=20_000)
    p.resize(*size, 1.5)
    assert p.draw().size == size
    p.key("down")
    p.key("right")
    p.draw()
    x, y, w, h = p.box(p.at)
    assert p.bar - 1 < y and y + h <= size[1] + 1                       # it stays on screen
    p.press(x + w / 2, y + h / 2)
    assert p.done == [paths[p.at]]


def test_choosing_several_and_looking_again(tmp_path):
    paths = pictures(tmp_path, 4)
    p = picker.Picker(paths, look=lambda: paths[:1])
    p.resize(1000, 800, 1.0)
    p.text(" ")
    p.key("right")
    p.text(" ")
    p.key("enter")
    assert p.done == paths[:2]
    p = picker.Picker([], look=lambda: paths[:1])
    p.resize(1000, 800, 1.0)
    p.draw()
    p.key("enter")
    assert p.done is None and p.footer() == [("Esc", "close", "escape")]
    p.text("r")                                                         # copied one meanwhile
    assert p.done == paths[:1]


def test_a_broken_picture_does_not_stop_the_others(tmp_path):
    (tmp_path / "bad.png").write_text("not a picture")
    p = picker.Picker([str(tmp_path / "bad.png"), *pictures(tmp_path, 1)])
    p.resize(900, 600, 1.0)
    p.draw()
    p.text("q")
    assert p.done == []


def terminal(args, answer, then, size=(40, 100, 1000, 800)):
    """Run doodlebug in a pretend terminal that answers its questions, send it input, and return (exit code, output)."""
    pid, fd = pty.fork()
    if pid == 0:
        os.execv(sys.executable, [sys.executable, "-m", "doodlebug", *args])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", *size))
    out, end, todo, asked = b"", time.time() + 15, list(then), False
    while time.time() < end:
        try:
            if select.select([fd], [], [], 0.1)[0]:
                got = os.read(fd, 1 << 20)
                if not got:                         # it has ended (Linux raises instead)
                    break
                out += got
                if b"\x1b[?2026l" in got:           # say that the picture has arrived, as a terminal does
                    os.write(fd, b"\x1b_Gi=" + re.findall(rb"\x1b_Ga=T,i=(\d+)", out)[-1] + b";OK\x1b\\")
            elif asked and todo and b"\x1b[?2026l" in out:
                os.write(fd, todo.pop(0))
        except OSError:
            break
        if not asked and b"\x1b[c" in out:
            asked = os.write(fd, answer)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), out


YES = b"\x1b_Gi=31;OK\x1b\\\x1b[?1016;2$y\x1b[?62c"


def test_the_whole_program_with_a_mouse_in_pixels(shots, tmp_path, monkeypatch):
    monkeypatch.setenv("SSH_CONNECTION", "x")       # send pictures through the terminal, as over ssh
    press, release = b"\x1b[<0;500;420M", b"\x1b[<0;500;420m"
    code, out = terminal(["--out", str(tmp_path / "out"), "--quiet", shots[0]], YES, [b"\x1b[<35;480;400M" + press + release, "né".encode()[:2], "né".encode()[2:] + b"at", b"\r", b"\r"])
    assert code == 0 and b"state=blocked" in out and b"state=clear" in out and b"f=24,o=z" in out and b"\x1b[?1003h" in out
    mark = json.loads((tmp_path / "out" / "review.json").read_text())["images"][0]["marks"][0]
    e = Editor(Review([load(shots[0])]), asked=True, can_hide=False)    # 39 rows of 20 pixels, and the row of keys
    e.resize(1000, 780, 20 / 18)
    assert mark["note"] == "néat" and mark["points"][0] == pytest.approx(e.spot(0, 499, 419), abs=2)


def test_the_whole_program_with_a_mouse_in_cells(shots, tmp_path):
    click = b"\x1b[<0;50;21M\x1b[<0;50;21m"
    code, _ = terminal(["--out", str(tmp_path / "out"), "--quiet", shots[0]], YES.replace(b"1016;2", b"1016;0"), [click, b"\r", b"\r"])
    x, y = json.loads((tmp_path / "out" / "review.json").read_text())["images"][0]["marks"][0]["points"][0]
    e = Editor(Review([load(shots[0])]))
    e.resize(1000, 780, 20 / 18)
    assert code == 0 and (x, y) == pytest.approx(e.spot(0, 495, 410), abs=2)


def test_the_words_in_the_last_row_can_be_clicked(shots, tmp_path):
    click = lambda col, row: b"\x1b[<0;%d;%dM\x1b[<0;%d;%dm" % (col, row, col, row)
    keys = "type: a note   Delete: remove   Enter: done"
    marked = "click: mark it   drag: draw around it   type: a comment   Enter: send"
    code, _ = terminal(["--out", str(tmp_path / "out"), "--quiet", shots[0]], YES.replace(b"1016;2", b"1016;0"),
                       [click(50, 21), click(2 + keys.index("Enter"), 40), click(2 + marked.index("Enter"), 40)])
    assert code == 0 and len(json.loads((tmp_path / "out" / "review.json").read_text())["images"][0]["marks"]) == 1


def test_closing_it_exits_3_and_writes_nothing(shots, tmp_path):
    code, _ = terminal(["--out", str(tmp_path / "out"), "--quiet", shots[0]], YES, [b"\x1b"])
    assert code == cli.CANCELLED and not (tmp_path / "out").exists()


def test_a_terminal_without_pictures_is_told_so(shots):
    code, out = terminal([shots[0]], b"\x1b[?62c", [])
    assert code == 1 and b"can show pictures" in out


def test_mistakes_are_explained(tmp_path):
    (tmp_path / "x.txt").write_text("hi")
    run = lambda *a: subprocess.run([sys.executable, "-m", "doodlebug", *a], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert "No such file" in run("nope.png").stderr
    assert "cannot identify" in run(str(tmp_path / "x.txt")).stderr


def test_version():
    out = subprocess.run([sys.executable, "-m", "doodlebug", "--version"], capture_output=True, text=True).stdout
    assert out == f"doodlebug {__version__}\n"
