#!/bin/bash
# Linux worker + music library (development / test harness). MELONDS = the patched melonDS tree (default: ./melonDS).
set -e
P="$(cd "$(dirname "$0")" && pwd)"; M="${MELONDS:-$P/melonDS}"
[ -d "$M/buildjit" ] || cmake -S "$M" -B "$M/buildjit" -DCMAKE_BUILD_TYPE=Release -DBUILD_QT_SDL=OFF -DENABLE_JIT=ON -DENABLE_OGLRENDERER=OFF -DENABLE_LTO_RELEASE=OFF
make -C "$M/buildjit" -j3 core
g++ -O2 -DNDEBUG -DARCHITECTURE_x86_64=1 -DGDBSTUB_ENABLED -DJIT_ENABLED -std=gnu++17 -fPIC -fwrapv -Wno-invalid-offsetof \
    -I"$M/src" -I"$M/buildjit/src" -I"$M/src/teakra/include" "$P/wide/chronworker.cpp" "$P/wide/platform_stubs.cpp" -o "$P/chronworker" \
    "$M/buildjit/src/libcore.a" "$M/buildjit/src/teakra/src/libteakra.a" -lpthread
gcc -O2 -shared -fPIC -Wall -Wno-misleading-indentation -o "$P/wide/native/dsmusic.so" "$P/wide/native/dsmusic.c" -lm
MELONDS="$M" bash "$P/wide/native/build_native3d.sh"
