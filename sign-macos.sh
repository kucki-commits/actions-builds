#!/bin/bash
set -euo pipefail
umask 077
cd "${RUNNER_TEMP:?}"

# macOS Bash 3.2 can continue after a failed [[ ... ]] even under set -e.
if [[ ${1:-} == prepare ]]; then
    [[ "$EXPECTED_SHA" =~ ^[a-f0-9]{64}$ ]] || exit 1
    printf '%s  unsigned.zip\n' "$EXPECTED_SHA" | shasum -a 256 -c -
    mkdir input
    ditto -x -k unsigned.zip input
    link=$(find input -type l -print -quit)
    [[ -z "$link" ]] || exit 1
    apps=(input/*.app)
    [[ ${#apps[@]} == 1 && -d "${apps[0]}" ]] || exit 1
    codesign --verify --deep --strict "${apps[0]}"
    exit 0
fi

[[ ${1:-} == sign ]] || exit 1
: "${P12_BASE64:?}" "${P12_PASSWORD:?}"
identity_data=$P12_BASE64
password=$P12_PASSWORD
unset P12_BASE64 P12_PASSWORD
work=$(mktemp -d "$RUNNER_TEMP/sign.XXXXXXXX")
chain="$work/job.keychain-db"
cleanup() {
    security delete-keychain "$chain" >/dev/null 2>&1 || true
    rm -rf -- "$work"
}
trap cleanup EXIT
key=$(openssl rand -hex 32)
security create-keychain -p "$key" "$chain"
security unlock-keychain -p "$key" "$chain"
printf '%s' "$identity_data" | base64 -D > "$work/identity.p12"
security import "$work/identity.p12" -k "$chain" -P "$password" -T /usr/bin/codesign >/dev/null
rm "$work/identity.p12"
unset password identity_data
security set-key-partition-list -S apple-tool:,apple: -s -k "$key" "$chain" >/dev/null
unset key
identity=$(security find-identity -v -p codesigning "$chain" | awk '/"Developer ID Application:/ {print $2}')
[[ "$identity" =~ ^[A-F0-9]{40}$ ]] || exit 1
apps=(input/*.app)
[[ ${#apps[@]} == 1 && -d "${apps[0]}" ]] || exit 1
app=${apps[0]}
codesign --force --keychain "$chain" --sign "$identity" --timestamp --options runtime "$app"
codesign --verify --deep --strict -R='anchor apple generic and certificate leaf[field.1.2.840.113635.100.6.1.13] exists' "$app"
ditto -c -k --keepParent "$app" signed.zip
shasum -a 256 signed.zip
