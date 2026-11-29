#!/bin/sh
# Compile freestanding softfp ARM code with the installed hard-float-named
# cross compiler.  -static prevents an ELF interpreter from being synthesized
# for the loader shim; the project otherwise supplies -nostdlib explicitly.
exec /usr/bin/arm-linux-gnueabihf-gcc -static "$@"
