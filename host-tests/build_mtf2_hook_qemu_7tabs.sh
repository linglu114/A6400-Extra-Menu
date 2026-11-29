#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
OUT=${1:?output directory}
LIBS=${2:?camera libc directory}
[ ! -e "$OUT" ] || { echo "output already exists: $OUT" >&2; exit 2; }
mkdir -p "$OUT"

CC=arm-linux-gnueabihf-gcc
COMMON="-march=armv7-a+fp -mfpu=vfpv3-d16 -mfloat-abi=hard -Os -Wall -Wextra -Werror -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0"
case "${A6400_RELEASE_CLEAN:-0}" in
 0) ;;
 1) COMMON="$COMMON -DA6400_RELEASE_CLEAN=1" ;;
 *) echo "A6400_RELEASE_CLEAN must be 0 or 1" >&2; exit 2 ;;
esac
$CC $COMMON -DMTF2_MAX_TABS=7u \
    -ffunction-sections -fdata-sections -mthumb -fPIC \
    -c "$ROOT/camera/mtf2_hook_module.c" -o "$OUT/mtf2_hook_module.o"
$CC $COMMON -mthumb -fPIC -c "$ROOT/camera/libc_compat_old.c" \
    -o "$OUT/libc_compat_old.o"
$CC -mfloat-abi=hard -nostdlib -shared -Wl,--no-undefined,--gc-sections \
    -Wl,-rpath-link,"$LIBS" \
    "$OUT/mtf2_hook_module.o" "$OUT/libc_compat_old.o" \
    -Wl,--no-as-needed "$LIBS/libdl-2.11.2.so" "$LIBS/libc-2.11.2.so" \
    -lgcc -o "$OUT/a6400-mtf2-hook.so"
arm-linux-gnueabihf-readelf -lWdVs "$OUT/a6400-mtf2-hook.so" \
    > "$OUT/elf-compatibility.txt"
sha256sum "$OUT/a6400-mtf2-hook.so"
