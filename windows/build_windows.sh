#!/usr/bin/env bash
# Windows build (zig as the mingw-w64 cross compiler: pip install ziglang ninja; wrappers in /opt/zigmingw/bin, see zig-mingw.cmake).
# Usage: bash windows/build_windows.sh OUTDIR   ->  OUTDIR/chronworker.exe, OUTDIR/SonicChroniclesWide.exe, wide/native/dsmusic.dll, native3d.dll
# MELONDS = the patched melonDS tree (default: ./melonDS next to wide/).
set -euo pipefail
P="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; M="${MELONDS:-$P/melonDS}"; OUT="${1:-$P/winout}"; L=/opt/zigmingw/bin
mkdir -p "$OUT"
[ -f "$M/buildwin/build.ninja" ] || cmake -S "$M" -B "$M/buildwin" -G Ninja -DCMAKE_TOOLCHAIN_FILE="$P/windows/zig-mingw.cmake" -DCMAKE_BUILD_TYPE=Release -DBUILD_QT_SDL=OFF -DENABLE_JIT=ON -DENABLE_OGLRENDERER=OFF -DENABLE_LTO_RELEASE=OFF
ninja -C "$M/buildwin" core
$L/x86_64-w64-mingw32-clang++ -O2 -DNDEBUG -DJIT_ENABLED -DARCHITECTURE_x86_64=1 -DGDBSTUB_ENABLED -std=gnu++17 -fwrapv -Wno-invalid-offsetof -I"$M/src" -I"$M/buildwin/src" -I"$M/src/teakra/include" \
  "$P/wide/chronworker.cpp" "$P/wide/platform_stubs.cpp" -o "$OUT/chronworker.exe" "$M/buildwin/src/libcore.a" "$M/buildwin/src/teakra/src/libteakra.a" -static -lws2_32
$L/x86_64-w64-mingw32-clang -O2 -municode -o "$OUT/SonicChroniclesWide.exe" "$P/windows/launcher.c" -static
$L/x86_64-w64-mingw32-clang -O2 -shared -o "$P/wide/native/dsmusic.dll" "$P/wide/native/dsmusic.c"
# native 3D renderer (3D resolution 2x-4x): OpenGL 3.3 + texture barrier, own hidden WGL context
G="$M/src/frontend"
$L/x86_64-w64-mingw32-clang -O2 -I"$G" -c -o "$OUT/glad.o" "$G/glad/glad.c"
$L/x86_64-w64-mingw32-clang++ -O2 -shared -std=gnu++17 -I"$G" -o "$P/wide/native/native3d.dll" "$P/wide/native/native3d.cpp" "$OUT/glad.o" -lopengl32 -lgdi32 -luser32
echo "built $OUT"
