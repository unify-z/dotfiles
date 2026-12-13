#!/usr/bin/env bash
set -euo pipefail

DOTFILES="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${HOME}"
PACKAGES=(git hypr waybar ghostty tofi mako fcitx5 environment.d systemd)
BACKUP_ROOT="${HOME}/.pre-stow/$(date +%Y%m%d-%H%M%S)"

command -v stow >/dev/null || { echo "缺少 stow：sudo pacman -S stow"; exit 1; }

owned_by_dotfiles() {
    local real
    real="$(readlink -f "$1" 2>/dev/null || true)"
    [[ -n "$real" && "$real" == "$DOTFILES" || "$real" == "$DOTFILES"/* ]]
}

backup_conflict() {
    local dest="$1" rel="$2"
    [[ -e "$dest" ]] || return 0
    [[ -L "$dest" ]] && return 0
    owned_by_dotfiles "$dest" && return 0
    [[ -d "$dest" ]] && return 0
    if [[ -e "${BACKUP_ROOT:?}/${rel}" ]]; then
        echo "错误：备份目标已存在 ${BACKUP_ROOT}/${rel}" >&2; exit 1
    fi
    mkdir -p "${BACKUP_ROOT:?}/$(dirname "$rel")"
    mv "$dest" "${BACKUP_ROOT}/${rel}"
    echo "backup: ${dest} -> ${BACKUP_ROOT}/${rel}"
}

for pkg in "${PACKAGES[@]}"; do
    for top in "$DOTFILES/$pkg"/* "$DOTFILES/$pkg"/.[!.]*; do
        [[ -e "$top" ]] || continue
        name="$(basename "$top")"
        if [[ "$name" == ".config" ]]; then
            for sub in "$top"/*; do
                [[ -e "$sub" ]] || continue
                backup_conflict "${TARGET}/.config/$(basename "$sub")" ".config/$(basename "$sub")"
            done
        else
            backup_conflict "${TARGET}/${name}" "${name}"
        fi
    done
done

for pkg in "${PACKAGES[@]}"; do
    echo "stow: ${pkg}"
    stow -d "${DOTFILES}" -t "${TARGET}" --restow "${pkg}"
done

if command -v systemctl >/dev/null; then
    systemctl --user daemon-reload || true
    systemctl --user enable --now tokens.service 2>/dev/null || true
fi

echo "完成。如需回滚：stow -D 每个包后，从 ${BACKUP_ROOT}（若有备份）还原。"
