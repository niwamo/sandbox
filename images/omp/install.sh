#!/bin/bash

# Installs the omp coding agent (Oh My Pi, https://omp.sh). omp runs on Bun, so we
# first fetch a pinned Bun runtime from its GitHub releases (mirroring what
# https://bun.sh/install does, but without piping a remote script into a shell),
# then install the pinned omp package globally with Bun.

set -e

BUN_VERSION="1.3.14"
OMP_VERSION="16.3.2"
BUN_DIR="$HOME/.bun"
BUN_BIN="$BUN_DIR/bin"

case "$(uname -m)" in
x86_64) bun_arch="x64" ;;
aarch64 | arm64) bun_arch="aarch64" ;;
*)
    echo "Unsupported architecture: $(uname -m)" >&2
    exit 1
    ;;
esac

filename="bun-linux-${bun_arch}.zip"
url="https://github.com/oven-sh/bun/releases/download/bun-v${BUN_VERSION}/${filename}"

echo "Installing Bun ${BUN_VERSION} (linux-${bun_arch})"

mkdir -p "$BUN_BIN"
tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT

if ! curl -fsSL "$url" -o "$tmp_dir/$filename"; then
    echo "Download failed: $url" >&2
    exit 1
fi

unzip -q "$tmp_dir/$filename" -d "$tmp_dir"
mv "$tmp_dir/bun-linux-${bun_arch}/bun" "$BUN_BIN/bun"
chmod 755 "$BUN_BIN/bun"

echo "Installing omp ${OMP_VERSION}"
export BUN_INSTALL="$BUN_DIR"
"$BUN_BIN/bun" install -g "@oh-my-pi/pi-coding-agent@${OMP_VERSION}"

echo "Installed omp to $BUN_BIN/omp"
