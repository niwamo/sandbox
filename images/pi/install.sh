#!/bin/bash

# Installs the pi coding agent CLI (https://pi.dev) from npm, pinned to a known
# version. --ignore-scripts skips the package's lifecycle scripts (pi ships
# prebuilt), matching pi.dev's own npm install guidance. A user-local prefix keeps
# the global install writable without root.

set -e

VERSION="0.80.3"
PREFIX="$HOME/.npm-global"

echo "Installing pi coding agent ${VERSION}"

npm config set prefix "$PREFIX"
npm install -g --ignore-scripts "@earendil-works/pi-coding-agent@${VERSION}"

echo "Installed pi to $PREFIX/bin/pi"
