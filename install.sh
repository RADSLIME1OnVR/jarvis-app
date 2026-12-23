#!/usr/bin/env bash
# Installs Jarvis for your user, or updates it if it is already installed.
set -euo pipefail

source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
target="$HOME/.local/share/jarvis"

missing=()
for pair in uv:uv parec:libpulse gio:glib2 notify-send:libnotify; do
    command -v "${pair%%:*}" >/dev/null || missing+=("${pair##*:}")
done
if ((${#missing[@]})); then
    echo "Jarvis needs: ${missing[*]}"
    sudo pacman -S --needed "${missing[@]}"
fi

if [[ -e "$source_dir/.git" ]]; then
    target="$source_dir"   # a git copy runs from where it is, so updates are a git pull
elif [[ "$source_dir" != "$target" ]]; then
    mkdir -p "$target"
    rm -rf "$target/jarvis"   # only the program's code; settings live in ~/.config/jarvis
    cp -r "$source_dir"/{jarvis,pyproject.toml,uv.lock,install.sh,README.md} "$target/"
fi

uv sync --project "$target" --no-dev --locked
mkdir -p "$HOME/.local/bin"
ln -sf "$target/.venv/bin/jarvis" "$target/.venv/bin/gamingjarvis" "$HOME/.local/bin/"

echo "Jarvis is installed. Start it with: jarvis   (or gamingjarvis while you play)"
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) echo "If your terminal can't find it, run this once: fish_add_path ~/.local/bin" ;;
esac
