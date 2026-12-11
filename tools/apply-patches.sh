#!/usr/bin/env bash
set -euo pipefail

for patch in "$@"; do
    name="$(basename "$patch")"
    echo "Applying $name"
    if git apply --index --check --whitespace=error-all "$patch"; then
        git apply --index --whitespace=error-all "$patch"
    else
        echo "$name: trying a three-way merge using the original Git blobs"
        if ! git apply --3way --index --whitespace=error-all "$patch"; then
            echo "$name needs review before building this upstream commit." >&2
            git diff --name-only --diff-filter=U >&2
            exit 1
        fi
    fi
done
git diff --cached --check
