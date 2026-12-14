#!/usr/bin/env bash
# Build the Android DWS JSON-lines bridge from a DWS checkout.
#
# Usage:
#   DWS_REPO=/path/to/dingtalk-workspace-cli ./tools/build_dws_bridge.sh
#
# DWS_REPO must be a dedicated local fork/worktree of the upstream project.
# This script applies tools/dws_android.patch to that checkout and copies the
# bridge source into it; it never pushes or modifies the upstream remote.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DWS_REPO="${DWS_REPO:?set DWS_REPO to a DWS checkout}"
EXPECTED_COMMIT="${DWS_EXPECTED_COMMIT:-6d7c05c95429d3cbdfd95fa8afaeea5c975f6032}"
OUT="${OUT:-$ROOT/android/app/src/main/jniLibs/arm64-v8a/libdwsbridge.so}"

if [ ! -f "$DWS_REPO/go.mod" ]; then
  echo "DWS_REPO does not look like a DWS checkout: $DWS_REPO" >&2
  exit 1
fi

actual_commit="$(git -C "$DWS_REPO" rev-parse HEAD 2>/dev/null || true)"
if [ -n "$actual_commit" ] && [ "$actual_commit" != "$EXPECTED_COMMIT" ]; then
  echo "Warning: DWS checkout is $actual_commit, expected $EXPECTED_COMMIT" >&2
  if [ "${DWS_ALLOW_OTHER_COMMIT:-0}" != "1" ]; then
    echo "Set DWS_ALLOW_OTHER_COMMIT=1 to build against another commit." >&2
    exit 1
  fi
fi

apply_android_build_tags() {
  local runtimecontext="$DWS_REPO/internal/runtimecontext"
  sed -i '1s#^//go:build.*#//go:build (darwin || (linux \&\& !openharmony)) \&\& !android#' \
    "$runtimecontext/native_unix.go"
  sed -i '1s#^//go:build.*#//go:build (darwin || windows || (linux \&\& !openharmony)) \&\& !android#' \
    "$runtimecontext/agent_native.go"
  sed -i '1s#^//go:build.*#//go:build !(darwin || windows || (linux \&\& !openharmony \&\& !android))#' \
    "$runtimecontext/native_unsupported.go"
}

if grep -q '&& !android' "$DWS_REPO/internal/runtimecontext/native_unix.go"; then
  echo "Android build tags already applied."
else
  apply_android_build_tags
  echo "Applied Android build tags (see tools/dws_android.patch)."
fi

mkdir -p "$DWS_REPO/spike/dwsbridge" "$(dirname "$OUT")"
cp "$ROOT/tools/dws_bridge/main.go" "$DWS_REPO/spike/dwsbridge/main.go"

cd "$DWS_REPO"
GOOS=android GOARCH=arm64 CGO_ENABLED=0 GOTOOLCHAIN=local \
  go build -buildvcs=false -trimpath -ldflags="-s -w" \
  -o "$OUT" ./spike/dwsbridge

echo "Built: $OUT"
file "$OUT" 2>/dev/null || true
