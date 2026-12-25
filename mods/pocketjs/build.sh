#!/bin/sh
# build.sh POCKETJS OUT.bin: build the dashboard with a git checkout of https://github.com/pocket-nexus/pocketjs, which stays unchanged.
# Needs bun, clang, lld, llvm and rustup with: rustup component add rust-src --toolchain 1.98.1; rustup target add wasm32-unknown-unknown --toolchain 1.98.1
# The work folder ($NUVI_BUILD or ~/.cache/nuvi-pocketjs) takes about 1 GB. The first build takes some minutes, the next ones seconds.
set -e
rev=df64484c                                                    # PocketJS 0.18.0 and later fixes. Newer versions can need changes here
here=$(cd "$(dirname "$0")" && pwd) checkout=$(cd "$1" && pwd) work=${NUVI_BUILD:-$HOME/.cache/nuvi-pocketjs}
case $2 in /*) out=$2;; *) out=$PWD/$2;; esac
if [ ! -e "$work/.ready" ]; then
    mkdir -p "$work"
    git -C "$checkout" archive $rev | tar -x -C "$work"
    cd "$work"
    bun install --frozen-lockfile
    bun tools/wasm.ts
    sed -i 's|^    "programs/ipodnano",|&\n    "programs/nuvi",|' Cargo.toml
    touch .ready
fi
cd "$work"
rm -rf programs/nuvi
mkdir programs/nuvi
cp -r "$here/app" "$here/src" "$here/Cargo.toml" programs/nuvi/
export NUVI_GENERATED="$work/.pocket-build/generated/nuvi"
bun tools/pocket.ts compile --config programs/nuvi/app/pocket.host.config.ts --project-root . --aot --out "$NUVI_GENERATED"
RUSTC_BOOTSTRAP=1 CARGO_PROFILE_RELEASE_LTO=true CARGO_PROFILE_RELEASE_PANIC=abort cargo +1.98.1 build --release -p nuvi-dashboard \
    --target armv5te-none-eabi -Z build-std=core,alloc -Z build-std-features=compiler-builtins-mem --target-dir target-nuvi
clang --target=armv5te-none-eabi -mthumb -O2 -ffreestanding -fno-builtin -fshort-wchar -Wall -c "$here/host.c" -o target-nuvi/host.o
clang --target=armv5te-none-eabi -marm -O2 -ffreestanding -fno-builtin -Wall -c "$here/float.c" -o target-nuvi/float.o
cat > target-nuvi/link.ld <<'END'
SECTIONS { . = 0x11651000; .all : { *(.start) *(.text*) *(.rodata*) *(.data*) *(.got*) } .bss : { _bss = .; *(.bss*) *(COMMON) } _end = .;
           ASSERT(_end < 0x11830000, "too large: less than 1 MB left for heap and stack")
           /DISCARD/ : { *(.ARM.* .comment .note* .eh_frame*) } }
END
ld.lld --gc-sections -e app -T target-nuvi/link.ld target-nuvi/host.o target-nuvi/float.o target-nuvi/armv5te-none-eabi/release/libnuvi_dashboard.a -o target-nuvi/dash.elf
llvm-objcopy -O binary target-nuvi/dash.elf "$out"
echo "$out: $(wc -c < "$out") bytes"
