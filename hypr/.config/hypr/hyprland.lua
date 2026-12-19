hl.monitor({
    output   = "HDMI-A-1",
    mode     = "1366x768@59.79",
    position = "0x0",
    scale    = 1,
})

local terminal    = "ghostty"
local fileManager = "thunar"
local menu        = "tofi-drun --drun-launch=true"
local clipboard   = "cliphist list | tofi --prompt-text 'clipboard: ' | cliphist decode | wl-copy"

hl.on("hyprland.start", function()
    hl.exec_cmd("mako")
    hl.exec_cmd("wl-paste --type text  --watch cliphist store")
    hl.exec_cmd("wl-paste --type image --watch cliphist store")
    hl.exec_cmd("fcitx5 -d")
    hl.exec_cmd("systemctl --user start hyprpolkitagent.service")
    hl.exec_cmd("/home/unifyz/.config/hypr/scripts/unlock_keyring.sh")
    hl.exec_cmd("/home/unifyz/.config/hypr/scripts/control_center.sh daemon")
    hl.exec_cmd("/home/unifyz/.config/hypr/scripts/music_player.sh daemon")
    hl.exec_cmd("/home/unifyz/.config/hypr/scripts/set_wallpaper.sh")
    hl.exec_cmd("hyprctl plugin load /home/unifyz/.local/lib/hyprland/libhyprcapture.so")
end)

hl.env("QT_QPA_PLATFORMTHEME", "qt6ct")

hl.env("QT_IM_MODULE", "fcitx")
hl.env("GTK_IM_MODULE", "fcitx")
hl.env("XMODIFIERS", "@im=fcitx")
hl.env("SDL_IM_MODULE", "fcitx")
hl.env("GLFW_IM_MODULE", "ibus")
hl.env("SSH_ASKPASS", "/usr/lib/gcr4-ssh-askpass")
hl.env("SSH_ASKPASS_REQUIRE", "prefer")

hl.config({
    general = {
        gaps_in  = 6,
        gaps_out = 12,

        border_size = 2,

        col = {
            active_border   = "rgba(cceeffbb)",
            inactive_border = "rgba(595959aa)",
        },

        layout = "dwindle",
    },

    decoration = {
        rounding = 12,

        blur = {
            enabled           = true,
            size              = 6,
            passes            = 2,
            new_optimizations = true,
        },

        shadow = {
            enabled      = true,
            range        = 4,
            render_power = 3,
            color        = 0xee1a1a1a,
        },
    },

    animations = {
        enabled = true,
    },
})

hl.curve("myBezier", { type = "bezier", points = { {0.05, 0.9}, {0.1, 1.05} } })

hl.animation({ leaf = "windowsMove", enabled = true, speed = 7, bezier = "myBezier" })
hl.animation({ leaf = "windowsIn",   enabled = true, speed = 3, bezier = "default", style = "popin 90%" })
hl.animation({ leaf = "windowsOut",  enabled = true, speed = 3, bezier = "default", style = "popin 90%" })
hl.animation({ leaf = "border",      enabled = true, speed = 2, bezier = "default" })
hl.animation({ leaf = "fade",        enabled = true, speed = 3, bezier = "default" })
hl.animation({ leaf = "workspaces",  enabled = true, speed = 3, bezier = "default" })

hl.config({
    dwindle = {
        preserve_split = true,
    },
})

hl.config({
    input = {
        kb_layout    = "us",
        follow_mouse = 1,

        sensitivity   = 0,
        accel_profile = "flat",

        touchpad = {
            natural_scroll = false,
        },
    },
})

local mainMod = "SUPER"

hl.bind(mainMod .. " + C", hl.dsp.window.close())
hl.bind(mainMod .. " + T", hl.dsp.exec_cmd(terminal))
hl.bind(mainMod .. " + Q", hl.dsp.exec_cmd(terminal))
hl.bind(mainMod .. " + M", hl.dsp.exit())
hl.bind(mainMod .. " + E", hl.dsp.exec_cmd(fileManager))
hl.bind(mainMod .. " + V", hl.dsp.exec_cmd(clipboard))
hl.bind(mainMod .. " + SHIFT + V", hl.dsp.window.float({ action = "toggle" }))
hl.bind(mainMod .. " + R", hl.dsp.exec_cmd(menu))
hl.bind(mainMod .. " + P", hl.dsp.window.pseudo())
hl.bind(mainMod .. " + J", hl.dsp.layout("togglesplit"))

hl.bind(mainMod .. " + L", hl.dsp.exec_cmd("swaylock"))
hl.bind("ALT + F4", hl.dsp.window.close())
hl.bind("ALT + TAB", hl.dsp.window.cycle_next({ tiled = false }))
hl.bind("ALT + SHIFT + TAB", hl.dsp.window.cycle_next({ next = false, tiled = false }))
hl.bind(mainMod .. " + D", hl.dsp.exec_cmd("hyprctl dispatch workspace empty"))
hl.bind("CTRL + ALT + a", function()
    if hl.plugin and hl.plugin.hyprcapture and hl.plugin.hyprcapture.open_editor then
        hl.plugin.hyprcapture.open_editor()
    else
        hl.dsp.exec_cmd("/home/unifyz/.local/bin/hyprcapture-ui --in-place-edit-toolbar 1")()
    end
end)
hl.bind("PRINT", function()
    if hl.plugin and hl.plugin.hyprcapture and hl.plugin.hyprcapture.open_editor then
        hl.plugin.hyprcapture.open_editor()
    else
        hl.dsp.exec_cmd("/home/unifyz/.local/bin/hyprcapture-ui --in-place-edit-toolbar 1")()
    end
end)

hl.bind("CTRL + ALT + r", function()
    if hl.plugin and hl.plugin.hyprcapture and hl.plugin.hyprcapture.record_toggle then
        hl.plugin.hyprcapture.record_toggle()
    else
        hl.dsp.exec_cmd("/home/unifyz/.local/bin/hyprcapture-ui --record")()
    end
end)
hl.bind("ALT + PRINT", function()
    if hl.plugin and hl.plugin.hyprcapture and hl.plugin.hyprcapture.record_toggle then
        hl.plugin.hyprcapture.record_toggle()
    else
        hl.dsp.exec_cmd("/home/unifyz/.local/bin/hyprcapture-ui --record")()
    end
end)

hl.bind("ALT + left",  hl.dsp.focus({ direction = "left" }))
hl.bind("ALT + right", hl.dsp.focus({ direction = "right" }))
hl.bind("ALT + up",    hl.dsp.focus({ direction = "up" }))
hl.bind("ALT + down",  hl.dsp.focus({ direction = "down" }))

hl.bind(mainMod .. " + left",    hl.dsp.window.move({ direction = "left" }))
hl.bind(mainMod .. " + right",   hl.dsp.window.move({ direction = "right" }))
hl.bind(mainMod .. " + up",      hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" }))
hl.bind(mainMod .. " + down",    hl.dsp.window.float({ action = "toggle" }))
hl.bind(mainMod .. " + Prior",   hl.dsp.window.fullscreen({ mode = "maximized", action = "set" }))
hl.bind(mainMod .. " + Next",    hl.dsp.window.fullscreen({ mode = "maximized", action = "unset" }))

for i = 1, 10 do
    local key = i % 10
    hl.bind(mainMod .. " + " .. key,         hl.dsp.focus({ workspace = i }))
    hl.bind(mainMod .. " + SHIFT + " .. key, hl.dsp.window.move({ workspace = i }))
end

hl.bind(mainMod .. " + mouse_down", hl.dsp.focus({ workspace = "e+1" }))
hl.bind(mainMod .. " + mouse_up",   hl.dsp.focus({ workspace = "e-1" }))

hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(),   { mouse = true })
hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })

hl.bind(mainMod .. " + S",         hl.dsp.exec_cmd("/home/unifyz/.config/hypr/scripts/stash_window.sh hide"))
hl.bind(mainMod .. " + SHIFT + S", hl.dsp.exec_cmd("/home/unifyz/.config/hypr/scripts/stash_window.sh show"))

hl.bind(mainMod .. " + A",         hl.dsp.exec_cmd("/home/unifyz/.config/hypr/scripts/control_center.sh toggle"))

hl.bind(mainMod .. " + W",         hl.dsp.exec_cmd("/home/unifyz/.config/hypr/scripts/set_wallpaper.sh select"))

hl.window_rule({
    name      = "uur-gameviewer-bg",
    match     = { class = "(?i).*gameviewer.*" },
    workspace = "special:minimized",
})

hl.window_rule({
    name      = "uur-title-bg",
    match     = { title = "(?i).*(gameviewer|uu.*远程).*" },
    workspace = "special:minimized",
})

hl.window_rule({
    name           = "waydroid-fixed",
    match          = { class = "^Waydroid$" },
    float          = true,
    size           = { 1280, 720 },
    center         = true,
    suppress_event = "maximize",
})

hl.layer_rule({
    name         = "blur-waybar",
    match        = { namespace = "^waybar$" },
    blur         = true,
    ignore_alpha = 0.2,
})

hl.layer_rule({
    name         = "blur-control-center",
    match        = { namespace = "^control-center$" },
    blur         = true,
    ignore_alpha = 0.2,
})

hl.layer_rule({
    name         = "blur-music-popup",
    match        = { namespace = "^music-popup$" },
    blur         = true,
    ignore_alpha = 0.2,
})
