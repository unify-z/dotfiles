#!/bin/bash
for i in $(seq 1 10); do
    [ -S "$XDG_RUNTIME_DIR/bus" ] && break
    sleep 1
done
echo -n "" | gnome-keyring-daemon --unlock --daemonize --components=secrets
