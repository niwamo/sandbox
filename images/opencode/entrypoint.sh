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

exec "$@"
