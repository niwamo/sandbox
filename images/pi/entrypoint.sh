#!/bin/bash

# Automatically authenticate pi with OpenRouter from the environment.
#
# pi reads provider credentials from ~/.pi/agent/auth.json -- the same file its
# interactive `/login` command writes. When OPENROUTER_API_KEY is set we write (or
# merge) the openrouter entry there, so pi is authenticated on startup without any
# interactive login. Any other providers already present in auth.json (e.g. from a
# mounted host config) are preserved.

set -e

if [ -n "${OPENROUTER_API_KEY:-}" ]; then
    auth_dir="$HOME/.pi/agent"
    auth_file="$auth_dir/auth.json"
    mkdir -p "$auth_dir"
    if [ -f "$auth_file" ]; then
        tmp=$(mktemp)
        jq --arg key "$OPENROUTER_API_KEY" \
            '.openrouter = {type: "api_key", key: $key}' "$auth_file" >"$tmp"
        mv "$tmp" "$auth_file"
    else
        jq -n --arg key "$OPENROUTER_API_KEY" \
            '{openrouter: {type: "api_key", key: $key}}' >"$auth_file"
    fi
    chmod 600 "$auth_file"
fi

exec "$@"
