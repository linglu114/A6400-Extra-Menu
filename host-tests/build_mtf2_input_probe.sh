#!/bin/sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
OUT=${1:?output directory}
LIBS=${2:?camera libc directory}
mkdir -p "$OUT"

CC=arm-linux-gnueabihf-gcc
COMMON="-march=armv7-a+fp -mfpu=vfpv3-d16 -mfloat-abi=hard -Os -Wall -Wextra -Werror -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0"

$CC $COMMON -DA6400_MTF2_HOOK_DIAG=1 -DA6400_MTF2_INPUT_PROBE_ONLY=1 \
    -ffunction-sections -fdata-sections -mthumb -fPIC \
    -c "$ROOT/camera/mtf2_hook_module.c" -o "$OUT/mtf2_hook_module.o"
$CC $COMMON -ffunction-sections -fdata-sections -mthumb -fPIC \
    -c "$ROOT/camera/mtf2_input_probe.c" -o "$OUT/mtf2_input_probe.o"
$CC $COMMON -mthumb -fPIC -c "$ROOT/camera/libc_compat_old.c" \
    -o "$OUT/libc_compat_old.o"
$CC -mfloat-abi=hard -nostdlib -shared -Wl,--no-undefined,--gc-sections -Wl,-s \
    -Wl,-rpath-link,"$LIBS" \
    "$OUT/mtf2_hook_module.o" "$OUT/mtf2_input_probe.o" \
    "$OUT/libc_compat_old.o" \
    -Wl,--no-as-needed "$LIBS/libdl-2.11.2.so" \
    "$LIBS/libc-2.11.2.so" -lgcc -o "$OUT/a6400-mtf2-hook.so"

$CC $COMMON -marm -c "$ROOT/camera/film_settings_start.S" \
    -o "$OUT/start.o"
$CC $COMMON -marm -c "$ROOT/tools/a6400_mtf2_status_monitor.c" \
    -o "$OUT/status_monitor.o"
$CC -mfloat-abi=hard -nostdlib -pie -Wl,-z,now \
    -Wl,--dynamic-linker,/lib/ld-linux.so.3 \
    -Wl,-rpath-link,"$LIBS" \
    "$OUT/start.o" "$OUT/status_monitor.o" "$OUT/libc_compat_old.o" \
    -Wl,--no-as-needed "$LIBS/libc-2.11.2.so" -lgcc \
    -o "$OUT/a6400-mtf2-status-monitor.elf"

arm-linux-gnueabihf-readelf -lWdVs "$OUT/a6400-mtf2-hook.so" \
    > "$OUT/hook-elf-compatibility.txt"
arm-linux-gnueabihf-readelf -lWdVs "$OUT/a6400-mtf2-status-monitor.elf" \
    > "$OUT/monitor-elf-compatibility.txt"
sha256sum "$OUT/a6400-mtf2-hook.so" \
    "$OUT/a6400-mtf2-status-monitor.elf"
