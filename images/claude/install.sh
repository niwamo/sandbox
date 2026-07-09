#!/bin/bash

# a slightly stripped-down version of
# https://claude.ai/install.sh

set -e

DOWNLOAD_BASE_URL="https://downloads.claude.ai/claude-code-releases"
DOWNLOAD_DIR="$HOME/.claude/downloads"
PLATFORM="linux-x64"

echo "Starting Claude Code installation"

mkdir -p "$DOWNLOAD_DIR"

# Always download latest version (which has the most up-to-date installer)
version=$(curl "$DOWNLOAD_BASE_URL/latest") # returns just a version number

echo "Downloading version $version of the installer"

# Download manifest and extract checksum
manifest_json=$(curl "$DOWNLOAD_BASE_URL/$version/manifest.json")

# Use jq if available, otherwise fall back to pure bash parsing
checksum=$(echo "$manifest_json" | jq -r ".platforms[\"$PLATFORM\"].checksum // empty")

echo "Checksum for validation: $checksum"

# Validate checksum format (SHA256 = 64 hex characters)
if [ -z "$checksum" ] || [[ ! "$checksum" =~ ^[a-f0-9]{64}$ ]]; then
    echo "Platform $PLATFORM not found in manifest" >&2
    exit 1
fi

# Download and verify
binary_path="$DOWNLOAD_DIR/claude-$version-$PLATFORM"
if ! curl "$DOWNLOAD_BASE_URL/$version/$PLATFORM/claude" -o "$binary_path"; then
    echo "Download failed" >&2
    rm -f "$binary_path"
    exit 1
fi

actual=$(sha256sum "$binary_path" | cut -d' ' -f1)

echo "Actual checksum: $checksum"

if [ "$actual" != "$checksum" ]; then
    echo "Checksum verification failed" >&2
    rm -f "$binary_path"
    exit 1
fi

chmod +x "$binary_path"

# Run claude install to set up launcher and shell integration
echo "Setting up Claude Code..."
"$binary_path" install

rm -f "$binary_path"

echo -e "\nInstallation complete!\n"
