#!/bin/bash
set -e -x

# Builds Kivy's native dependencies for Windows (x64 or arm64) into
# kivy-dependencies/dist, the tree setup.py reads when KIVY_DEPS_ROOT is set.
#
# Run from Git Bash inside an MSVC developer environment for the target
# architecture (vcvarsall.bat x64|arm64, or ilammy/msvc-dev-cmd in CI), with
# cmake, ninja, meson, curl and git on PATH.
#
# Codecs and image libraries are SDL's vendored copies, linked statically into
# SDL3_mixer.dll and SDL3_image.dll (*_DEPS_SHARED=OFF): with the default
# (ON), SDL loads them by name at run time, which wheel repair tools cannot see.

WINDOWS__SDL3__VERSION="3.4.20"
WINDOWS__SDL3__URL="https://github.com/libsdl-org/SDL/releases/download/release-$WINDOWS__SDL3__VERSION/SDL3-$WINDOWS__SDL3__VERSION.tar.gz"
WINDOWS__SDL3__FOLDER="SDL3-${WINDOWS__SDL3__VERSION}"

WINDOWS__SDL3_IMAGE__VERSION="3.4.10"
WINDOWS__SDL3_IMAGE__URL="https://github.com/libsdl-org/SDL_image/releases/download/release-$WINDOWS__SDL3_IMAGE__VERSION/SDL3_image-$WINDOWS__SDL3_IMAGE__VERSION.tar.gz"
WINDOWS__SDL3_IMAGE__FOLDER="SDL3_image-${WINDOWS__SDL3_IMAGE__VERSION}"

WINDOWS__SDL3_MIXER__VERSION="3.2.4"
WINDOWS__SDL3_MIXER__URL="https://github.com/libsdl-org/SDL_mixer/releases/download/release-$WINDOWS__SDL3_MIXER__VERSION/SDL3_mixer-$WINDOWS__SDL3_MIXER__VERSION.tar.gz"
WINDOWS__SDL3_MIXER__FOLDER="SDL3_mixer-${WINDOWS__SDL3_MIXER__VERSION}"

WINDOWS__SDL3_TTF__VERSION="3.2.2"
WINDOWS__SDL3_TTF__URL="https://github.com/libsdl-org/SDL_ttf/releases/download/release-$WINDOWS__SDL3_TTF__VERSION/SDL3_ttf-$WINDOWS__SDL3_TTF__VERSION.tar.gz"
WINDOWS__SDL3_TTF__FOLDER="SDL3_ttf-${WINDOWS__SDL3_TTF__VERSION}"

WINDOWS__ZLIB__VERSION="1.3.1"
WINDOWS__ZLIB__URL="https://github.com/madler/zlib/releases/download/v$WINDOWS__ZLIB__VERSION/zlib-$WINDOWS__ZLIB__VERSION.tar.gz"
WINDOWS__ZLIB__FOLDER="zlib-${WINDOWS__ZLIB__VERSION}"

WINDOWS__LIBPNG__VERSION="1.6.47"
WINDOWS__LIBPNG__URL="https://downloads.sourceforge.net/project/libpng/libpng16/$WINDOWS__LIBPNG__VERSION/libpng-$WINDOWS__LIBPNG__VERSION.tar.gz"
WINDOWS__LIBPNG__FOLDER="libpng-${WINDOWS__LIBPNG__VERSION}"

# --retry-all-errors: plain --retry skips TLS errors, such as schannel failing
# to reach the certificate revocation server.
curl_args=(-fL --retry 5 --retry-all-errors)

# Run the SDL library's external/download.sh, retrying if a git clone fails.
#
# Some files in the nested submodules pass Windows' 260 character path limit
# when Kivy is in a deep folder, so git's long paths are turned on. This way
# reaches the submodules, and leaves the user's git config alone.
download_externals() {
  local attempt
  local n="${GIT_CONFIG_COUNT:-0}"
  for attempt in 1 2 3; do
    if env "GIT_CONFIG_COUNT=$((n + 1))" \
        "GIT_CONFIG_KEY_$n=core.longpaths" "GIT_CONFIG_VALUE_$n=true" \
        sh ./external/download.sh; then
      return 0
    fi
    echo "Download attempt $attempt of 3 failed" >&2
    if [ "$attempt" -lt 3 ]; then
      # git does not clone into the directories left by the failed attempt
      sed -n 's|^[[:space:]]*path = external/|external/|p' .gitmodules |
        while read -r path; do rm -rf "./$path"; done
      sleep 20
    fi
  done
  return 1
}

for tool in cl cmake ninja curl git tar; do
  if ! command -v "$tool" > /dev/null; then
    echo "$tool not found; run from an MSVC developer environment" >&2
    exit 1
  fi
done

# git's long paths (see download_externals) don't help the compiler: cl can't
# open files whose path has 260 characters or more, and says only that it
# "Cannot open source file". The whole build was tested in a folder this long.
MAX_FOLDER_LENGTH=90
FOLDER="$(pwd -W)"
if [ "${#FOLDER}" -gt "$MAX_FOLDER_LENGTH" ]; then
  echo "The path of $FOLDER is too long: ${#FOLDER} characters, and the" \
    "compiler needs $MAX_FOLDER_LENGTH or less. Move Kivy to a shorter path." >&2
  exit 1
fi

rm -rf kivy-dependencies
mkdir -p kivy-dependencies/download kivy-dependencies/build kivy-dependencies/dist
ROOT="$(pwd -W)/kivy-dependencies"
DIST="$ROOT/dist"
# zlib and libpng are only used by FreeType (color emoji bitmaps), linked
# statically into SDL3_ttf.dll, so they stay out of dist.
STATIC="$ROOT/static"

echo "Downloading dependencies..."
pushd kivy-dependencies/download
curl "${curl_args[@]}" "$WINDOWS__SDL3__URL" -o "${WINDOWS__SDL3__FOLDER}.tar.gz"
curl "${curl_args[@]}" "$WINDOWS__SDL3_IMAGE__URL" -o "${WINDOWS__SDL3_IMAGE__FOLDER}.tar.gz"
curl "${curl_args[@]}" "$WINDOWS__SDL3_MIXER__URL" -o "${WINDOWS__SDL3_MIXER__FOLDER}.tar.gz"
curl "${curl_args[@]}" "$WINDOWS__SDL3_TTF__URL" -o "${WINDOWS__SDL3_TTF__FOLDER}.tar.gz"
curl "${curl_args[@]}" "$WINDOWS__ZLIB__URL" -o "${WINDOWS__ZLIB__FOLDER}.tar.gz"
curl "${curl_args[@]}" "$WINDOWS__LIBPNG__URL" -o "${WINDOWS__LIBPNG__FOLDER}.tar.gz"
popd

echo "Extracting dependencies..."
pushd kivy-dependencies/build
for archive in ../download/*.tar.gz; do
  tar -xzf "$archive"
done

common_args=(
  -GNinja
  -DCMAKE_BUILD_TYPE=Release
  -DCMAKE_INSTALL_PREFIX="$DIST"
  -DCMAKE_PREFIX_PATH="$DIST"
)

echo "-- Build SDL3"
pushd "$WINDOWS__SDL3__FOLDER"
  cmake -S . -B build "${common_args[@]}" -DSDL_TESTS=OFF -DSDL_EXAMPLES=OFF
  cmake --build build --parallel
  cmake --install build
popd

echo "-- Build SDL3_mixer"
pushd "$WINDOWS__SDL3_MIXER__FOLDER"
  download_externals
  # game-music-emu is LGPL: off rather than linked statically.
  cmake -S . -B build "${common_args[@]}" \
    -DSDLMIXER_VENDORED=ON \
    -DSDLMIXER_DEPS_SHARED=OFF \
    -DSDLMIXER_MP3_MPG123=OFF \
    -DSDLMIXER_FLAC_LIBFLAC=OFF \
    -DSDLMIXER_FLAC_DRFLAC=ON \
    -DSDLMIXER_GME=OFF \
    -DSDLMIXER_TESTS=OFF \
    -DSDLMIXER_EXAMPLES=OFF
  cmake --build build --parallel
  cmake --install build
popd

echo "-- Build SDL3_image"
pushd "$WINDOWS__SDL3_IMAGE__FOLDER"
  download_externals
  cmake -S . -B build "${common_args[@]}" \
    -DSDLIMAGE_VENDORED=ON \
    -DSDLIMAGE_DEPS_SHARED=OFF \
    -DSDLIMAGE_AVIF=OFF \
    -DSDLIMAGE_SAMPLES=OFF \
    -DSDLIMAGE_TESTS=OFF
  cmake --build build --parallel
  cmake --install build
popd

echo "-- Build zlib (static)"
pushd "$WINDOWS__ZLIB__FOLDER"
  cmake -S . -B build -GNinja -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$STATIC" \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5
  cmake --build build --parallel --target zlibstatic
  mkdir -p "$STATIC/lib" "$STATIC/include"
  cp build/zlibstatic.lib "$STATIC/lib/"
  cp zlib.h build/zconf.h "$STATIC/include/"
popd

echo "-- Build libpng (static)"
pushd "$WINDOWS__LIBPNG__FOLDER"
  cmake -S . -B build -GNinja -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$STATIC" \
    -DZLIB_LIBRARY="$STATIC/lib/zlibstatic.lib" \
    -DZLIB_INCLUDE_DIR="$STATIC/include" \
    -DPNG_SHARED=OFF \
    -DPNG_STATIC=ON \
    -DPNG_TESTS=OFF \
    -DPNG_TOOLS=OFF \
    -DPNG_HARDWARE_OPTIMIZATIONS=OFF
  cmake --build build --parallel
  cmake --install build
popd

echo "-- Build SDL3_ttf"
pushd "$WINDOWS__SDL3_TTF__FOLDER"
  download_externals
  cmake -S . -B build "${common_args[@]}" \
    -DSDLTTF_VENDORED=ON \
    -DSDLTTF_HARFBUZZ=ON \
    -DSDLTTF_SAMPLES=OFF \
    -DFT_DISABLE_PNG=OFF \
    -DFT_REQUIRE_PNG=ON \
    -DPNG_LIBRARY="$STATIC/lib/libpng16_static.lib" \
    -DPNG_PNG_INCLUDE_DIR="$STATIC/include" \
    -DZLIB_LIBRARY="$STATIC/lib/zlibstatic.lib" \
    -DZLIB_INCLUDE_DIR="$STATIC/include"
  cmake --build build --parallel
  cmake --install build
popd

popd

echo "-- ANGLE (prebuilt, kivy/angle-builder release)"
# Nothing links against ANGLE: setup.py copies dist/angle into the wheel as
# package data (kivy/binary_deps/angle), and the sdl3 window gives SDL the
# absolute paths. KIVY_ANGLE_ARCHIVE names a local archive instead (an
# angle-builder CI artifact, before a release exists).
WINDOWS__ANGLE__VERSION="chromium-7151_rev2"
case "${VSCMD_ARG_TGT_ARCH:-x64}" in
  arm64) ANGLE_ARCH=arm64 ;;
  *) ANGLE_ARCH=x64 ;;
esac
WINDOWS__ANGLE__URL="https://github.com/kivy/angle-builder/releases/download/$WINDOWS__ANGLE__VERSION/angle-windows-$ANGLE_ARCH.tar.gz"
mkdir -p "$ROOT/build/angle" "$DIST/angle"
# --force-local: GNU tar reads C:/... (pwd -W, or a Windows path) as host:path.
if [ -n "${KIVY_ANGLE_ARCHIVE:-}" ]; then
  tar --force-local -xzf "$KIVY_ANGLE_ARCHIVE" -C "$ROOT/build/angle"
else
  curl "${curl_args[@]}" "$WINDOWS__ANGLE__URL" -o "$ROOT/download/angle-windows-$ANGLE_ARCH.tar.gz"
  tar --force-local -xzf "$ROOT/download/angle-windows-$ANGLE_ARCH.tar.gz" -C "$ROOT/build/angle"
fi
cp "$ROOT/build/angle/libEGL.dll" "$ROOT/build/angle/libGLESv2.dll"   "$ROOT/build/angle/LICENSE" "$DIST/angle/"

echo "-- Build ThorVG (static)"
bash "$(dirname "$0")/build_thorvg.sh"

# Prebuilt and static. When it isn't here, Kivy leaves kivy.lib.skia out.
case "${VSCMD_ARG_TGT_ARCH:-x64} ${VCToolsVersion:-}" in
  "x64 14."[0-3][0-9].*)
    echo "-- Skip Skia: it needs Visual Studio 2022 17.10 (MSVC 14.40) or newer"
    ;;
  x64*)
    echo "-- Download Skia"
    SKIA_INSTALL_PREFIX="$DIST/skia" \
      bash "$(dirname "$0")/fetch_skia.sh" windows-x64
    ;;
  *)
    echo "-- Skip Skia: it has no build for $VSCMD_ARG_TGT_ARCH"
    ;;
esac

echo "-- Collect licenses"
# Everything above ends up in the wheel (SDL3*.dll via delvewheel, ANGLE and
# these licenses via setup.py, ThorVG linked into kivy.lib.thorvg), most of
# it linked statically, so dist/licenses keeps one folder per component.
# SDL3 installs its own into dist/licenses/SDL3; the satellites install
# theirs, with their vendored codecs under optional/, into
# dist/share/licenses.
LICENSES="$DIST/licenses"
TTF_EXTERNAL="$ROOT/build/$WINDOWS__SDL3_TTF__FOLDER/external"
mkdir -p "$LICENSES"
cp -r "$DIST/share/licenses/." "$LICENSES/"
copy_license() {
  mkdir -p "$LICENSES/$1"
  cp "$2" "$LICENSES/$1/"
}
# Linked statically into SDL3_ttf.dll; its install doesn't list them.
copy_license zlib "$ROOT/build/$WINDOWS__ZLIB__FOLDER/LICENSE"
copy_license libpng "$ROOT/build/$WINDOWS__LIBPNG__FOLDER/LICENSE"
copy_license freetype "$TTF_EXTERNAL/freetype/LICENSE.TXT"
copy_license freetype "$TTF_EXTERNAL/freetype/docs/FTL.TXT"
copy_license harfbuzz "$TTF_EXTERNAL/harfbuzz/COPYING"
copy_license plutosvg "$TTF_EXTERNAL/plutosvg/LICENSE"
copy_license plutovg "$TTF_EXTERNAL/plutovg/LICENSE"
copy_license ANGLE "$DIST/angle/LICENSE"
for thorvg_license in "$ROOT"/build/thorvg/thorvg-*/LICENSE; do
  copy_license ThorVG "$thorvg_license"
done
