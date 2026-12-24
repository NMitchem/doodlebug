-- Rex plugin: mark up an image and have the result pasted into the pane you were in.
--
--   require("plugins.doodlebug").setup{ clipboard_key = "cmd+shift+m" }
--
-- Options:
--   clipboard_key  a key for "Mark Up Copied Image" (default: none)
--   simulator_key  a key for "Mark Up Simulator" (default: none)
--   ratio          the share of the pane it takes, from 0 to 1 (default: 0.6)
--   command        how to run doodlebug, if it isn't on your shell's PATH (default: "doodlebug")
local M = {}

function M.setup(opts)
  opts = opts or {}

  local function add(name, title, description, flag, key)
    rex.action{
      name        = name,
      title       = title,
      description = description,
      category    = "Tools",
      keywords    = "image screenshot annotate draw feedback agent",
      run         = function(ctx)
        if not ctx.block_id then error("Focus the agent's pane first", 0) end
        local result, err = rex.session.new_split{
          anchor_id = ctx.block_id,
          direction = "horizontal",
          side      = "after",
          ratio     = 1 - (opts.ratio or 0.6),
          focus     = true,
          layout    = rex.layout.block{
            flavor  = "com.superlogical.terminal.shell",
            label   = "Mark up",
            options = { command = { opts.command or "doodlebug", flag, "--to", ctx.block_id } },
          },
        }
        if not result then error(err, 0) end
      end,
    }
    if key then rex.bind(key, name) end
  end

  add("doodlebug_clipboard", "Mark Up Copied Image", "Draw on the image you copied and send it to this pane", "--clipboard", opts.clipboard_key)
  add("doodlebug_simulator", "Mark Up Simulator", "Draw on what the iOS simulator is showing and send it to this pane", "--sim", opts.simulator_key)
end

return M
