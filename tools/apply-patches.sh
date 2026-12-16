#!/usr/bin/env bash
set -euo pipefail

for patch in "$@"; do
    name="$(basename "$patch")"
    echo "Applying $name"
    if git apply --index --check --whitespace=error-all "$patch" 2>/dev/null; then
        git apply --index --whitespace=error-all "$patch"
    elif git apply --3way --index --whitespace=error-all "$patch" 2>/dev/null; then
        echo "$name: applied via three-way merge"
    elif git apply --index -C1 --recount "$patch" 2>/dev/null; then
        echo "$name: applied with reduced context (-C1)"
    else
        echo "$name needs review before building this upstream commit." >&2
        git diff --name-only --diff-filter=U >&2 || true
        exit 1
    fi
done
git diff --cached --check
