"""The terminal: pictures out through the kitty graphics protocol, clicks and keys in."""
import base64, codecs, fcntl, os, re, select, signal, struct, sys, termios, time, tty, unicodedata, zlib
from multiprocessing import shared_memory

from .editor import BACK

TOKEN = re.compile(rb"\x1b_G([^\x1b]*)\x1b\\|\x1b\[<(\d+);(-?\d+);(-?\d+)([Mm])|\x1b\[200~(.*?)\x1b\[201~|\x1b[\[O]([0-9;?$]*)([A-Za-z~])|(\x1b)|([\x00-\x1f\x7f])|([^\x00-\x1f\x7f\x1b]+)", re.S)
CUT_OFF = re.compile(rb"\x1b(_[^\x1b]*\x1b?|\[200~.*|\[[<0-9;?$]*|O)?$", re.S)       # an escape sequence whose end hasn't arrived yet
KEYS = {b"\r": "enter", b"\n": "enter", b"\t": "tab", b"\x7f": "backspace", b"\x08": "backspace", b"\x03": "quit", b"\x1a": "undo", b"\x15": "clear", b"\x17": "word"}
PAGES = {b"3": "delete"}
ARROWS = {b"A": "up", b"B": "down", b"C": "right", b"D": "left"}


def status(state, message=""):
    """Tell the terminal what this program is waiting for (OSC 7501), so its tab can show it."""
    if state == "clear":
        return b"\x1b]7501;state=clear\x1b\\"
    text = base64.b64encode("".join(c for c in message if c.isprintable()).encode()[:200]).decode()
    return f"\x1b]7501;state={state}:kind=question:app=doodlebug:msg={text}\x1b\\".encode()


def width(c):
    return 0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1


def clip(text, cols, end=False):
    """As much of the text as fits, from the start or from the end."""
    out, used = [], 0
    for c in reversed(text) if end else text:
        used += width(c)
        if used > cols:
            break
        out.append(c)
    return "".join(reversed(out) if end else out)


class Screen:
    def __init__(self, fd, out):
        self.fd, self.out, self.n, self.shown, self.names = fd, out, 0, 0, {}
        self.decode = codecs.getincrementaldecoder("utf-8")("ignore").decode
        self.held, self.sent = b"", None
        got = self.ask(b"\x1b_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\\x1b[?1016$p\x1b[c")
        self.pictures = b"_Gi=31;OK" in got
        self.pixels = bool(re.search(rb"\?1016;[1-4]\$y", got))         # the mouse can be reported in pixels
        self.shared = not os.environ.get("SSH_CONNECTION") and sys.version_info >= (3, 13)

    def write(self, data):
        view = memoryview(data)
        while view:
            view = view[os.write(self.out, view):]

    def ask(self, question):
        self.write(question)
        got, end = b"", time.monotonic() + 1.5
        while time.monotonic() < end and not re.search(rb"\x1b\[\?[\d;]*c", got):
            if select.select([self.fd], [], [], 0.05)[0]:
                got += os.read(self.fd, 4096)
        return got

    def start(self, message):
        self.write(b"\x1b[?1049h\x1b[?25l\x1b[?2004h\x1b[?1003h\x1b[?1006h" + (b"\x1b[?1016h" if self.pixels else b"") + status("blocked", message))

    def stop(self):
        for m in self.names.values():
            self.unlink(m)
        self.write(b"\x1b_Ga=d,d=A,q=2\x1b\\" + (b"\x1b[?1016l" if self.pixels else b"") + b"\x1b[?1006l\x1b[?1003l\x1b[?2004l\x1b[?25h\x1b[?1049l" + status("clear"))

    def fit(self, editor):
        rows, cols, w, h = struct.unpack("HHHH", fcntl.ioctl(self.out, termios.TIOCGWINSZ, b"\0" * 8))
        cell = (w / cols, h / rows) if w and h else (8, 16)
        size = rows, cols, *cell
        if getattr(self, "size", None) == size:
            return False
        self.size, self.rows, self.cols, self.cell = size, rows, cols, cell
        editor.grain = 1.0 if self.pixels else max(cell)
        editor.resize(round(cols * cell[0]), round((rows - 1) * cell[1]), max(1.0, cell[1] / 18))
        return True

    # ---- out

    def draw(self, editor):
        im = editor.draw()
        self.n += 1
        new = 1 + self.n % 2
        head = f"a=T,i={new},p=1,s={im.width},v={im.height},c={self.cols},r={self.rows - 1},z=-1,C=1".encode()
        if self.shared:
            data = im.convert("RGBA").tobytes()
            m = shared_memory.SharedMemory(name=f"ib{os.getpid()}-{self.n}", create=True, size=len(data), track=False)
            m.buf[:len(data)] = data
            m.close()
            self.names[new] = m
            image = b"\x1b_G%s,f=32,t=s;%s\x1b\\" % (head, base64.b64encode(b"/" + m.name.lstrip("/").encode()))
        else:
            data = base64.b64encode(zlib.compress(im.tobytes(), 1))
            parts = [data[i:i + 4096] for i in range(0, len(data), 4096)]
            image = b"".join(b"\x1b_G%sm=%d;%s\x1b\\" % (head + b",f=24,o=z," if i == 0 else b"", i < len(parts) - 1, p) for i, p in enumerate(parts))
        gone = b"\x1b_Ga=d,d=I,i=%d,q=2\x1b\\" % self.shown if self.shown else b""
        self.write(b"\x1b[?2026h" + self.words(editor) + b"\x1b[1;1H" + image + gone + b"\x1b[?2026l")
        self.shown, self.sent = new, time.monotonic()

    def words(self, editor):
        """The last row: what can be done now. Each part can also be clicked."""
        back, room, col, self.parts = "\x1b[48;2;%d;%d;%dm" % BACK, self.cols - 2, 2, []
        parts = editor.footer()
        size = lambda ps: sum(sum(map(width, f"{k}: {w}" if k else w)) + 3 for k, w, _ in ps) - 3
        while len(parts) > 2 and size(parts) > room:            # the first says how to start, and the last how to stop
            del parts[min(2, len(parts) - 2)]
        out = [f"\x1b[{row};1H{back}\x1b[2K" for row in range(1, self.rows + 1)]
        out.append(" ")
        for key, words, action in parts:
            text = clip(f"{key}: {words}" if key else words, self.cols - col)
            self.parts.append((col, col + sum(map(width, text)), action))
            col += sum(map(width, text)) + 3
            if key:
                out.append("\x1b[38;2;200;200;202m" + text[:len(key)] + "\x1b[38;2;135;135;139m" + text[len(key):] + "   ")
            else:
                out.append("\x1b[38;2;255;184;77m" + text)
        return ("".join(out) + "\x1b[0m").encode()

    def unlink(self, m):
        try:
            m.unlink()
        except OSError:
            pass

    def reply(self, text):
        """The terminal's answer about a picture: i=<id>;OK, or what went wrong."""
        m = re.match(rb"i=(\d+)[^;]*;(.*)", text)
        if not m:
            return
        self.sent = None
        memory = self.names.pop(int(m[1]), None)
        if m[2] != b"OK" and memory:
            self.unlink(memory)
            self.shared = False                 # send the bytes through the terminal instead
            return True

    def waiting(self):
        if self.sent and time.monotonic() - self.sent > 1:
            self.sent = None
        return self.sent is not None

    # ---- in

    def feed(self, data, editor):
        """Act on input. True if the screen has to be drawn again."""
        data, self.held = self.held + data, b""
        cut = CUT_OFF.search(data)
        if cut:
            data, self.held = data[:cut.start()], data[cut.start():]
        dirty, tokens = False, list(TOKEN.finditer(data))
        for n, m in enumerate(tokens):
            if m[1] is not None:
                dirty |= bool(self.reply(m[1]))
                continue
            if m[2]:
                later = tokens[n + 1] if n + 1 < len(tokens) else None
                if int(m[2]) == 35 and later and later[2] == m[2]:
                    continue                            # only where the pointer is now matters
                dirty |= bool(self.mouse(int(m[2]), int(m[3]), int(m[4]), m[5] == b"M", editor))
                if editor.done is not None:
                    break
                continue
            dirty = True
            if m[6] is not None:
                editor.text(m[6].decode("utf-8", "ignore"))
            elif m[8]:
                name = PAGES.get(m[7]) if m[8] == b"~" else ARROWS.get(m[8])
                if name and (name == "delete" or not editor.typing):
                    editor.key(name)
            elif m[9]:
                editor.key("escape")
            elif m[10]:
                m[10] in KEYS and editor.key(KEYS[m[10]])
            elif m[11]:
                editor.text(self.decode(m[11]))
            if editor.done is not None:
                break
        return dirty

    def mouse(self, b, x, y, down, editor):
        """True if the screen has to be drawn again."""
        if not self.pixels:                     # the middle of the character cell
            x, y = (x - 0.5) * self.cell[0], (y - 0.5) * self.cell[1]
        if b & 64:
            return down and b & 3 < 2 and (editor.wheel(x, y, not b & 1) or True)
        if b & 32:
            return editor.move(x, y)
        if not down:
            return editor.release(x, y) or True
        if y >= editor.area[1]:                 # the row of keys
            action = next((a for x0, x1, a in self.parts if x0 <= x / self.cell[0] + 1 < x1), None)
            return bool(action) and (editor.key(action) or True)
        return editor.press(x, y, b & 3) or True


def run(editor, message):
    """Show an editor or a picker until it is done, and return how it ended. The message goes on the pane's tab."""
    fd, out = sys.stdin.fileno(), sys.stdout.fileno()
    if not os.isatty(fd) or not os.isatty(out):
        sys.exit("doodlebug needs a terminal")
    before = termios.tcgetattr(fd)
    rd, wr = os.pipe()
    os.set_blocking(wr, False)
    signal.set_wakeup_fd(wr)
    signal.signal(signal.SIGWINCH, lambda *_: None)
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, lambda *_: sys.exit(3))
    screen = None
    try:
        tty.setraw(fd)
        screen = Screen(fd, out)
        if not screen.pictures:
            screen = None
            termios.tcsetattr(fd, termios.TCSADRAIN, before)
            sys.exit("doodlebug needs a terminal that can show pictures (the kitty graphics protocol), such as Rex, Ghostty, kitty or WezTerm")
        screen.start(message)
        dirty = True
        while editor.done is None:
            dirty |= screen.fit(editor)
            if dirty and not screen.waiting():
                screen.draw(editor)
                dirty = False
            ready = select.select([fd, rd], [], [], 0.05 if screen.held or dirty else None)[0]
            if rd in ready:
                os.read(rd, 512)
            if fd in ready:
                data = os.read(fd, 65536)
                if not data:
                    return None
                dirty |= screen.feed(data, editor)
            elif screen.held == b"\x1b":        # nothing followed: it was the Esc key
                screen.held = b""
                editor.key("escape")
                dirty = True
        return editor.done
    finally:
        try:
            if screen:
                screen.stop()
        except OSError:
            pass
        termios.tcsetattr(fd, termios.TCSADRAIN, before)
