#!/bin/sh
# Remap the built-in "ubuntu" user (uid/gid 1000) to the host user's uid/gid so
# files created in bind mounts are owned by the host user, then drop to ubuntu.
#
# When not started as root (the default USER 1000), there is nothing to remap.
set -e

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
