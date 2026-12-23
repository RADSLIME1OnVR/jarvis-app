#!/usr/bin/env bash
# Builds Jarvis-Setup.exe on Linux. Needs uv, makensis and x86_64-w64-mingw32-gcc.
# Usage: packaging/build-windows.sh <empty folder to build in>
set -euo pipefail
source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mkdir -p "$1" && cd "$1" && pwd)"
files="$work/files"
[[ -e "$files" ]] && { echo "$files is already there. Pick an empty folder."; exit 1; }
mkdir -p "$files/code" "$files/bin"
version="$(sed -n 's/^version = "\(.*\)"/\1/p' "$source_dir/pyproject.toml" | head -1)"

# Python for Windows, with the exact libraries from uv.lock.
UV_PYTHON_INSTALL_DIR="$work/pythons" uv python install --quiet --no-bin cpython-3.11-windows-x86_64-none
uv export --quiet --project "$source_dir" --no-dev --locked --no-emit-project > "$work/requirements.txt"
uv pip install --quiet --python-platform x86_64-pc-windows-msvc --python-version 3.11 --only-binary :all: --link-mode copy \
    --target "$work/packages" -r "$work/requirements.txt"

# Leave out what the window and the voice never use.
python3 "$source_dir/packaging/windows/collect.py" "$(echo "$work"/pythons/cpython-3.11.*-windows-x86_64-none)" "$files/python"
python3 "$source_dir/packaging/windows/collect.py" "$work/packages" "$files/python/Lib/site-packages"
python3 "$source_dir/packaging/windows/collect.py" "$source_dir/jarvis" "$files/code/jarvis"
# Microsoft's C++ libraries, which a new PC doesn't have. Next to python.exe, every library finds them.
cp "$files"/python/Lib/site-packages/PySide6/{msvcp140,msvcp140_1,msvcp140_2,concrt140,vcomp140}.dll "$files/python/"
cp "$source_dir/pyproject.toml" "$source_dir/packaging/jarvis-boot.py" "$files/code/"
printf '@"%%~dp0..\\python\\python.exe" -X utf8 -I "%%~dp0..\\code\\jarvis-boot.py" %%*\r\n' > "$files/bin/jarvis.cmd"

QT_QPA_PLATFORM=offscreen uv run --quiet --project "$source_dir" python "$source_dir/packaging/windows/icon.py" "$source_dir/jarvis/app/icon.svg" "$files/jarvis.ico"
# What Windows shows under Properties, Details.
cat > "$work/jarvis.rc" <<DETAILS
1 ICON "$files/jarvis.ico"
1 VERSIONINFO
FILEVERSION ${version//./,},0
PRODUCTVERSION ${version//./,},0
BEGIN
  BLOCK "StringFileInfo" BEGIN
    BLOCK "040904B0" BEGIN
      VALUE "FileDescription", "Jarvis, a voice assistant"
      VALUE "ProductName", "Jarvis"
      VALUE "OriginalFilename", "Jarvis.exe"
      VALUE "FileVersion", "$version"
      VALUE "ProductVersion", "$version"
      VALUE "Comments", "https://github.com/RADSLIME1OnVR/jarvis-app"
    END
  END
  BLOCK "VarFileInfo" BEGIN
    VALUE "Translation", 0x409, 1200
  END
END
DETAILS
x86_64-w64-mingw32-windres "$work/jarvis.rc" -O coff -o "$work/jarvis.res"
x86_64-w64-mingw32-gcc -Os -s -municode -mwindows -o "$files/Jarvis.exe" "$source_dir/packaging/windows/launcher.c" "$work/jarvis.res"
makensis -V2 -DVERSION="$version" -DFILES="$files" -DOUT="$work/Jarvis-Setup.exe" "$source_dir/packaging/windows/installer.nsi"
ls -lh "$work/Jarvis-Setup.exe"
