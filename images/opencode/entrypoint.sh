#!/bin/bash

# Automatically authenticate opencode with OpenRouter from the environment.
#
# opencode reads provider credentials from ~/.local/share/opencode/auth.json -- the
# same file its interactive `/connect` command writes. When OPENROUTER_API_KEY is
# set we write (or merge) the openrouter entry there, so opencode is authenticated
# on startup without any interactive login. Any other providers already present in
# auth.json (e.g. from a mounted host config) are preserved.

set -e

if [ -n "${OPENROUTER_API_KEY:-}" ]; then
    auth_dir="$HOME/.local/share/opencode"
    auth_file="$auth_dir/auth.json"
    mkdir -p "$auth_dir"
    if [ -f "$auth_file" ]; then
        tmp=$(mktemp)
        jq --arg key "$OPENROUTER_API_KEY" \
            '.openrouter = {type: "api", key: $key}' "$auth_file" >"$tmp"
        mv "$tmp" "$auth_file"
    else
        jq -n --arg key "$OPENROUTER_API_KEY" \
            '{openrouter: {type: "api", key: $key}}' >"$auth_file"
    fi
    chmod 600 "$auth_file"
fi

# Remap the built-in "ubuntu" user (uid/gid 1000) to the host user's uid/gid so
# files created in bind mounts are owned by the host user, then drop to ubuntu.
#
# When not started as root (the default USER 1000), there is nothing to remap.

if [ "$(id -u)" != "0" ]; then
    exec "$@"
fi

target_uid="${SANDBOX_UID:-$(id -u ubuntu)}"
target_gid="${SANDBOX_GID:-$(id -g ubuntu)}"

if [ "$target_gid" != "$(id -g ubuntu)" ]; then
    if getent group "$target_gid" >/dev/null; then
        usermod -g "$target_gid" ubuntu
    else
        groupmod -g "$target_gid" ubuntu
    fi
fi

if [ "$target_uid" != "$(id -u ubuntu)" ]; then
    usermod -u "$target_uid" ubuntu
fi

# Own the home tree, staying on the home filesystem (-xdev) so we never chown
# into bind-mounted host directories, which already belong to the host user.
find /home/ubuntu -xdev -exec chown ubuntu:ubuntu {} +

exec setpriv --reuid=ubuntu --regid=ubuntu --init-groups env HOME=/home/ubuntu USER=ubuntu "$@"
