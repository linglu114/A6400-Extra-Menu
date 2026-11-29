#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
OUT=${1:?output directory}
LIBS=${2:?original camera libc directory}

mkdir -p "$OUT"
CC=arm-linux-gnueabihf-gcc
COMMON="-march=armv7-a+fp -mfpu=vfpv3-d16 -mfloat-abi=hard -marm -Os -ffunction-sections -fdata-sections -Wall -Wextra -Werror -fno-stack-protector -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0"

$CC $COMMON -std=gnu11 -fPIE \
    -c "$ROOT/tools/a6400_mtf2_view_scan.c" -o "$OUT/view_scan.o"
$CC $COMMON -c "$ROOT/camera/film_settings_start.S" -o "$OUT/start.o"
$CC $COMMON -std=c11 -fPIE \
    -c "$ROOT/camera/libc_compat_old.c" -o "$OUT/libc_compat_old.o"
$CC -mfloat-abi=hard -nostdlib -pie \
    -Wl,-s,-e,_start,-z,now,--gc-sections,--dynamic-linker=/lib/ld-linux.so.3 \
    -Wl,-rpath-link,"$LIBS" \
    "$OUT/start.o" "$OUT/libc_compat_old.o" "$OUT/view_scan.o" \
    -Wl,--no-as-needed "$LIBS/libc-2.11.2.so" -lgcc \
    -o "$OUT/a6400-mtf2-view-scan.elf"

arm-linux-gnueabihf-readelf -lWdVs "$OUT/a6400-mtf2-view-scan.elf" \
    > "$OUT/elf-compatibility.txt"
sha256sum "$OUT/a6400-mtf2-view-scan.elf"
