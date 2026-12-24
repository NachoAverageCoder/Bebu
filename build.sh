#!/bin/bash
set -eu
cd "$(dirname "$0")"
mkdir -p dist
case "$1" in
linux)
    stage=$(mktemp -d)
    mkdir -p "$stage"/{DEBIAN,usr/bin,usr/share/{bebu,applications}}
    cat > "$stage/DEBIAN/control" <<EOF
Package: bebu-preview
Version: 0.1.0
Architecture: amd64
Maintainer: Bebu contributors <bebu@example.invalid>
Depends: python3 (>= 3.12), python3 (<< 3.13), python3-venv, python3-tk, pulseaudio-utils, zenity, libgomp1
Description: Bebu local caption preview for Linux Mint 22
 Downloads a Python environment and speech weights at first launch.
EOF
    install -m755 linux/bebu "$stage/usr/bin/bebu-preview"
    cp linux/bebu-preview.desktop "$stage/usr/share/applications/"
    cp bebu.py caption_core.py languages.json linux/{playback.py,requirements.txt} "$stage/usr/share/bebu/"
    dpkg-deb --root-owner-group --build "$stage" dist/Bebu-0.1-Mint22-amd64.deb ;;
windows)
    : "${TOOLS:?Set TOOLS to extracted Windows uv directory}"
    makensis -V2 -DTOOLS="$TOOLS" windows/setup.nsi ;;
*) exit 2 ;;
esac
