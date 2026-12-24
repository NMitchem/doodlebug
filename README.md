# doodlebug

Doodle on the bug, and Claude sees what you mean. Draw on a screenshot and give it to Claude Code without leaving the
terminal, with a key for [Rex](https://www.superlogical.com/rex).

![A checkout page with a price, a button and an arrow marked in red. A small box next to the button asks what should change](assets/demo.gif)

An arrow on a picture still leaves your agent guessing. doodlebug sends the words too:

- **Click the thing you mean** and type what should change. Buttons and cards outline themselves.
- **Your agent gets the exact spot** of every mark, your note, and a close-up.
- **Your agent can ask you** to choose between pictures.
- **Hide it** covers private parts before you send.

## Install

```sh
brew install nmitchem/tap/doodlebug
```

Or with [uv](https://docs.astral.sh/uv), much quicker on an Intel Mac: `uv tool install git+https://github.com/NMitchem/doodlebug`

Or tell Claude Code: *Install github.com/NMitchem/doodlebug and add its key to Rex.*

## In Rex

```sh
git clone https://github.com/NMitchem/doodlebug ~/.config/rex/plugins/doodlebug
```

```lua
-- ~/.config/rex/init.lua, then run: rex config reload
require("plugins.doodlebug").setup{ clipboard_key = "cmd+shift+m" }
```

With [Amber](https://github.com/rawnly/amber): `{ "NMitchem/doodlebug", opts = { clipboard_key = "cmd+shift+m" } }`

Copy part of the screen with Control-Shift-Command-4, then press the key beside your agent. `doodlebug FILE.png` works too, and
your agent can ask you with `doodlebug ask`. The agent skill and all the ways to mark: [docs/details.md](docs/details.md).

MIT license.
