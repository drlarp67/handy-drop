#!/bin/bash
# Prueft im Simulator: gute Dateien landen in Fotos, eine kaputte bleibt liegen.
set -euo pipefail
cd "$(dirname "$0")"
id=$(xcrun simctl list devices available -j | python3 -c 'import json,sys
print([d["udid"] for v in json.load(sys.stdin)["devices"].values() for d in v if "iPhone" in d["name"]][-1])')
xcrun simctl bootstatus "$id" -b >/dev/null
xcrun simctl install "$id" build/iphonesimulator/HandyDrop.app
xcrun simctl privacy "$id" grant photos-add de.handydrop.app
drop=$(xcrun simctl get_app_container "$id" de.handydrop.app data)/Documents/Handy-Drop
dcim=$HOME/Library/Developer/CoreSimulator/Devices/$id/data/Media/DCIM
count() { find "$dcim" -type f \( -iname '*.mp4' -o -iname '*.jpg' -o -iname '*.png' -o -iname '*.gif' \) 2>/dev/null | wc -l | tr -d ' '; }
before=$(count)
mkdir -p "$drop"; cp test/* "$drop/"; echo quatsch > "$drop/kaputt.mp4"
xcrun simctl launch "$id" de.handydrop.app
for _ in $(seq 60); do [ "$(ls "$drop")" = kaputt.mp4 ] && break; sleep 1; done
sleep 2
cp test/bild.jpg "$drop/spaeter.jpg"   # kommt an, waehrend die App schon offen ist
for _ in $(seq 20); do [ "$(ls "$drop")" = kaputt.mp4 ] && break; sleep 1; done
sleep 2
xcrun simctl io "$id" screenshot build/screenshot.png
echo "Uebrig: $(ls "$drop")"; echo "Neu in Fotos: $(( $(count) - before )), erwartet: $(( $(ls test | wc -l) + 1 ))"
[ "$(ls "$drop")" = kaputt.mp4 ] && [ $(( $(count) - before )) -eq $(( $(ls test | wc -l) + 1 )) ]
