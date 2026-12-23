#!/usr/bin/env bash
# Builds Jarvis-x86_64.AppImage. Needs uv, curl and mksquashfs.
# Usage: packaging/build.sh <folder to build in>
set -euo pipefail
source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mkdir -p "$1" && cd "$1" && pwd)"
app="$work/AppDir"
[[ -e "$app" ]] && { echo "$app is already there. Pick an empty folder."; exit 1; }
mkdir -p "$app/code"

# A Python that can live anywhere, with the exact libraries from uv.lock.
UV_PYTHON_INSTALL_DIR="$work/pythons" uv python install --quiet 3.11
cp -r "$(echo "$work"/pythons/cpython-3.11.*-linux-x86_64-gnu)" "$app/python"
rm -f "$app/python/lib/python3.11/EXTERNALLY-MANAGED"
uv export --quiet --project "$source_dir" --no-dev --locked --no-emit-project > "$work/requirements.txt"
uv pip install --quiet --python "$app/python/bin/python3.11" --link-mode copy -r "$work/requirements.txt"

# What the window and the voice never use.
packages="$app/python/lib/python3.11/site-packages"
qt="$packages/PySide6"
rm -rf "$app/python/lib/"{tcl*,tk*,itcl*,thread*,libtcl*,libtk*} "$app/python/share" "$app/python/include" \
    "$app/python/lib/python3.11/"{test,idlelib,tkinter,ensurepip,lib2to3,config-3.11*} "$packages/pip" \
    "$qt/"{assistant,designer,linguist,lupdate,lrelease,qmlls,qmllint,qmlformat,balsam,balsamui,svgtoqml,qsb,rcc,uic} \
    "$qt/Qt/translations" "$qt/typesystems" "$qt/glue" "$qt/include" "$qt/Qt/plugins/"{designer,sqldrivers,qmltooling}
find "$app/python" -name '__pycache__' -type d -prune -exec rm -rf {} +
find "$packages" \( -name '*.pyi' -o -name '*.qmltypes' \) -delete

cp -r "$source_dir/jarvis" "$source_dir/pyproject.toml" "$source_dir/packaging/jarvis-boot.py" "$app/code/"
find "$app/code" -name '__pycache__' -type d -prune -exec rm -rf {} +
"$app/python/bin/python3.11" -m compileall -q -j 0 "$app/python/lib" "$app/code" >/dev/null || true   # it can't write these later
install -m 755 "$source_dir/packaging/AppRun" "$app/AppRun"
cp "$source_dir/jarvis/app/icon.svg" "$app/jarvis-app.svg"
ln -s jarvis-app.svg "$app/.DirIcon"
printf '[Desktop Entry]\nType=Application\nName=Jarvis\nExec=jarvis app\nIcon=jarvis-app\nCategories=Utility;\n' > "$app/jarvis-app.desktop"

curl -fsSL -o "$work/runtime" https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64
mksquashfs "$app" "$work/files" -root-owned -noappend -quiet -no-progress -comp zstd -Xcompression-level 15 -b 1M
cat "$work/runtime" "$work/files" > "$work/Jarvis-x86_64.AppImage"
chmod +x "$work/Jarvis-x86_64.AppImage"
ls -lh "$work/Jarvis-x86_64.AppImage"
