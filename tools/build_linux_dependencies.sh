#!/bin/bash
set -e -x

# manylinux SDL3
MANYLINUX__SDL3__VERSION="3.4.0"
MANYLINUX__SDL3__URL="https://github.com/libsdl-org/SDL/releases/download/release-$MANYLINUX__SDL3__VERSION/SDL3-$MANYLINUX__SDL3__VERSION.tar.gz"
MANYLINUX__SDL3__FOLDER="SDL3-$MANYLINUX__SDL3__VERSION"

# manylinux SDL3_image
MANYLINUX__SDL3_IMAGE__VERSION="3.2.6"
MANYLINUX__SDL3_IMAGE__URL="https://github.com/libsdl-org/SDL_image/releases/download/release-$MANYLINUX__SDL3_IMAGE__VERSION/SDL3_image-$MANYLINUX__SDL3_IMAGE__VERSION.tar.gz"
MANYLINUX__SDL3_IMAGE__FOLDER="SDL3_image-$MANYLINUX__SDL3_IMAGE__VERSION"

# manylinux SDL3_mixer
MANYLINUX__SDL3_MIXER__VERSION="3.2.4"
MANYLINUX__SDL3_MIXER__URL="https://github.com/libsdl-org/SDL_mixer/releases/download/release-$MANYLINUX__SDL3_MIXER__VERSION/SDL3_mixer-$MANYLINUX__SDL3_MIXER__VERSION.tar.gz"
MANYLINUX__SDL3_MIXER__FOLDER="SDL3_mixer-$MANYLINUX__SDL3_MIXER__VERSION"

# manylinux SDL3_ttf
MANYLINUX__SDL3_TTF__VERSION="3.2.2"
MANYLINUX__SDL3_TTF__URL="https://github.com/libsdl-org/SDL_ttf/releases/download/release-$MANYLINUX__SDL3_TTF__VERSION/SDL3_ttf-$MANYLINUX__SDL3_TTF__VERSION.tar.gz"
MANYLINUX__SDL3_TTF__FOLDER="SDL3_ttf-$MANYLINUX__SDL3_TTF__VERSION"

# manylinux libpng
MANYLINUX__LIBPNG__VERSION="1.6.47"
MANYLINUX__LIBPNG__URL="https://downloads.sourceforge.net/project/libpng/libpng16/$MANYLINUX__LIBPNG__VERSION/libpng-$MANYLINUX__LIBPNG__VERSION.tar.gz"
MANYLINUX__LIBPNG__FOLDER="libpng-$MANYLINUX__LIBPNG__VERSION"

# Run the SDL library's external/download.sh, retrying if a git clone fails.
download_externals() {
  local attempt
  for attempt in 1 2 3; do
    if sh ./external/download.sh; then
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

# Clean the dependencies folder
rm -rf kivy-dependencies

# Create the dependencies folder
mkdir kivy-dependencies

# Download the dependencies
echo "Downloading dependencies..."
mkdir kivy-dependencies/download
pushd kivy-dependencies/download
curl -fL --retry 5 $MANYLINUX__SDL3__URL -o "${MANYLINUX__SDL3__FOLDER}.tar.gz"
curl -fL --retry 5 $MANYLINUX__SDL3_IMAGE__URL -o "${MANYLINUX__SDL3_IMAGE__FOLDER}.tar.gz"
curl -fL --retry 5 $MANYLINUX__SDL3_MIXER__URL -o "${MANYLINUX__SDL3_MIXER__FOLDER}.tar.gz"
curl -fL --retry 5 $MANYLINUX__SDL3_TTF__URL -o "${MANYLINUX__SDL3_TTF__FOLDER}.tar.gz"
curl -fL --retry 5 $MANYLINUX__LIBPNG__URL -o "${MANYLINUX__LIBPNG__FOLDER}.tar.gz"
popd

# Extract the dependencies into build folder
echo "Extracting dependencies..."
mkdir kivy-dependencies/build
pushd kivy-dependencies/build
tar -xzf ../download/${MANYLINUX__SDL3__FOLDER}.tar.gz
tar -xzf ../download/${MANYLINUX__SDL3_IMAGE__FOLDER}.tar.gz
tar -xzf ../download/${MANYLINUX__SDL3_MIXER__FOLDER}.tar.gz
tar -xzf ../download/${MANYLINUX__SDL3_TTF__FOLDER}.tar.gz
tar -xzf ../download/${MANYLINUX__LIBPNG__FOLDER}.tar.gz
popd

# Create distribution folder
echo "Creating distribution folder..."
mkdir kivy-dependencies/dist

# Build the dependencies
pushd kivy-dependencies/build

# Check if "python3" exists, otherwise use "python" as fallback (which is the case for manylinux)
if command -v python3 &> /dev/null; then
  PYTHON_EXECUTABLE=python3
else
  PYTHON_EXECUTABLE=python
fi 

IS_RPI=$($PYTHON_EXECUTABLE -c "import platform; print('1' if 'raspberrypi' in platform.uname() else '0')")
if [ "$(dpkg --print-architecture)" = "armhf" ]; then
  IS_ARMHF=1
else
  IS_ARMHF=0
fi

echo "-- Build SDL3"
pushd $MANYLINUX__SDL3__FOLDER
  cmake -S . -B build \
          -DCMAKE_INSTALL_PREFIX=../../dist \
          -DCMAKE_BUILD_TYPE=Release \
          -GNinja
  cmake --build build/ --config Release --verbose --parallel
  cmake --install build/ --config Release
popd


echo "-- Build libpng"
pushd $MANYLINUX__LIBPNG__FOLDER
  cmake -S . -B build \
          -DCMAKE_INSTALL_PREFIX=../../dist \
          -DCMAKE_BUILD_TYPE=Release \
          -DPNG_TESTS=OFF \
          -DPNG_EXECUTABLES=OFF \
          -GNinja
  cmake --build build/ --config Release --verbose --parallel
  cmake --install build/ --config Release
popd

echo "-- Build SDL3_mixer"
pushd $MANYLINUX__SDL3_MIXER__FOLDER
  download_externals

  sdl_mixer_builds_args=(
    -DCMAKE_POSITION_INDEPENDENT_CODE="ON"
    -DCMAKE_BUILD_TYPE="Release"
    -DCMAKE_INSTALL_PREFIX="../../dist"
    -DSDLMIXER_VENDORED="ON"
    -DSDLMIXER_MP3_MPG123="OFF"
    # libFLAC drops the last block (about 85 ms) of a FLAC file; dr_flac
    # plays it whole.
    -DSDLMIXER_FLAC_LIBFLAC="OFF"
    -DSDLMIXER_FLAC_DRFLAC="ON"
    -GNinja
  )

  # if platform is rpi or cross-compiling for rpi, we need to set additional flags
  if { [ "$IS_RPI" = "1" ] && [ "$IS_ARMHF" = "1" ]; } || [ "$KIVY_CROSS_PLATFORM" = "rpi" ]; then
    sdl_mixer_builds_args+=(-DCMAKE_C_FLAGS="-mfpu=neon-fp-armv8")
  fi

  cmake -B build "${sdl_mixer_builds_args[@]}"

  cmake --build build/ --config Release --parallel --verbose
  cmake --install build/ --config Release
popd

echo "-- Build SDL3_image"
pushd $MANYLINUX__SDL3_IMAGE__FOLDER
  download_externals
  cmake -B build -DBUILD_SHARED_LIBS=ON \
          -DCMAKE_BUILD_TYPE=Release \
          -DSDLIMAGE_VENDORED=ON \
          -DSDLIMAGE_AVIF=OFF \
          -DCMAKE_INSTALL_PREFIX=../../dist -GNinja
  cmake --build build/ --config Release --parallel --verbose
  cmake --install build/ --config Release
popd

echo "-- Build SDL3_ttf"
pushd $MANYLINUX__SDL3_TTF__FOLDER
  download_externals
  cmake -B build-cmake \
          -DBUILD_SHARED_LIBS=ON \
          -DSDLTTF_HARFBUZZ=ON \
          -DFT_DISABLE_PNG=OFF \
          -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
          -DCMAKE_BUILD_TYPE=Release \
          -DCMAKE_INSTALL_PREFIX=../../dist \
          -DSDLTTF_VENDORED=ON -GNinja
  cmake --build build-cmake --config Release --verbose
  cmake --install build-cmake/ --config Release --verbose
popd

popd

echo "-- Build ThorVG (shared)"
# ThorVG is built as a shared library on Linux so that ``auditwheel
# repair`` - invoked automatically by cibuildwheel in
# ``.github/workflows/manylinux_wheels.yml`` - can bundle it into
# ``kivy.libs/`` with a hash-mangled soname and rewrite the extension's
# RPATH. ``tools/build_thorvg.sh`` is the single source of truth for
# the pinned ThorVG version and Meson options; setting
# ``THORVG_SHARED=1`` switches it from the default static-archive build
# to ``--default-library=shared`` and installs ``libthorvg-1.so.*`` into
# ``kivy-dependencies/dist/lib/`` where setup.py picks it up via
# ``-lthorvg-1``.
THORVG_SHARED=1 bash "$(dirname "$0")/build_thorvg.sh"

# Skia is prebuilt and linked statically into kivy.lib.skia. There is no build
# for 32 bit, such as the Raspberry Pi wheels; Kivy then leaves the wrapper out.
case "$(uname -m)" in
  x86_64 | aarch64)
    echo "-- Download Skia"
    bash "$(dirname "$0")/fetch_skia.sh"
    ;;
esac
