# inkback

Draw on a picture in the terminal, and your coding agent gets what you marked.

![An app screen with a box, a pin and an arrow drawn on it, each with a note](assets/demo.png)

Agents make screenshots, charts and mockups, but the terminal makes you describe what's wrong with them in words. With
inkback you point instead. The agent gets your notes, where each one is, and a marked copy of the picture:

```
Question: Is this ready to ship?

Image 1: /tmp/checkout.png (1179×1560)
  Marked copy: ~/.cache/inkback/2026-12-24-083710-83151/1-checkout-marked.png
  1. box from 990,1225 to 1178,1435: Button runs off the edge
  2. at 980,790: Say Free
  3. arrow from 330,1110 to 560,920: Too much space here
```

## Install

```sh
brew install uv
uv tool install git+https://github.com/NMitchem/inkback
```

It needs a terminal that can show pictures. I use it in [Rex](https://www.superlogical.com/rex). Ghostty, kitty and WezTerm
have the same graphics protocol, but I haven't tested them. `ask` and the key bindings below need Rex.

## Use

**Your agent asks.** It runs `inkback ask -q "Which layout do you prefer?" a.png b.png`, a pane opens beside it, and it waits
for your answer. To teach your agent when to do that, copy [`skills/inkback`](skills/inkback) into its skills folder
(`~/.claude/skills` for Claude Code).

**You start it.** `inkback screenshot.png` puts the result on your clipboard. `inkback --clipboard` uses the image you just
copied. If you copied none, it shows your newest screenshots to choose from. `inkback --sim` uses the booted iOS simulator.

**With a key, in Rex.** Copy part of the screen with Control-Shift-Command-4, press your key in the agent's pane, mark it up,
and the result is pasted into the agent's prompt for you to send:

```sh
git clone https://github.com/NMitchem/inkback ~/.config/rex/plugins/inkback
```

```lua
-- ~/.config/rex/init.lua, then run: rex config reload
require("plugins.inkback").setup{ clipboard_key = "cmd+shift+m" }
```

| | |
| --- | --- |
| Click | Pin a note |
| Drag | Draw with the current tool: `b` box, `a` arrow, `d` freehand |
| Type, then Enter | Write the note |
| Click a number | Change its note |
| Scroll / right-drag / `0` | Zoom / move around / fit |
| `←` `→` | Next image, in the same spot, so you can flip between two versions |
| `p` | Pick this image |
| `g` | A comment on the whole thing |
| `u` | Undo |
| Enter / `q` | Send / close |

## Something bigger

[Scrawl](https://scrawl.kitlangton.com) records your screen while you talk and draw on it. If the problem moves, or is easier
to say out loud, use that. inkback is for still pictures, from agents that ask, without leaving the terminal.

MIT license.
