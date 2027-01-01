#!/bin/bash
# Sets KIVY_TEST_AUDIO_FORMATS=all for the rest of the CI job when this push
# or pull request changes the audio providers, what they are built from or
# how they are installed and tested. Then the audio behavior tests play every
# format; otherwise each provider plays one (kivy/tests/audio_common.py).
# A change to a provider also gets a notice on the run: CI doesn't check how
# fast a provider is, so the timing checks should run on real hardware.
#
# Run as a workflow step with GH_TOKEN set. It reads GITHUB_EVENT_NAME,
# GITHUB_REPOSITORY, GITHUB_SHA and, from the workflow, PR_NUMBER (pull
# requests), BEFORE_SHA (pushes) and DEFAULT_BRANCH.
set -u

AUDIO_PATHS='^(kivy/core/audio_output/|kivy/tests/(test_audio_behavior\.py|audio_common\.py|audio_fixtures/)|pyproject\.toml$|tools/build_(linux|macos)_dependencies\.sh$|\.ci/(audio_formats\.sh|ubuntu_ci\.sh|osx_ci\.sh|windows_ci\.ps1)$|\.github/workflows/test_(ubuntu|windows|osx)_python\.yml$)'

all_formats() {
  echo "Audio tests play every format: $1"
  echo "KIVY_TEST_AUDIO_FORMATS=all" >> "$GITHUB_ENV"
  exit 0
}

case "$GITHUB_EVENT_NAME" in
  pull_request)
    files=$(gh api --paginate \
      "repos/$GITHUB_REPOSITORY/pulls/$PR_NUMBER/files" \
      --jq '.[].filename') || all_formats "could not list the changed files"
    ;;
  push)
    base=$BEFORE_SHA
    if [[ -z "$base" || "$base" =~ ^0+$ ]]; then
      # A new branch: compare with the default branch.
      base=$DEFAULT_BRANCH
    fi
    files=$(gh api "repos/$GITHUB_REPOSITORY/compare/$base...$GITHUB_SHA" \
      --jq '.files[].filename') || all_formats "could not list the changed files"
    ;;
  *)
    all_formats "event $GITHUB_EVENT_NAME"
    ;;
esac

changed=$(grep -E "$AUDIO_PATHS" <<< "$files")
if [[ -n "$changed" ]]; then
  if grep -q '^kivy/core/audio_output/' <<< "$changed"; then
    echo "::notice title=Audio timing checks::This change touches an audio" \
      "provider. CI doesn't check how fast a provider is: run" \
      "kivy/tests/test_audio_behavior.py with KIVY_TEST_AUDIO_TIMING=1 on a" \
      "machine with an audio device, and say in the pull request which" \
      "platforms you ran it on (CONTRIBUTING.md, Audio tests)."
  fi
  all_formats "audio files changed:
$changed"
fi
echo "No audio files changed: each audio provider plays one format."
