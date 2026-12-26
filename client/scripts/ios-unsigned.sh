#!/usr/bin/env bash
# Run in client/ after expo prebuild, MPVKit setup and pod install.
set -euo pipefail
: "${VERSION_NAME:?provide the application version}"
shopt -s nullglob
workspaces=(ios/*.xcworkspace)
projects=(ios/*.xcodeproj)
if [[ ${#workspaces[@]} -ne 1 || ${#projects[@]} -ne 1 ]]; then
  echo "Expected one iOS project and workspace in client/ios" >&2
  exit 1
fi
scheme="$(xcodebuild -list -json -project "${projects[0]}" | jq -er '.project.schemes[0]')"
[[ -n "$scheme" ]]
stage="$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/tvbox-ios.XXXXXXXX")"
trap 'rm -rf "$stage"' EXIT
archive="$stage/TVBox.xcarchive"
xcodebuild archive -quiet \
  -workspace "${workspaces[0]}" -scheme "$scheme" -configuration Release \
  -sdk iphoneos -destination 'generic/platform=iOS' -archivePath "$archive" \
  ARCHS=arm64 CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" \
  ENABLE_USER_SCRIPT_SANDBOXING=NO COMPILER_INDEX_STORE_ENABLE=NO
apps=("$archive"/Products/Applications/*.app)
if [[ ${#apps[@]} -ne 1 ]]; then
  echo "Expected one app in the iOS archive" >&2
  exit 1
fi
mkdir -p dist "$stage/Payload"
ditto --norsrc --noextattr --noqtn "${apps[0]}" "$stage/Payload/$(basename "${apps[0]}")"
# Preserve executable permissions, symlinks and the top-level Payload directory.
(cd "$stage" && /usr/bin/zip -qry package.ipa Payload)
mv "$stage/package.ipa" "dist/TVBox-iOS-$VERSION_NAME-unsigned.ipa"
