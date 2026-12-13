#!/usr/bin/env bash
# Validate the numeric release version accepted by the Windows release workflow.
# Usage: tools/validate-release-version.sh <major.minor[.patch]>
set -euo pipefail

version=${1:-}
pattern='^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))?$'

if [[ ! "$version" =~ $pattern ]]; then
  printf 'رقم الإصدار غير صالح: يجب أن يكون major.minor أو major.minor.patch دون أصفار بادئة.\n' >&2
  exit 1
fi

printf '%s\n' "$version"
