#!/usr/bin/env bash
# Linux: native3d.so (headless EGL). Windows: windows/build_windows.sh (native3d.dll, WGL). MELONDS = the melonDS tree (glad copy).
set -euo pipefail
N="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; M="${MELONDS:-$N/../../melonDS}"; G="$M/src/frontend"
EGL=$(ls /usr/lib/x86_64-linux-gnu/libEGL.so.1 /usr/lib/libEGL.so.1 /usr/lib64/libEGL.so.1 2>/dev/null | head -1 || true)
g++ -O2 -shared -fPIC -std=gnu++17 -fvisibility=hidden -I"$N/inc" -I"$G" -o "$N/native3d.so" "$N/native3d.cpp" "$G/glad/glad.c" "$G/glad/glad_egl.c" "$EGL" -ldl
echo "built $N/native3d.so"
