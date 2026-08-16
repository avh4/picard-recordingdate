#!/bin/bash

set -euxo pipefail

# Picard v3 loads plugins from directories under its plugin folder, each named
# "<module name>_<manifest uuid>". Installing means putting the plugin's files
# there; there is no zip to build.

UUID="c7aa802b-f150-467a-95fb-6759b8f43a5d"
PLUGIN_DIR_NAME="recordingdate_$UUID"

case "$(uname -s)" in
    Darwin) DEFAULT_PLUGIN_ROOT="$HOME/Library/Application Support/MusicBrainz/Picard/plugins3" ;;
    *)      DEFAULT_PLUGIN_ROOT="${XDG_DATA_HOME:-$HOME/.local/share}/MusicBrainz/Picard/plugins3" ;;
esac

PLUGIN_ROOT="${PICARD_PLUGIN_DIR:-$DEFAULT_PLUGIN_ROOT}"
TARGET="$PLUGIN_ROOT/$PLUGIN_DIR_NAME"

mkdir -p "$TARGET"
cp -v __init__.py recording_date.py MANIFEST.toml README.md "$TARGET/"

echo "Installed to $TARGET"
echo "Restart Picard, then enable the plugin in Options > Plugins."
