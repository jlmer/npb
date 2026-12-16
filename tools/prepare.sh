#!/usr/bin/env bash
set -euo pipefail

pipeline="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
commit="${1:?missing upstream commit}"
patch_dir="${2:-patches}"
[[ "$commit" =~ ^[0-9a-f]{40}$ ]]
git init -q
git config core.autocrlf false
git remote add upstream https://github.com/N3xoX1/nxemu.git
git -c protocol.file.allow=never fetch --no-tags upstream "$commit"
git checkout --detach "$commit"
bash "$pipeline/tools/apply-patches.sh" "$pipeline/$patch_dir"/*.patch
bash "$pipeline/tools/brand.sh"
