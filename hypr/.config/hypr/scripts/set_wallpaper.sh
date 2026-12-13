#!/usr/bin/env bash
WALLPAPER_DIR="$HOME/Pictures/Wallpapers"
CURRENT_LINK="$WALLPAPER_DIR/current_wallpaper"
mkdir -p "$WALLPAPER_DIR"

if [ "$1" = "select" ] || [ "$1" = "menu" ]; then
    SELECTED=$(find "$WALLPAPER_DIR" -maxdepth 1 -type f \( -iname "*.jpg" -o -iname "*.png" -o -iname "*.jpeg" -o -iname "*.webp" \) -exec basename {} \; | sort | tofi --prompt-text "  壁纸: " --placeholder-text "选择壁纸...")
    if [ -z "$SELECTED" ]; then
        exit 0
    fi
    TARGET_IMG="$WALLPAPER_DIR/$SELECTED"
elif [ -n "$1" ] && [ -f "$1" ]; then
    TARGET_IMG="$(realpath "$1")"
else
    if [ -L "$CURRENT_LINK" ] && [ -e "$CURRENT_LINK" ]; then
        TARGET_IMG="$(realpath "$CURRENT_LINK")"
    elif [ -f "$WALLPAPER_DIR/default_dark.png" ]; then
        TARGET_IMG="$WALLPAPER_DIR/default_dark.png"
    elif [ -f "$WALLPAPER_DIR/default.png" ]; then
        TARGET_IMG="$WALLPAPER_DIR/default.png"
    else
        TARGET_IMG=$(find "$WALLPAPER_DIR" -type f \( -iname "*.jpg" -o -iname "*.png" -o -iname "*.jpeg" \) | head -n 1)
    fi
fi

if [ -z "$TARGET_IMG" ] || [ ! -f "$TARGET_IMG" ]; then
    echo "未找到有效壁纸图片: $TARGET_IMG"
    exit 1
fi

ln -sf "$TARGET_IMG" "$CURRENT_LINK"

OLD_PIDS=$(pgrep -x swaybg | tr '\n' ' ')
swaybg -i "$TARGET_IMG" -m fill &
sleep 0.15

for pid in $OLD_PIDS; do
    if [ "$pid" != "$!" ]; then
        kill "$pid" 2>/dev/null || true
    fi
done

echo "壁纸已切换为: $TARGET_IMG"

if [ -x "$HOME/.config/hypr/scripts/md3_theme.py" ]; then
    "$HOME/.config/hypr/scripts/md3_theme.py" apply "$TARGET_IMG"
fi
