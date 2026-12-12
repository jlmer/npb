#!/usr/bin/env bash
# Give the patched NXEmu tree the NXemuPlus identity: name, application ids,
# icons and version number.  Run from the source root after the patches.
# Every edit must match, so an upstream rename stops the build instead of
# silently shipping the original identity.
set -euo pipefail

pipeline="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
version="${NXEMUP_VERSION:-}"
name=NXemuPlus

replace() { # file, literal text to find, replacement
    grep -qF -- "$2" "$1" || { echo "brand.sh: '$2' not found in $1" >&2; exit 1; }
    FROM="$2" TO="$3" perl -pi -e 'BEGIN { $f = $ENV{FROM}; $t = $ENV{TO} } s/\Q$f\E/$t/g' "$1"
}

cp -R "$pipeline/branding/assets/." .

replace src/nxemu/macos/Info.plist.in '<string>org.nxemu</string>' '<string>org.nxemu.plus</string>'
replace src/nxemu/macos/Info.plist.in '<string>NxEmu</string>' "<string>$name</string>"
replace src/nxemu/CMakeLists.txt 'MACOSX_BUNDLE_GUI_IDENTIFIER "org.nxemu"' 'MACOSX_BUNDLE_GUI_IDENTIFIER "org.nxemu.plus"'
replace src/nxemu/CMakeLists.txt 'MACOSX_BUNDLE_BUNDLE_NAME "NxEmu"' "MACOSX_BUNDLE_BUNDLE_NAME \"$name\""
replace src/android/app/build.gradle.kts 'applicationId = "org.nxemu"' 'applicationId = "org.nxemu.plus"'
replace src/android/app/src/main/res/values/strings.xml '>NxEmu</string>' ">$name</string>"

desktop=io.github.jlmer.nxemuplus
git mv src/nxemu/linux/io.github.N3xoX1.nxemu.desktop "src/nxemu/linux/$desktop.desktop"
replace "src/nxemu/linux/$desktop.desktop" 'Name=NxEmu' "Name=$name"
replace "src/nxemu/linux/$desktop.desktop" 'Icon=io.github.N3xoX1.nxemu' "Icon=$desktop"
replace src/script/build-appimage.sh 'io.github.N3xoX1.nxemu' "$desktop"
replace src/nxemu/ui/host/ui_window.cpp 'SDL_SetAppMetadata("NxEmu", nullptr, "io.github.N3xoX1.nxemu")' \
    "SDL_SetAppMetadata(\"$name\", nullptr, \"$desktop\")"

replace src/nxemu-core/version.h.in '#define VER_FILE_DESCRIPTION_STR    "NxEmu"' "#define VER_FILE_DESCRIPTION_STR    \"$name\""
replace src/nxemu-core/version.h.in '#define VER_PRODUCTNAME_STR         "NxEmu"' "#define VER_PRODUCTNAME_STR         \"$name\""
if [[ -n "$version" ]]; then
    [[ "$version" =~ ^([0-9]+)\.([0-9]+)\.([0-9]+)$ ]]
    for header in src/*/version.h.in; do
        replace "$header" 'VERSION_PREFIX              "Dev-"' 'VERSION_PREFIX              ""'
        perl -pi -e "s/^(#define VERSION_MAJOR\\s+)\\d+/\${1}${BASH_REMATCH[1]}/; s/^(#define VERSION_MINOR\\s+)\\d+/\${1}${BASH_REMATCH[2]}/; s/^(#define VERSION_REVISION\\s+)\\d+/\${1}${BASH_REMATCH[3]}/" "$header"
    done
fi

# The macOS app must not overwrite the original NxEmu.app when dragged to Applications.
replace src/nxemu/CMakeLists.txt 'OUTPUT_NAME "NxEmu"' "OUTPUT_NAME \"$name\""
replace src/nxemu/CMakeLists.txt 'Package and sign NxEmu.app' "Package and sign $name.app"
replace src/nxemu/CMakeLists.txt 'Refresh NxEmu.app' "Refresh $name.app"
replace src/script/package_dmg_macos.sh '/NxEmu.app"' "/$name.app\""
replace src/script/package_dmg_macos.sh '-volname NxEmu' "-volname $name"

# Stage only what we touched: the pipeline checkout (.pipeline) sits inside this tree.
git add -u
(cd "$pipeline/branding/assets" && find . -type f -print0) | xargs -0 -I{} git add -- "{}"
