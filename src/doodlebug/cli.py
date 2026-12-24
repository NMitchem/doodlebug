"""doodlebug: draw on a picture in the terminal, and the coding agent gets what you marked.

  doodlebug IMAGE...            mark up images here; the result goes to your clipboard
  doodlebug ask IMAGE...        for agents: open the images beside this pane, wait, print the result
  doodlebug --clipboard         mark up the image you just copied, or choose a recent screenshot
  doodlebug --sim               mark up what the booted iOS simulator is showing

Click the thing you mean, or draw around it, and type what should change. With several images, pick
the one you like. What you send is kept in ~/.cache/doodlebug.
"""
import argparse, json, os, subprocess, sys, time

from PIL import UnidentifiedImageError

from . import __version__
from .editor import Editor
from .picker import KINDS, Picker, folders, newest
from .review import Review, load

CANCELLED = 3


def new_folder():
    base = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "doodlebug")
    out = os.path.join(base, f"{time.strftime('%Y-%m-%d-%H%M%S')}-{os.getpid()}")
    os.makedirs(out)
    return out


def copied(out):
    """The picture or picture files on the clipboard, as paths."""
    from PIL import Image, ImageGrab
    try:
        got = ImageGrab.grabclipboard()
    except (NotImplementedError, OSError):
        return []
    if isinstance(got, list):
        return [p for p in got if os.path.isfile(p) and p.lower().endswith(KINDS)]
    if not isinstance(got, Image.Image):
        return []
    path = os.path.join(out, "clipboard.png")
    got.save(path)
    return [path]


def simulator(out):
    """What a running simulator shows, if there is one. It never starts one."""
    if sys.platform != "darwin" or subprocess.run(["pgrep", "-x", "Simulator"], capture_output=True).returncode:
        return []
    try:
        return from_simulator(out)
    except (SystemExit, OSError, subprocess.TimeoutExpired):
        return []


def from_clipboard(out):
    """The copied picture. If there is none, ask which recent one is meant."""
    got = copied(out)
    if got:
        return got
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.exit("There is no image on the clipboard. Copy one first: Control-Shift-Command-4 copies part of the screen.")
    recent = lambda: simulator(out) + newest(folders())
    from .screen import run
    got = run(Picker(recent(), look=lambda: copied(out)[:1] or recent()), "Which picture?")
    if not got:
        sys.exit(CANCELLED)
    return got


def from_simulator(out):
    path = os.path.join(out, "simulator.png")
    r = subprocess.run(["xcrun", "simctl", "io", "booted", "screenshot", path], capture_output=True, text=True, timeout=20)
    if r.returncode:
        sys.exit("Couldn't take a picture of the simulator: " + (r.stderr.strip().splitlines() or ["is one running?"])[-1])
    return [path]


def ask(argv):
    ap = argparse.ArgumentParser(prog="doodlebug ask", description="Open images beside this pane for the user to mark up, wait, and print what they marked. "
                                 f"Exits with {CANCELLED} if they close it without sending.")
    ap.add_argument("images", nargs="+")
    ap.add_argument("-q", "--question", default="", help="what you want to know, shown above the images")
    ap.add_argument("--ratio", type=int, default=60, help="the share of the pane it takes, in percent (default 60)")
    a = ap.parse_args(argv)
    block = os.environ.get("REX_BLOCK")
    if not block:
        sys.exit("doodlebug ask opens a pane beside yours, which needs Rex. Elsewhere, ask the user to run: doodlebug IMAGE")
    for p in a.images:
        load(p)                         # complain here, where the agent can see it
    out = new_folder()
    r = subprocess.run(["rex", "split", "-b", block, "--split=right", f"--ratio={a.ratio}", "--focus=false", "--label=Mark up", "--wait", "--shell=none", "--",
                        sys.executable, "-m", "doodlebug", "--out", out, "--quiet", f"--question={a.question}", "--", *map(os.path.abspath, a.images)],
                       capture_output=True, text=True)
    try:
        with open(os.path.join(out, "review.txt")) as f:
            print(f.read(), end="")
    except FileNotFoundError:
        if r.returncode not in (0, CANCELLED) and r.stderr.strip():
            sys.exit(f"Couldn't open the images: {r.stderr.strip()}")
        print("The user closed the images without sending anything.")
        sys.exit(CANCELLED)


def paste(block, text):
    """Put the text in another pane's prompt without submitting it."""
    event = {"block_id": block, "event": {"type": "paste", "payload": {"text": text}}}
    r = subprocess.run(["rex", "api", "call", "-s", block, "block.event", "-"], input=json.dumps(event), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())


def mark(argv):
    ap = argparse.ArgumentParser(prog="doodlebug", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("images", nargs="*")
    ap.add_argument("--clipboard", action="store_true", help="use the image on the clipboard")
    ap.add_argument("--sim", action="store_true", help="use the booted iOS simulator's screen")
    ap.add_argument("--question", default="", help="shown above the images")
    ap.add_argument("--to", metavar="BLOCK", help="paste the result into this Rex pane instead of the clipboard")
    ap.add_argument("--out", metavar="DIR", help="where to put what you send")
    ap.add_argument("--quiet", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    out = a.out or new_folder()
    images = a.images + (from_clipboard(out) if a.clipboard else []) + (from_simulator(out) if a.sim else [])
    if not images:
        ap.error("name an image, or use --clipboard or --sim")
    review = Review([load(p) for p in images], a.question)
    from .screen import run
    n = len(review.pictures)
    if run(Editor(review, asked=a.quiet, can_hide=not a.quiet), review.question or f"{n} image{'s' * (n != 1)} to look at") != "sent":
        sys.exit(CANCELLED)
    text = review.save(out)
    if a.quiet:
        return
    if a.to:
        paste(a.to, text)
    elif sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=text.encode())
        print(text + "\nCopied. Paste it into your agent.")
    else:
        print(text)


def main():
    argv = sys.argv[1:]
    held = "--to" in argv               # its pane closes when it ends, so leave time to read an error
    try:
        ask(argv[1:]) if argv[:1] == ["ask"] else mark(argv)
    except (SystemExit, OSError, UnidentifiedImageError, RuntimeError) as e:
        if isinstance(e, SystemExit) and not isinstance(e.code, str):
            raise
        message = f"Can't open {e.filename}: {e.strerror}" if isinstance(e, OSError) and e.filename and e.strerror else str(e)
        print(message, file=sys.stderr)
        if held and sys.stdin.isatty():
            input("\nPress Enter to close.")
        sys.exit(1)
