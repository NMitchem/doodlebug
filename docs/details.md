# doodlebug: the details

Draw on a picture in the terminal, and your coding agent gets what you marked.

![A checkout page with a price, a button and an arrow marked in red. A small box next to the button asks what should change](../assets/demo.png)

Agents make screenshots, charts and mockups, but the terminal makes you describe what's wrong with them in words. With
doodlebug you click the thing you mean and type. The agent gets your notes, where each one is, and a close-up of what you
clicked:

```
Question: Is this checkout page ready?

Image 1: /tmp/checkout.png (1500×960)
  Marked copy: ~/.cache/doodlebug/2026-12-24-083710-83151/1-checkout-marked.png
  1. box from 771,601 to 849,628: Say Free
     Close-up: ~/.cache/doodlebug/2026-12-24-083710-83151/1-checkout-mark-1.png
  2. arrow from 500,880 to 500,818: Link to the contact form
     Close-up: ~/.cache/doodlebug/2026-12-24-083710-83151/1-checkout-mark-2.png
  3. box from 999,539 to 1402,606: Smaller
     Close-up: ~/.cache/doodlebug/2026-12-24-083710-83151/1-checkout-mark-3.png
```

## Install

```sh
brew install uv
uv tool install git+https://github.com/NMitchem/doodlebug
```

It needs a terminal that can show pictures. I use it in [Rex](https://www.superlogical.com/rex). Ghostty, kitty and WezTerm
have the same graphics protocol, but I haven't tested them. `ask` and the key bindings below need Rex.

## Use

**Your agent asks.** It runs `doodlebug ask -q "Which layout do you prefer?" a.png b.png`, a pane opens beside it, and it waits
for your answer. To teach your agent when to do that, copy [`skills/doodlebug`](../skills/doodlebug) into its skills folder
(`~/.claude/skills` for Claude Code).

**You start it.** `doodlebug screenshot.png` puts the result on your clipboard. `doodlebug --clipboard` uses the image you just
copied. If you copied none, it shows your newest screenshots to choose from. `doodlebug --sim` uses the booted iOS simulator.

**With a key, in Rex.** Copy part of the screen with Control-Shift-Command-4, press your key in the agent's pane, mark it up,
and the result is pasted into the agent's prompt for you to send:

```sh
git clone https://github.com/NMitchem/doodlebug ~/.config/rex/plugins/doodlebug
```

```lua
-- ~/.config/rex/init.lua, then run: rex config reload
require("plugins.doodlebug").setup{ clipboard_key = "cmd+shift+m" }
```

### Marking

Everything works with the mouse, and the last line always says what you can do next.

- **Click a thing to mark it.** Pointing at a button, a line of text or a card outlines it first, so you see what you'll get.
  Click again for the part around it. Where there's nothing to find, a click leaves a pin.
- **Drag to draw.** There are no tools to choose. Corner to corner makes a box, a thin straight line makes an arrow, and
  anything else stays as you drew it. If it guessed wrong, press Tab.
- **Type what should change**, or click Remove, Bigger, Smaller, Wrong or Good.
- **Change your mind.** Drag a mark by its edge to move it or by a corner to resize it, click its number to edit the note, or
  click its × to remove it. Control-Z undoes.
- **Compare.** Several pictures are shown together, at the same zoom. Click *Pick this one* under the best, or press → to flip
  between them in the same spot.
- **Hide it** covers something private before you send a picture. The agent gets a covered copy, and isn't told where the
  original is. This is only there for pictures that you chose, because an agent that asks already has the file.
- Scroll to zoom, and drag with the right button to move around.
- With nothing marked, typing is a comment on the whole picture.

Finding things on a picture works by looking for even space around them. It's good at interfaces and charts, and mostly finds
nothing in photos, where you can still pin and draw.

## Something bigger

[Scrawl](https://scrawl.kitlangton.com) records your screen while you talk and draw on it. If the problem moves, or is easier
to say out loud, use that. doodlebug is for still pictures, from agents that ask, without leaving the terminal.

MIT license.
