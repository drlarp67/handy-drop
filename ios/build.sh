#!/bin/bash
# Baut die App ohne Xcode-Projekt: build.sh iphoneos|iphonesimulator  ->  build/<ziel>/HandyDrop.app
set -euo pipefail
cd "$(dirname "$0")"
sdk=$1; suffix=""; [ "$sdk" = iphonesimulator ] && suffix="-simulator"
app=build/$sdk/HandyDrop.app
rm -rf "$app"; mkdir -p "$app"
xcrun -sdk "$sdk" swiftc -parse-as-library -O -module-name HandyDrop \
  -target "arm64-apple-ios17.0$suffix" App.swift -o "$app/HandyDrop"
cp Info.plist Icon60x60@2x.png Icon60x60@3x.png "$app/"
[ "$sdk" = iphonesimulator ] && plutil -replace CFBundleSupportedPlatforms -json '["iPhoneSimulator"]' "$app/Info.plist"
plutil -lint "$app/Info.plist"
codesign --force --sign - "$app"
