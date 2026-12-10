#!/usr/bin/env bash
set -euo pipefail

: "${ANDROID_SIGNING:?Configure the Android release signer}"
android_home="${ANDROID_HOME:?Missing Android SDK}"
signer=$(find "$android_home/build-tools" -type f -name apksigner | sort -V | tail -n 1)
test -x "$signer"
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
umask 077
printf '%s' "$ANDROID_SIGNING" | jq -er '.keystore' | base64 --decode > "$dir/key.p12"
NXEMUP_KEY_PASSWORD=$(printf '%s' "$ANDROID_SIGNING" | jq -er '.password')
printf '::add-mask::%s\n' "$NXEMUP_KEY_PASSWORD"
export NXEMUP_KEY_PASSWORD
unset ANDROID_SIGNING
shopt -s nullglob
apks=(artifacts/android/*.apk)
[[ "${#apks[@]}" -eq 1 ]]
"$signer" sign --ks "$dir/key.p12" --ks-key-alias nxemup --ks-pass env:NXEMUP_KEY_PASSWORD \
  --out "$dir/signed.apk" "${apks[0]}"
"$signer" verify "$dir/signed.apk"
mv "$dir/signed.apk" "${apks[0]}"
