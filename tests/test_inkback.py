import fcntl, json, os, pty, re, select, struct, subprocess, sys, termios, time

import pytest
from PIL import Image

from inkback import cli, picker
from inkback.editor import Editor
from inkback.review import INK, Mark, Picture, Review, load, paint
from inkback.screen import clip


@pytest.fixture
def shots(tmp_path):
    out = []
    for name, size in (("a.png", (400, 800)), ("b.png", (800, 400))):
        Image.new("RGB", size, (240, 240, 240)).save(tmp_path / name)
        out.append(str(tmp_path / name))
    return out


@pytest.fixture
def editor(shots):
    e = Editor(Review([load(p) for p in shots], "Which one?"))
    e.resize(1000, 800)
    return e


def at(e, x, y):
    s, dx, dy = e.view
    return x * s + dx, y * s + dy


def drag(e, a, b):
    e.press(*at(e, *a))
    e.move(*at(e, *b))
    e.release(*at(e, *b))


def test_a_click_is_a_pin_and_a_drag_is_a_box(editor):
    drag(editor, (100, 200), (101, 200))
    editor.text("too small")
    drag(editor, (50, 60), (150, 260))
    a, b = editor.review.marks
    assert (a.kind, a.where(), a.note) == ("pin", "at 100,200", "too small")
    assert (b.kind, b.where()) == ("box", "box from 50,60 to 150,260")


def test_positions_are_the_same_at_any_size(editor):
    for w, h in ((300, 200), (1000, 800), (2400, 1700)):
        editor.resize(w, h)
        drag(editor, (40, 80), (320, 700))
        (x0, y0), (x1, y1) = editor.review.marks[-1].points
        assert (x0, y0, x1, y1) == pytest.approx((40, 80, 320, 700), abs=0.01)


def test_positions_are_right_when_zoomed(editor):
    editor.wheel(*at(editor, 300, 700), up=True)
    for _ in range(6):
        editor.wheel(*at(editor, 300, 700), up=True)
    assert editor.view[0] > 2
    x, y = at(editor, 300, 700)
    assert editor.inside(x, y)
    editor.press(x, y)
    editor.release(x, y)
    assert editor.review.marks[0].points[0] == pytest.approx((300, 700), abs=0.01)
    editor.key("enter")
    editor.text("0")
    assert editor.view[0] == 1.0


def test_drags_that_leave_the_picture_stop_at_its_edge(editor):
    editor.press(*at(editor, 100, 100))
    editor.release(5000, 5000)
    assert editor.review.marks[0].points[1] == (399, 799)
    editor.press(1, 1)                              # beside the picture
    editor.release(1, 1)
    assert len(editor.review.marks) == 1


def test_letters_are_a_note_while_typing_and_commands_otherwise(editor):
    editor.text("a")
    assert editor.tool == "arrow"
    drag(editor, (10, 10), (100, 100))
    editor.text("bad quality, ugh")
    editor.key("word")
    editor.key("enter")
    assert editor.review.marks[0].note == "bad quality," and editor.tool == "arrow" and not editor.done
    editor.key("enter")
    assert editor.done == "sent"


def test_escape_on_a_new_mark_takes_it_back(editor):
    drag(editor, (10, 10), (100, 100))
    editor.key("escape")
    assert not editor.review.marks and not editor.typing
    drag(editor, (10, 10), (100, 100))
    editor.text("keep")
    editor.key("escape")
    assert editor.review.marks[0].note == "keep"


def test_clicking_a_number_edits_its_note(editor):
    drag(editor, (100, 100), (200, 200))
    editor.text("old")
    editor.key("enter")
    editor.press(*at(editor, 100, 100))
    editor.release(*at(editor, 100, 100))
    editor.key("clear")
    editor.text("new")
    assert [m.note for m in editor.review.marks] == ["new"]


def test_closing_with_marks_asks_first(editor):
    drag(editor, (10, 10), (100, 100))
    editor.key("enter")
    editor.text("q")
    assert not editor.done and "1 mark," in editor.footer()[0]
    editor.text("b")
    editor.text("q")
    assert not editor.done
    editor.text("q")
    assert editor.done == "cancelled"


def test_pasted_lines_stay_in_one_note(editor):
    drag(editor, (10, 10), (100, 100))
    editor.text("two\nlines")
    assert editor.review.marks[0].note == "two lines"


def test_fast_typing_after_g_is_all_kept(editor):
    editor.text("gbetter than before")
    assert editor.review.overall == "better than before" and editor.tool == "box"


def test_marks_are_numbered_across_images(editor, tmp_path):
    drag(editor, (10, 10), (100, 100))
    editor.key("enter")
    editor.key("right")
    drag(editor, (10, 10), (100, 100))
    editor.text("here")
    editor.key("enter")
    editor.text("p")
    text = editor.review.save(tmp_path / "out")
    assert "Question: Which one?" in text and "Picked: image 2" in text
    assert "1. box from 10,10 to 100,100: (no note, look at the marked copy)" in text and "2. box from 10,10 to 100,100: here" in text
    data = json.loads((tmp_path / "out" / "review.json").read_text())
    assert [i["picked"] for i in data["images"]] == [False, True]
    marked = Image.open(data["images"][1]["marked"])
    assert marked.size == (800, 400) and INK in {c for _, c in marked.getcolors(1 << 20)}
    assert Image.open(editor.review.pictures[1].path).getcolors() == [(320000, (240, 240, 240))]        # the original is untouched


def test_nothing_marked_says_so(editor, tmp_path):
    assert "no marks and no comment" in editor.review.save(tmp_path)


@pytest.mark.parametrize("kind, points", [("pin", [(0, 0)]), ("box", [(90, 90), (5, 5)]), ("arrow", [(5, 5), (5, 5)]), ("draw", [(1, 1), (50, 80), (99, 99)])])
def test_every_kind_draws_even_at_the_edges(kind, points):
    im = paint(Image.new("RGB", (100, 100)), [(12, Mark(kind, 0, points, "a note"))], notes=True)
    assert INK in {c for _, c in im.getcolors(1 << 20)}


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
    assert -1 < y and y + h <= size[1] + 1                              # it stays on screen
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
    assert p.done is None and "no recent" in p.header()[0][0]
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
    """Run inkback in a pretend terminal that answers its questions, send it input, and return (exit code, output)."""
    pid, fd = pty.fork()
    if pid == 0:
        os.execv(sys.executable, [sys.executable, "-m", "inkback", *args])
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", *size))
    out, end, todo, asked = b"", time.time() + 15, list(then), False
    while time.time() < end:
        try:
            if select.select([fd], [], [], 0.1)[0]:
                got = os.read(fd, 1 << 20)
                if not got:                         # it has ended (Linux raises instead)
                    break
                out += got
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
    code, out = terminal(["--out", str(tmp_path / "out"), "--quiet", shots[0]], YES, [press + release, "né".encode()[:2], "né".encode()[2:] + b"at", b"\r", b"\r"])
    assert code == 0 and b"state=blocked" in out and b"state=clear" in out and b"f=24,o=z" in out
    mark = json.loads((tmp_path / "out" / "review.json").read_text())["images"][0]["marks"][0]
    s = 740 / 800                                   # 37 rows of 20 pixels for an 800 pixel picture
    assert mark["note"] == "néat" and mark["points"][0] == pytest.approx([(500 - (1000 - 400 * s) / 2) / s, 400 / s], abs=1)


def test_the_whole_program_with_a_mouse_in_cells(shots, tmp_path):
    click = b"\x1b[<0;50;21M\x1b[<0;50;21m"
    code, _ = terminal(["--out", str(tmp_path / "out"), "--quiet", shots[0]], YES.replace(b"1016;2", b"1016;0"), [click, b"\r", b"\r"])
    x, y = json.loads((tmp_path / "out" / "review.json").read_text())["images"][0]["marks"][0]["points"][0]
    assert code == 0 and x == pytest.approx(200, abs=12) and y == pytest.approx(421, abs=12)


def test_closing_it_exits_3_and_writes_nothing(shots, tmp_path):
    code, _ = terminal(["--out", str(tmp_path / "out"), "--quiet", shots[0]], YES, [b"q"])
    assert code == cli.CANCELLED and not (tmp_path / "out").exists()


def test_a_terminal_without_pictures_is_told_so(shots):
    code, out = terminal([shots[0]], b"\x1b[?62c", [])
    assert code == 1 and b"can show pictures" in out


def test_mistakes_are_explained(tmp_path):
    (tmp_path / "x.txt").write_text("hi")
    run = lambda *a: subprocess.run([sys.executable, "-m", "inkback", *a], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert "No such file" in run("nope.png").stderr
    assert "cannot identify" in run(str(tmp_path / "x.txt")).stderr
