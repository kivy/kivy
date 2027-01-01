#!/bin/bash
# Downloads the Skia static libraries that kivy.lib.skia links, checks their
# sha256, and unpacks them for setup.py. This script is the single source of
# truth for the Skia version Kivy uses.
#
# Usage: tools/fetch_skia.sh [platform]
#   platform: windows-x64, linux-x64, linux-arm64, macos-universal2,
#             android-arm64, android-x64, ios-arm64, iosSim-arm64 or
#             iosSim-x64. Default: the machine this runs on.
#
# Inputs (optional):
#   SKIA_INSTALL_PREFIX  Where to put it (default: kivy-dependencies/dist/skia)
#   SKIA_BASE_URL        Where to download from, for example a mirror, or a
#                        file:// URL of a folder that has the archives
#
# Result: <prefix>/<platform>, with the headers and a lib folder. setup.py finds
# it through KIVY_DEPS_ROOT, or through KIVY_SKIA_DIR=<prefix>/<platform>.
# For Android, it looks in dist/skia, next to the other Android libraries.
#
# To update Skia, change SKIA_RELEASE and every sha256. GitHub shows them next
# to each file of the release. Use only APIs that exist in google/skia, because
# this fork adds its own.
set -e -o pipefail

SKIA_RELEASE="m159-5955d74787"
SKIA_BASE_URL="${SKIA_BASE_URL:-https://github.com/JetBrains/skia/releases/download/${SKIA_RELEASE}}"
SKIA_INSTALL_PREFIX="${SKIA_INSTALL_PREFIX:-$(pwd)/kivy-dependencies/dist/skia}"

sha256_for() {
  case "$1" in
    windows-x64) echo 6da9dd4330d974492915cc2553ceeee108c97b5666ab48d82dbab02c2411a3cc ;;
    linux-x64) echo 5e6de37f4e327f3eda6efdabad2e220b3fa85122335bc34379040badc369c414 ;;
    linux-arm64) echo cda57b3c6334c0382bfc8c86335a43fe40dfb6cb2b88413d29ec356d2fffcbcd ;;
    macos-arm64) echo 5c013743acac522a77d465a83afed9702c428480ee0678e38729d98ab1923539 ;;
    macos-x64) echo b112ea0c6b0ed7003d8408288b2199e7a9fb014649ab40dd306f5e863a60e2ec ;;
    android-arm64) echo 2bfa95c4a480949146f677cb883a5f29d36c572ba3ab2004a64edc91a3c1c8eb ;;
    android-x64) echo f40c95213d602f9fbd01ef1c3c77ec9129a7cf788e3abee01c394278f333a5e2 ;;
    ios-arm64) echo eb13c0c7e92ce8e4f540ee31188a3d1f849b39ba918d9d08122a678f2a9294a0 ;;
    iosSim-arm64) echo ab75c0069ff39d1daa0fc0e9f5133aa10d0ad832990aa201ec4cce6830786e54 ;;
    iosSim-x64) echo eb73133eeca00680ca17abe173a945624626fbf19ab035fc731e28e96422a43b ;;
    *) echo "fetch_skia.sh: no Skia build for '$1'" >&2; return 1 ;;
  esac
}

host_platform() {
  case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) echo linux-x64 ;;
    Linux-aarch64) echo linux-arm64 ;;
    Darwin-*) echo macos-universal2 ;;
    MINGW*-x86_64 | MSYS*-x86_64) echo windows-x64 ;;
    *) echo "fetch_skia.sh: no Skia build for $(uname -s) $(uname -m)" >&2; return 1 ;;
  esac
}

sha256_of() {
  if command -v sha256sum > /dev/null; then
    sha256sum "$1" | cut -d ' ' -f 1
  else
    shasum -a 256 "$1" | cut -d ' ' -f 1
  fi
}

# fetch <platform> <folder>: download, check and unpack one archive.
fetch() {
  local name="Skia-${SKIA_RELEASE}-${1%-*}-Release-${1##*-}.zip"
  local expected actual
  expected="$(sha256_for "$1")"
  echo "Downloading ${name}"
  curl -fL --retry 5 "${SKIA_BASE_URL}/${name}" -o "${work}/${name}"
  actual="$(sha256_of "${work}/${name}")"
  if [ "$actual" != "$expected" ]; then
    echo "fetch_skia.sh: wrong sha256 for ${name}" >&2
    echo "  expected ${expected}" >&2
    echo "  got      ${actual}" >&2
    return 1
  fi
  # Keep only the parts Kivy uses. The public headers need some from src. unzip
  # could pick them itself, but its patterns work differently in Git Bash.
  if command -v unzip > /dev/null; then
    unzip -q "${work}/${name}" -d "${work}/all"
  else
    # GitHub's Windows runners have no unzip.
    python -m zipfile -e "${work}/${name}" "${work}/all"
  fi
  mkdir -p "$2"
  mv "${work}/all/include" "${work}/all/modules" "${work}/all/src" "$2"
  mv "${work}/all/out/Release-$1" "$2/lib"
  rm -r "${work:?}/all" "${work:?}/${name}"
}

target="${1:-$(host_platform)}"
dest="${SKIA_INSTALL_PREFIX}/${target}"
if [ "$(cat "${dest}/SKIA_RELEASE" 2> /dev/null)" = "$SKIA_RELEASE" ]; then
  echo "Skia ${SKIA_RELEASE} is already in ${dest}"
  exit 0
fi

mkdir -p "$SKIA_INSTALL_PREFIX"
work="$(mktemp -d "${SKIA_INSTALL_PREFIX}/fetch.XXXXXX")"
trap 'rm -rf "$work"' EXIT

if [ "$target" = macos-universal2 ]; then
  fetch macos-arm64 "${work}/arm64"
  fetch macos-x64 "${work}/x64"
  mv "${work}/arm64" "${work}/new"
  for lib in "${work}"/new/lib/*.a; do
    lipo -create "$lib" "${work}/x64/lib/$(basename "$lib")" -output "${lib}.fat"
    mv "${lib}.fat" "$lib"
  done
else
  fetch "$target" "${work}/new"
fi

case "$target" in
  android-*)
    # The ICU data in the Android libraries is 9.3 MB, mostly for formatting and
    # sorting. The Windows build has a file with only what text layout needs,
    # the same as on Linux and macOS: 3.9 MB. skia_glue.cpp links that instead.
    fetch windows-x64 "${work}/windows"
    mv "${work}/windows/lib/icudtl.dat" "${work}/new/lib"
    ;;
esac

# Written last, so that an interrupted run is never taken for a finished one.
echo "$SKIA_RELEASE" > "${work}/new/SKIA_RELEASE"
rm -rf "$dest"
mv "${work}/new" "$dest"
echo "Skia ${SKIA_RELEASE} is in ${dest}"
