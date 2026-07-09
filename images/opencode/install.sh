#!/bin/bash

# Installs the opencode CLI (https://opencode.ai) from its GitHub releases.
# This mirrors what https://opencode.ai/install does, but pinned to a known
# version and without piping a remote script into a shell.

set -e

VERSION="1.17.12"
INSTALL_DIR="$HOME/.opencode/bin"

case "$(uname -m)" in
x86_64) arch="x64" ;;
aarch64 | arm64) arch="arm64" ;;
*)
    echo "Unsupported architecture: $(uname -m)" >&2
    exit 1
    ;;
esac

filename="opencode-linux-${arch}.tar.gz"
url="https://github.com/anomalyco/opencode/releases/download/v${VERSION}/${filename}"

echo "Installing opencode ${VERSION} (linux-${arch})"

mkdir -p "$INSTALL_DIR"
tmp_dir=$(mktemp -d)
trap 'rm -rf "$tmp_dir"' EXIT

if ! curl -fsSL "$url" -o "$tmp_dir/$filename"; then
    echo "Download failed: $url" >&2
    exit 1
fi

# The archive contains a single self-contained `opencode` binary.
tar -xzf "$tmp_dir/$filename" -C "$tmp_dir"
mv "$tmp_dir/opencode" "$INSTALL_DIR/opencode"
chmod 755 "$INSTALL_DIR/opencode"

echo "Installed opencode to $INSTALL_DIR/opencode"
