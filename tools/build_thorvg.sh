#!/bin/bash
# Builds ThorVG and installs it into Kivy's shared dependencies tree so
# that setup.py can link ``kivy.lib.thorvg._thorvg`` against it. Produces
# a static archive by default; set ``THORVG_SHARED=1`` for a shared
# library (used by Linux + macOS desktop wheels).
#
# This script is the single source of truth for:
#   * the pinned ThorVG version,
#   * the Meson build options (engine / loaders / extras / static-vs-shared)
#     that the ``kivy.lib.thorvg._thorvg`` Cython wrapper expects, and
#   * the ugly platform-specific glue (Windows link.exe collision, macOS
#     universal2 via multi-arch Apple Clang, Ubuntu multiarch libdir)
#     that we previously had to duplicate in multiple CI workflows.
#
# Inputs (all optional):
#   THORVG_VERSION              ThorVG git tag to build (default 1.1.4)
#   THORVG_BUILD_ROOT           Source/build scratch dir
#                               (default: $(pwd)/kivy-dependencies/build/thorvg)
#   THORVG_INSTALL_PREFIX       Final install prefix
#                               (default: $(pwd)/kivy-dependencies/dist)
#   THORVG_SHARED               "1" to build a shared library
#                               (``--default-library=shared``) instead of the
#                               default static archive. Kivy's desktop wheels
#                               use shared on Linux (bundled into
#                               ``kivy.libs/`` by ``auditwheel repair``) and
#                               on macOS (wrapped as ``KivyThorVG.framework``
#                               and embedded by ``delocate-wheel``). Windows
#                               stays on the static default because Kivy's
#                               Windows pipeline does not run a wheel-repair
#                               step. Default: "0".
#
#                               Note: ``THORVG_SHARED`` only flips
#                               ``--default-library``. The (confusingly named)
#                               ThorVG ``-Dstatic`` Meson option controls
#                               loader-plugin bundling, not library kind, and
#                               is *always* passed as ``true`` below so the
#                               bundled LodePNG / JPGd codecs are linked into
#                               libthorvg directly on every platform.
#   MACOSX_DEPLOYMENT_TARGET    macOS min version passed as
#                               ``-mmacosx-version-min`` (and exported for
#                               Apple Clang). Ignored off macOS and when
#                               THORVG_IOS / THORVG_ANDROID is set.
#                               Default: "10.15" (matches the wheel baseline
#                               in tools/build_macos_dependencies.sh).
#   THORVG_MACOS_UNIVERSAL      "1" to build a universal2 (x86_64 + arm64)
#                               archive/dylib on macOS by passing both
#                               ``-arch`` flags to Apple Clang in a single
#                               meson invocation (same trick libpng uses via
#                               ``CMAKE_OSX_ARCHITECTURES="x86_64;arm64"``).
#                               Ignored on non-macOS and ignored when
#                               THORVG_IOS is set. Default: "1" on macOS
#                               (matches libpng in the same tree).
#   THORVG_IOS                  When set to "iphoneos" or "iphonesimulator",
#                               cross-compile for that iOS SDK slice instead
#                               of building for the macOS host.  Full Xcode
#                               must be installed and selected via
#                               ``xcode-select`` (the iphoneos /
#                               iphonesimulator SDKs are not shipped with
#                               the Command Line Tools package alone).
#
#                               iOS builds always force THORVG_SHARED=1:
#                               the resulting dylib must be wrapped into a
#                               ``.framework`` bundle by
#                               ``tools/macos_framework_wrapper.sh`` and
#                               assembled into an XCFramework.  A static
#                               archive cannot be used as an xcframework
#                               slice.
#
#                               Deployment target: iOS 16.0 (matches the
#                               ANGLE xcframework — the highest minimum
#                               already present in the Kivy iOS bundle).
#
#                               THORVG_MACOS_UNIVERSAL is forced to 0 when
#                               this is set. Default: "" (disabled; builds
#                               for the host platform).
#   THORVG_ANDROID              When set to "arm64-v8a" or "x86_64" (the
#                               two ABIs Kivy's Android wheel already
#                               targets - see the ``dist/libs/<abi>``
#                               convention in ``setup.py``), cross-compile
#                               ThorVG for that Android ABI using the NDK's
#                               LLVM toolchain instead of building for the
#                               host platform. Requires ``ANDROID_NDK_HOME``
#                               (or ``ANDROID_NDK_ROOT``) to point at an
#                               installed NDK (r23+, for the unified LLVM
#                               binutils).
#
#                               Android builds always force THORVG_SHARED=0
#                               (static): Kivy's Android wheel build has no
#                               wheel-repair step (see
#                               ``[tool.cibuildwheel.android]`` in
#                               ``pyproject.toml``, same rationale as the
#                               Windows static path above), so the archive
#                               is linked directly into
#                               ``kivy.lib.thorvg._thorvg.so`` with no
#                               separate ``libthorvg.so`` to bundle.
#
#                               API level: 21, matching
#                               ``ANDROID_API_LEVEL`` in ``pyproject.toml``.
#
#                               Installs the archive under
#                               ``<prefix>/libs/<abi>/libthorvg.a`` (headers
#                               under the ABI-independent
#                               ``<prefix>/include/thorvg-1/``) rather than
#                               the flat ``<prefix>/lib/`` used by every
#                               other platform, so it drops straight into
#                               the same ``dist/libs/<abi>/`` tree the
#                               Android SDL3 libraries already use. Default:
#                               "" (disabled; builds for the host platform).
#
# Requires ``meson``, ``ninja``, ``curl``, ``tar``, ``patch``, and a working
# C++14 toolchain on PATH. On Windows, the caller must have already sourced the
# MSVC environment (e.g. via ``ilammy/msvc-dev-cmd``).
# On iOS (THORVG_IOS set), full Xcode is also required (xcrun must resolve
# the named SDK).
# On Android (THORVG_ANDROID set), an installed NDK is also required
# (ANDROID_NDK_HOME / ANDROID_NDK_ROOT).

set -e -x

# Absolute path to this script's directory, used to locate cross-files
# (tools/meson-cross-ios-*.ini) regardless of CWD.
_SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

THORVG_VERSION="${THORVG_VERSION:-1.1.4}"
THORVG_BUILD_ROOT="${THORVG_BUILD_ROOT:-$(pwd)/kivy-dependencies/build/thorvg}"
THORVG_INSTALL_PREFIX="${THORVG_INSTALL_PREFIX:-$(pwd)/kivy-dependencies/dist}"
THORVG_SHARED="${THORVG_SHARED:-0}"
THORVG_IOS="${THORVG_IOS:-}"
THORVG_ANDROID="${THORVG_ANDROID:-}"

# Detect Windows (git-bash / msys / cygwin) so we can keep the rest of the
# script POSIX-style while still emitting .lib / handling link.exe.
IS_WINDOWS=0
case "${OSTYPE:-}" in
  msys*|cygwin*|win32*) IS_WINDOWS=1 ;;
esac
if [ "${OS:-}" = "Windows_NT" ] && [ "$IS_WINDOWS" = "0" ]; then
  IS_WINDOWS=1
fi

IS_MACOS=0
if [ "$(uname -s 2>/dev/null || echo)" = "Darwin" ]; then
  IS_MACOS=1
fi

# Fast-fail with an actionable message if the tooling is missing. This is
# cheaper than parsing meson/ninja output later.
_missing=""
for tool in meson ninja curl tar patch; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    _missing="$_missing $tool"
  fi
done
if [ -n "$_missing" ]; then
  echo "FATAL: build_thorvg.sh requires these tools on PATH:$_missing" >&2
  echo "  On CI, install them in the workflow step that precedes this" >&2
  echo "  script, e.g.:" >&2
  echo "    pip install --upgrade meson ninja      # cross-platform" >&2
  echo "    apt-get install -y meson ninja-build   # Ubuntu / Debian" >&2
  echo "    brew install meson ninja               # macOS" >&2
  exit 1
fi

# Default to universal2 on macOS so the static archive matches the other
# dependencies (SDL3, libpng) that ``build_macos_dependencies.sh`` already
# produces universal2. The caller can opt out for a single-arch local
# build via ``THORVG_MACOS_UNIVERSAL=0``.
# When THORVG_IOS is set we are cross-compiling for a specific iOS SDK
# slice (not the macOS host), so the universal2 path is irrelevant and
# THORVG_SHARED is forced to 1 — the dylib must be wrapped into a
# .framework bundle; a static archive cannot serve as an xcframework slice.
if [ -n "$THORVG_IOS" ]; then
  THORVG_MACOS_UNIVERSAL=0
  THORVG_SHARED=1
elif [ -n "$THORVG_ANDROID" ]; then
  THORVG_MACOS_UNIVERSAL=0
  THORVG_SHARED=0
elif [ "$IS_MACOS" = "1" ]; then
  THORVG_MACOS_UNIVERSAL="${THORVG_MACOS_UNIVERSAL:-1}"
else
  THORVG_MACOS_UNIVERSAL=0
fi

# Apple Clang reads MACOSX_DEPLOYMENT_TARGET from the environment, but
# meson -Dc_args replaces the default flags (including -mmacosx-version-min).
# Honor the same env var the SDL/libpng xcodebuild/cmake paths use.
_MACOS_MINVER=""
if [ "$IS_MACOS" = "1" ] && [ -z "$THORVG_IOS" ] && [ -z "$THORVG_ANDROID" ]; then
  export MACOSX_DEPLOYMENT_TARGET="${MACOSX_DEPLOYMENT_TARGET:-10.15}"
  _MACOS_MINVER="-mmacosx-version-min=${MACOSX_DEPLOYMENT_TARGET}"
fi

mkdir -p "$THORVG_BUILD_ROOT"
mkdir -p "$THORVG_INSTALL_PREFIX"

# ---------------------------------------------------------------------------
# 1. Fetch + extract the ThorVG source tarball (cache-friendly).
# ---------------------------------------------------------------------------
_THORVG_SRC_DIR="$THORVG_BUILD_ROOT/thorvg-$THORVG_VERSION"
_THORVG_TARBALL="$THORVG_BUILD_ROOT/thorvg-$THORVG_VERSION.tar.gz"

if [ ! -d "$_THORVG_SRC_DIR" ]; then
  if [ ! -f "$_THORVG_TARBALL" ]; then
    _curl_retry="--retry 5"
    if [ "$IS_WINDOWS" = "1" ]; then
      # Plain --retry skips TLS errors, such as schannel failing to reach the
      # certificate revocation server. Windows only, because it needs curl
      # 7.71 and the Linux build images may have an older one.
      _curl_retry="$_curl_retry --retry-all-errors"
    fi
    # shellcheck disable=SC2086
    curl -fsSL $_curl_retry \
      -o "$_THORVG_TARBALL" \
      "https://github.com/thorvg/thorvg/archive/refs/tags/v${THORVG_VERSION}.tar.gz"
  fi
  tar -xzf "$_THORVG_TARBALL" -C "$THORVG_BUILD_ROOT"
fi

# ---------------------------------------------------------------------------
# 1b. Apply Kivy's ThorVG source patches (tools/thorvg-patches/*.patch).
#
# Each patch fixes an upstream ThorVG bug that Kivy hits and explains
# itself in its header. The reverse dry-run keeps this idempotent when the
# source tree is reused from a previous run. A patch that no longer applies
# (e.g. after a THORVG_VERSION bump) fails the build on purpose: drop it
# once the pinned release carries an equivalent fix, otherwise rebase it.
# ---------------------------------------------------------------------------
for _patch in "$_SCRIPT_DIR"/thorvg-patches/*.patch; do
  [ -f "$_patch" ] || continue
  if patch -d "$_THORVG_SRC_DIR" -p1 -R --dry-run -s -f < "$_patch" >/dev/null 2>&1; then
    echo "ThorVG patch already applied: $(basename "$_patch")"
  else
    patch -d "$_THORVG_SRC_DIR" -p1 -N -s < "$_patch"
  fi
done

# ---------------------------------------------------------------------------
# 2. Windows: put MSVC's link.exe ahead of Git-for-Windows's GNU link.exe.
#
# ``vcvarsall.bat`` / ``ilammy/msvc-dev-cmd`` put MSVC's tools on PATH, but
# under Git Bash (including this script) ``/usr/bin`` comes first, so
# Git-for-Windows's ``/usr/bin/link.exe`` (GNU coreutils) wins. Meson probes
# link.exe during MSVC detection and bails with ``Found GNU link.exe instead
# of MSVC link.exe``. MSVC's link.exe sits next to cl.exe, so that folder
# goes first on PATH for this script. (Renaming Git's link.exe instead needs
# admin rights on a normal Git install.)
# ---------------------------------------------------------------------------
if [ "$IS_WINDOWS" = "1" ]; then
  _MSVC_CL="$(command -v cl || true)"
  if [ -z "$_MSVC_CL" ]; then
    echo "cl.exe not found: run from an MSVC developer environment" \
      "(vcvarsall.bat, or ilammy/msvc-dev-cmd in CI)" >&2
    exit 1
  fi
  export PATH="$(dirname "$_MSVC_CL"):$PATH"
  echo "Using $(command -v link) for linking"
fi

# ---------------------------------------------------------------------------
# 3. Configure + compile + install.
#
# Meson option notes (keep in sync with .github/workflows/test_thorvg_wrapper.yml):
#   -Dextra=           disables the two defaulted ``extra`` features
#                      (``lottie_exp``, ``openmp``). The CPU renderer
#                      unconditionally ``#include <omp.h>`` when the
#                      ``openmp`` extra is enabled, but Apple Clang does
#                      not ship libomp, and the wrapper already calls
#                      ``tvg_engine_init(SW, threads=0)``, so OpenMP is
#                      dead code for Kivy. ``lottie_exp`` pulls in the
#                      JerryScript JS engine for Lottie expression support
#                      (~130 extra compile units); none of the Kivy
#                      providers (svg / svg-image / lottie) need it.
#   -Dloaders=...      svg + lottie + ttf for vector content, plus png +
#                      jpg so that raster assets *embedded* in SVG
#                      data-URIs and Lottie ``<image>`` layers decode.
#                      Combined with ``-Dstatic=true`` below, ThorVG
#                      links its **bundled** self-contained codecs
#                      (LodePNG for PNG, JPGd for JPEG, in
#                      ``src/modules/{png,jpg}/static/``) directly into
#                      libthorvg on every platform - no external
#                      ``libpng`` / ``libturbojpeg`` runtime
#                      dependency, no pkg-config / Homebrew detection
#                      to break universal2 builds. See the
#                      ``-Dstatic=true`` note below for the actual
#                      switch that selects the bundled path.
#   -Dstatic=true      Loader-plugin bundling switch (poorly named:
#                      this is *not* the same as
#                      ``--default-library=static``). When ``true``,
#                      ``src/modules/{png,jpg}/meson.build`` skips
#                      ``subdir('external')`` and unconditionally
#                      compiles the bundled codecs in
#                      ``src/modules/{png,jpg}/static/``. When ``false`` (the
#                      ThorVG default), Meson tries pkg-config and
#                      then falls back to ``cc.find_library('turbojpeg')``
#                      / ``cc.find_library('png')``, which uses the
#                      compiler's link search path
#                      (``/usr/local/lib`` on Intel macOS,
#                      ``/opt/homebrew/lib`` on Apple Silicon) and
#                      links Homebrew's single-arch dylibs into our
#                      universal2 ``libthorvg-1.dylib`` - which then
#                      fails with ``found architecture 'x86_64',
#                      required architecture 'arm64'`` (or vice versa)
#                      on whichever slice Homebrew did not provide.
#                      We always force ``true`` below, regardless of
#                      ``THORVG_SHARED``, so libthorvg is fully
#                      self-contained on Linux / macOS / Windows.
#   -Dsimd=false       ThorVG 1.1 flipped this default to ``true``
#                      (AVX2 on x86, NEON on ARM). Keep the scalar CPU
#                      rasterizer that ThorVG 1.0.x shipped by default:
#                      Meson picks the SIMD flavour from a single compile
#                      check against the *host* CPU family and writes one
#                      shared ``config.h``, which does not fit the
#                      multi-arch macOS universal2 and iOS simulator
#                      builds (``-arch x86_64 -arch arm64`` in one
#                      invocation) - the result would depend on the
#                      runner's CPU. The x86 AVX2 path is also compiled
#                      with ``/arch:AVX2`` / ``-mavx2`` into a translation
#                      unit that shares inline header code with the
#                      scalar path, so enabling it on Windows / Linux
#                      wheels needs testing on pre-AVX2 CPUs first.
#                      Turning SIMD on per platform is a separate change.
#   --libdir=lib       Meson on Debian/Ubuntu defaults to
#                      ``lib/x86_64-linux-gnu/`` multiarch, which setup.py
#                      does not probe. Force a flat install.
# ---------------------------------------------------------------------------
if [ "$THORVG_SHARED" = "1" ]; then
  _THORVG_DEFAULT_LIBRARY="shared"
else
  _THORVG_DEFAULT_LIBRARY="static"
fi

_thorvg_configure_and_install() {
  local build_dir="$1"
  local prefix="$2"
  shift 2

  # ``libdir`` is relative to ``prefix`` (matches Meson's own semantics).
  # Callers set _THORVG_LIBDIR before invoking this function to override
  # the default "lib"; THORVG_ANDROID uses "libs/<abi>" instead so the
  # archive lands directly under dist/libs/<abi>/, matching the flat
  # layout setup.py's Android SDL3 wiring already expects (see this
  # script's THORVG_ANDROID docs above). Headers always install to the
  # ABI-independent <prefix>/include/thorvg-1/, regardless of libdir.
  # (A plain positional arg would be ambiguous with the pass-through
  # meson args below, e.g. THORVG_IOS's leading "--cross-file".)
  local libdir="${_THORVG_LIBDIR:-lib}"

  pushd "$_THORVG_SRC_DIR"

  # Clean stale build dir from previous invocations (idempotent CI reruns).
  rm -rf "$build_dir"

  meson setup "$build_dir" \
    --buildtype=release \
    --default-library="$_THORVG_DEFAULT_LIBRARY" \
    --prefix="$prefix" \
    --libdir="$libdir" \
    -Dlog=false \
    -Dstatic=true \
    -Dthreads=false \
    -Dtests=false \
    -Dbindings=capi \
    -Dloaders=svg,lottie,png,jpg,ttf \
    -Dengines=cpu \
    -Dextra= \
    -Dsimd=false \
    "$@"

  meson compile -C "$build_dir"
  meson install -C "$build_dir"

  popd
}

if [ -n "$THORVG_IOS" ]; then
  # ---------------------------------------------------------------------------
  # iOS cross-compile path (THORVG_IOS=iphoneos | iphonesimulator).
  #
  # The SDK sysroot is resolved at runtime via xcrun so the build picks up
  # the SDK from whichever Xcode version is active (xcode-select -p).
  #
  # Deployment target: iOS 16.0.  This matches ANGLE xcframework
  # (the highest minimum already in the Kivy iOS bundle; SDL3 is 11.0 but
  # ANGLE at 16.0 is the effective floor for the whole bundle).
  #
  # -lc++ rationale: same as the macOS universal2 path below — Meson links
  # the final shared library with clang (not clang++), skipping libc++ auto-
  # linking.  Explicit -lc++ resolves std::__1::* against the SDK-bundled
  # libc++.tbd.
  # ---------------------------------------------------------------------------
  case "$THORVG_IOS" in
    iphoneos)
      _IOS_ARCHS="-arch arm64"
      _IOS_MINVER="-mios-version-min=16.0"
      _IOS_CROSS_FILE="$_SCRIPT_DIR/meson-cross-ios-device.ini"
      _IOS_LABEL="iOS device (arm64, iphoneos)"
      ;;
    iphonesimulator)
      _IOS_ARCHS="-arch arm64 -arch x86_64"
      _IOS_MINVER="-mios-simulator-version-min=16.0"
      _IOS_CROSS_FILE="$_SCRIPT_DIR/meson-cross-ios-sim.ini"
      _IOS_LABEL="iOS Simulator (universal arm64+x86_64, iphonesimulator)"
      ;;
    *)
      echo "FATAL: THORVG_IOS must be 'iphoneos' or 'iphonesimulator', got: '$THORVG_IOS'" >&2
      exit 1
      ;;
  esac

  _IOS_SDK_PATH="$(xcrun --sdk "$THORVG_IOS" --show-sdk-path)"
  echo "-- Build ThorVG ($_IOS_LABEL)"
  echo "   SDK        : $_IOS_SDK_PATH"
  echo "   Cross-file : $_IOS_CROSS_FILE"

  _thorvg_configure_and_install "build-$THORVG_IOS" "$THORVG_INSTALL_PREFIX" \
    --cross-file "$_IOS_CROSS_FILE" \
    -Dc_args="-isysroot $_IOS_SDK_PATH $_IOS_ARCHS $_IOS_MINVER" \
    -Dcpp_args="-isysroot $_IOS_SDK_PATH $_IOS_ARCHS $_IOS_MINVER" \
    -Dc_link_args="-isysroot $_IOS_SDK_PATH $_IOS_ARCHS $_IOS_MINVER" \
    -Dcpp_link_args="-isysroot $_IOS_SDK_PATH $_IOS_ARCHS $_IOS_MINVER -lc++"

  # Quick sanity check immediately after the build (before framework wrap).
  # The full post-install section below also verifies the dylib exists.
  _ios_dylib=$(find "$THORVG_INSTALL_PREFIX/lib" -maxdepth 2 \
    -name 'libthorvg*.dylib' 2>/dev/null | head -n1)
  if [ -n "$_ios_dylib" ]; then
    echo "--- iOS dylib architectures (lipo) ---"
    lipo -info "$_ios_dylib" || true
    echo "--- iOS dylib deployment target (LC_BUILD_VERSION / LC_VERSION_MIN) ---"
    otool -l "$_ios_dylib" | grep -A5 "LC_BUILD_VERSION\|LC_VERSION_MIN_IPHONEOS" || true
    echo "--- iOS dylib install name (LC_ID_DYLIB) ---"
    otool -D "$_ios_dylib" || true
  fi

elif [ -n "$THORVG_ANDROID" ]; then
  # ---------------------------------------------------------------------------
  # Android cross-compile path (THORVG_ANDROID=arm64-v8a | x86_64), matching
  # the two ABIs Kivy's Android wheel build already targets.
  #
  # Uses the NDK's unified (r23+) LLVM toolchain directly rather than a
  # separate python-for-android recipe: the plain "clang"/"clang++" driver
  # is put on PATH from the NDK's host-tag toolchain bin dir, and the
  # target triple + API level + sysroot are supplied via -Dc_args /
  # -Dcpp_args / -D*_link_args, mirroring how the iOS branch above keeps
  # the SDK sysroot out of the cross-file itself.
  #
  # Always static (THORVG_SHARED forced to 0 above): Kivy's Android wheel
  # pipeline has no wheel-repair step (see pyproject.toml
  # [tool.cibuildwheel.android]), so there is nowhere to bundle a separate
  # libthorvg.so - the archive links directly into
  # kivy.lib.thorvg._thorvg.so instead, same rationale as the Windows
  # static path.
  # ---------------------------------------------------------------------------
  _ANDROID_NDK_ROOT="${ANDROID_NDK_HOME:-${ANDROID_NDK_ROOT:-}}"
  if [ -z "$_ANDROID_NDK_ROOT" ]; then
    echo "FATAL: THORVG_ANDROID requires ANDROID_NDK_HOME (or ANDROID_NDK_ROOT) to point at an installed NDK" >&2
    exit 1
  fi

  case "$(uname -s 2>/dev/null || echo)" in
    Linux)  _ANDROID_NDK_HOST_TAG="linux-x86_64" ;;
    Darwin) _ANDROID_NDK_HOST_TAG="darwin-x86_64" ;;
    *)
      echo "FATAL: THORVG_ANDROID is only supported when building on Linux or macOS hosts" >&2
      exit 1
      ;;
  esac

  # Matches ANDROID_API_LEVEL in pyproject.toml's [tool.cibuildwheel.android].
  _ANDROID_API_LEVEL="${THORVG_ANDROID_API_LEVEL:-21}"
  _ANDROID_TOOLCHAIN_BIN="$_ANDROID_NDK_ROOT/toolchains/llvm/prebuilt/$_ANDROID_NDK_HOST_TAG/bin"
  _ANDROID_SYSROOT="$_ANDROID_NDK_ROOT/toolchains/llvm/prebuilt/$_ANDROID_NDK_HOST_TAG/sysroot"
  if [ ! -d "$_ANDROID_TOOLCHAIN_BIN" ]; then
    echo "FATAL: NDK LLVM toolchain not found at $_ANDROID_TOOLCHAIN_BIN (need NDK r23+)" >&2
    exit 1
  fi
  # Prepend so the NDK's plain "clang"/"clang++"/"llvm-ar"/"llvm-strip"
  # (referenced by tools/meson-cross-android-*.ini) resolve before any
  # host toolchain of the same name.
  export PATH="$_ANDROID_TOOLCHAIN_BIN:$PATH"

  case "$THORVG_ANDROID" in
    arm64-v8a) _ANDROID_TARGET="aarch64-linux-android${_ANDROID_API_LEVEL}" ;;
    x86_64)    _ANDROID_TARGET="x86_64-linux-android${_ANDROID_API_LEVEL}" ;;
    *)
      echo "FATAL: THORVG_ANDROID must be 'arm64-v8a' or 'x86_64', got: '$THORVG_ANDROID'" >&2
      exit 1
      ;;
  esac
  _ANDROID_CROSS_FILE="$_SCRIPT_DIR/meson-cross-android-$THORVG_ANDROID.ini"

  echo "-- Build ThorVG (Android $THORVG_ANDROID, API $_ANDROID_API_LEVEL)"
  echo "   NDK        : $_ANDROID_NDK_ROOT"
  echo "   Target     : $_ANDROID_TARGET"
  echo "   Cross-file : $_ANDROID_CROSS_FILE"

  # libdir="libs/<abi>" (relative to prefix) so the archive lands at
  # <prefix>/libs/<abi>/libthorvg.a - see _thorvg_configure_and_install's
  # _THORVG_LIBDIR docs above.
  _THORVG_LIBDIR="libs/$THORVG_ANDROID" \
  _thorvg_configure_and_install "build-android-$THORVG_ANDROID" "$THORVG_INSTALL_PREFIX" \
    --cross-file "$_ANDROID_CROSS_FILE" \
    -Dc_args="--target=$_ANDROID_TARGET --sysroot=$_ANDROID_SYSROOT" \
    -Dcpp_args="--target=$_ANDROID_TARGET --sysroot=$_ANDROID_SYSROOT" \
    -Dc_link_args="--target=$_ANDROID_TARGET --sysroot=$_ANDROID_SYSROOT" \
    -Dcpp_link_args="--target=$_ANDROID_TARGET --sysroot=$_ANDROID_SYSROOT"

elif [ "$THORVG_MACOS_UNIVERSAL" = "1" ]; then
  # Single-invocation universal2 build (matches libpng's CMake
  # ``-DCMAKE_OSX_ARCHITECTURES="x86_64;arm64"`` path in
  # tools/build_macos_dependencies.sh).
  #
  # Passing multiple ``-arch`` flags to Apple Clang produces universal2
  # object files in a single compile; ``ar`` / ``libtool`` then archive
  # them directly into a fat static library - no lipo-merge, no second
  # meson invocation, and critically no arm64 cross-compile sanity check
  # that would fail on Intel runners (``macos-15-intel`` in
  # test_osx_python.yml) where Meson can't execute the freshly built
  # arm64 ``sanitycheckcpp.exe`` binary (``[Errno 86] Bad CPU type in
  # executable``). Universal2 binaries run natively on both arches so
  # the sanity check succeeds regardless of host CPU.
  echo "-- Build ThorVG (universal2 via single meson invocation)"
  # ``-lc++`` on the link line is only needed for the shared build
  # (``THORVG_SHARED=1`` -> libthorvg-1.1.dylib). Meson invokes Apple
  # Clang as ``clang`` (not ``clang++``) for the final link step of
  # this target, which skips libc++ auto-linking and leaves every
  # ``std::__1::*`` reference unresolved on both slices; the error
  # surfaces first on the x86_64 slice with
  # ``Undefined symbols for architecture x86_64: "std::__1::mutex::lock()"``.
  # Adding ``-lc++`` explicitly resolves libc++ via ``/usr/lib/libc++.dylib``
  # (universal fat binary shipped by the Xcode CLT) for both slices.
  # For the static archive path (``ar`` just bundles .o files, no link
  # resolution) the flag is harmless - ``ar`` ignores ``-l*``.
  _thorvg_configure_and_install "build" "$THORVG_INSTALL_PREFIX" \
    -Dc_args="-arch x86_64 -arch arm64 $_MACOS_MINVER" \
    -Dcpp_args="-arch x86_64 -arch arm64 $_MACOS_MINVER" \
    -Dc_link_args="-arch x86_64 -arch arm64 $_MACOS_MINVER" \
    -Dcpp_link_args="-arch x86_64 -arch arm64 $_MACOS_MINVER -lc++"

  # Verify the produced archive / dylib is actually fat. ``lipo -info``
  # covers both ``libthorvg-1.a`` (static path) and
  # ``libthorvg-1.dylib`` (``THORVG_SHARED=1`` path); Apple's linker
  # handles universal2 for both output kinds given the multi-``-arch``
  # flags above.
  _fat_bin=$(find "$THORVG_INSTALL_PREFIX/lib" -maxdepth 2 \
    \( -name 'libthorvg*.a' -o -name 'libthorvg*.dylib' \) | head -n1)
  if [ -n "$_fat_bin" ]; then
    lipo -info "$_fat_bin" || true
  fi
else
  if [ -n "$_MACOS_MINVER" ]; then
    _thorvg_configure_and_install "build" "$THORVG_INSTALL_PREFIX" \
      -Dc_args="$_MACOS_MINVER" \
      -Dcpp_args="$_MACOS_MINVER" \
      -Dc_link_args="$_MACOS_MINVER" \
      -Dcpp_link_args="$_MACOS_MINVER"
  else
    _thorvg_configure_and_install "build" "$THORVG_INSTALL_PREFIX"
  fi
fi

# ---------------------------------------------------------------------------
# 4. Post-install: verify and (for static builds) normalise the archive name.
#
# Static builds:
#   Rename the produced archive to ``libthorvg.a`` (Unix) / ``thorvg.lib``
#   (Windows) so that setup.py's ``libraries=['thorvg']`` resolves cleanly
#   without having to know the ThorVG soversion.
#
# Shared builds (``THORVG_SHARED=1``):
#   No renaming - setup.py uses ``-lthorvg-1`` which matches Meson's
#   versioned output (``libthorvg-1.so.X`` on Linux, ``libthorvg-1.dylib``
#   on macOS). ``auditwheel repair`` / ``delocate-wheel`` / the framework
#   wrapper in ``build_macos_dependencies.sh`` take it from there. We still
#   fail fast here if Meson silently produced only a static archive.
#
# Android builds installed under ``<prefix>/libs/<abi>/`` instead of the
# flat ``<prefix>/lib/`` (see the THORVG_ANDROID branch above), so resolve
# the libdir accordingly here too.
# ---------------------------------------------------------------------------
if [ -n "$THORVG_ANDROID" ]; then
  _libdir="$THORVG_INSTALL_PREFIX/libs/$THORVG_ANDROID"
else
  _libdir="$THORVG_INSTALL_PREFIX/lib"
fi
echo "--- Contents of $_libdir ---"
ls -lR "$_libdir" || true

if [ "$THORVG_SHARED" = "1" ]; then
  if [ "$IS_MACOS" = "1" ]; then
    _shared_files=$(find "$_libdir" -maxdepth 3 -name 'libthorvg*.dylib' \
      2>/dev/null)
  else
    _shared_files=$(find "$_libdir" -maxdepth 3 -name 'libthorvg*.so*' \
      2>/dev/null)
  fi
  if [ -z "$_shared_files" ]; then
    echo "FATAL: THORVG_SHARED=1 but no shared ThorVG library found under $_libdir" >&2
    exit 1
  fi
  echo "--- ThorVG shared library (THORVG_SHARED=1) ---"
  echo "$_shared_files"
  # For iOS slices, show the dynamic library dependencies so the caller
  # can confirm the dylib is self-contained (no Homebrew paths leaked in)
  # before passing it to macos_framework_wrapper.sh.
  if [ -n "$THORVG_IOS" ]; then
    echo "--- iOS dylib link dependencies (otool -L) ---"
    otool -L $(echo "$_shared_files" | head -n1) || true
  fi
elif [ "$IS_WINDOWS" = "1" ]; then
  src=$(find "$_libdir" -maxdepth 3 \
    \( -name 'thorvg*.lib' -o -name 'libthorvg*.a' \) 2>/dev/null | head -n1)
  [ -n "$src" ] || {
    echo "FATAL: no ThorVG static archive found under $_libdir" >&2
    exit 1
  }
  cp "$src" "$_libdir/thorvg.lib"
else
  src=$(find "$_libdir" -maxdepth 3 -name 'libthorvg*.a' 2>/dev/null | head -n1)
  [ -n "$src" ] || {
    echo "FATAL: no ThorVG static archive found under $_libdir" >&2
    exit 1
  }
  cp "$src" "$_libdir/libthorvg.a"
fi

echo "--- After normalisation ---"
ls -l "$_libdir"
