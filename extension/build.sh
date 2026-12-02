#!/bin/bash
# Builds frontend/public/souffleur-extension.zip with the backend URL baked in.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
URL=$(grep REACT_APP_BACKEND_URL $ROOT/frontend/.env | cut -d '=' -f2)
TMP=$(mktemp -d)
mkdir -p "$TMP/souffleur-extension"
cp $ROOT/extension/* "$TMP/souffleur-extension/"
sed -i "s#__BACKEND_URL__#${URL}#g" "$TMP/souffleur-extension/background.js" "$TMP/souffleur-extension/popup.js"
rm -f "$TMP/souffleur-extension/build.sh"
(cd "$TMP/souffleur-extension" && rm -f $ROOT/frontend/public/souffleur-extension.zip && zip -qr $ROOT/frontend/public/souffleur-extension.zip .)
rm -rf "$TMP"
echo "built"
