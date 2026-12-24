# inkback

Draw on a picture in the terminal, and your coding agent gets what you marked. A tool for
[Rex](https://www.superlogical.com/rex).

![A checkout page with a price, a button and an arrow marked in red. A small box next to the button asks what should change](assets/demo.png)

Click the thing you mean and type what should change. Your agent gets your notes, where each one is, and a close-up of what
you clicked. Drag for a box, an arrow or a drawing. *Hide it* covers private parts before you send a picture.

## Install

```sh
brew install uv
uv tool install git+https://github.com/NMitchem/inkback
```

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
