# inkback

Draw on a screenshot and give it to Claude Code, without leaving the terminal. With a key for
[Rex](https://www.superlogical.com/rex).

![A checkout page with a price, a button and an arrow marked in red. A small box next to the button asks what should change](assets/demo.gif)

An arrow on a picture still leaves your agent guessing. inkback sends the words too:

- **Click the thing you mean** and type what should change. Buttons and cards outline themselves.
- **Your agent gets the exact spot** of every mark, your note, and a close-up.
- **Your agent can ask you** to choose between pictures.
- **Hide it** covers private parts before you send.

## Install

```sh
brew install uv
uv tool install git+https://github.com/NMitchem/inkback
```

Or tell Claude Code: *Install github.com/NMitchem/inkback and add its key to Rex.*

## In Rex

```sh
git clone https://github.com/NMitchem/inkback ~/.config/rex/plugins/inkback
```

```lua
-- ~/.config/rex/init.lua, then run: rex config reload
require("plugins.inkback").setup{ clipboard_key = "cmd+shift+m" }
```

With [Amber](https://github.com/rawnly/amber): `{ "NMitchem/inkback", opts = { clipboard_key = "cmd+shift+m" } }`

Copy part of the screen with Control-Shift-Command-4, then press the key beside your agent. `inkback FILE.png` works too, and
your agent can ask you with `inkback ask`. The agent skill and all the ways to mark: [docs/details.md](docs/details.md).

MIT license.
