#!/usr/bin/env bash
set -euo pipefail

output="${1:?missing verified release directory}"
: "${SOURCEFORGE_SSH_KEY:?Configure the SourceForge SSH key}"
: "${RELEASE_TAG:?Select an approved private release}"
[[ "$RELEASE_TAG" =~ ^nxemup-[a-f0-9]{12}-[a-f0-9]{8}-[0-9]+\.[0-9]+$ ]]
host=jlmer@frs.sourceforge.net
target=/home/frs/project/nxemuplus
known_hosts="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/sourceforge-known-hosts"
key="$(mktemp)"
trap 'rm -f -- "$key"' EXIT
printf '%s\n' "$SOURCEFORGE_SSH_KEY" > "$key"
unset SOURCEFORGE_SSH_KEY
ssh_opts=(-i "$key" -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes
          -o "UserKnownHostsFile=$known_hosts" -o ConnectTimeout=15)
printf 'ls -la %s\n' "$target" | sftp -b - "${ssh_opts[@]}" "$host"

if [[ "${PUBLISH:-false}" == true ]]; then
    # Delayed updates keep incomplete uploads out of the final filenames.
    export RSYNC_RSH="ssh -i '$key' -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile='$known_hosts' -o ConnectTimeout=15"
    rsync -rt --delay-updates --chmod=D755,F644 "$output/" "$host:$target/$RELEASE_TAG/"
    summary="https://sourceforge.net/projects/nxemuplus/files/$RELEASE_TAG/"
    printf 'Release files and torrents: %s\n' "$summary" >> "$GITHUB_STEP_SUMMARY"
else
    printf 'Verified SSH access and prepared the release without uploading.\n' >> "$GITHUB_STEP_SUMMARY"
fi
