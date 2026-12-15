"""Prepare the public files for an approved private NXEmu+ release."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from tools.app_version import release_version
from tools.private_release import api, asset_names, gh


PROJECT = "nxemuplus"
RELEASE_PATTERN = re.compile(r"nxemup-[a-f0-9]{12}-[a-f0-9]{8}-[0-9]+\.[0-9]+")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download_verified(repo, tag, output):
    """Download a published private release and verify every file; return its metadata."""
    if not RELEASE_PATTERN.fullmatch(tag):
        raise ValueError("Expected an NXEmu+ distribution release tag.")
    if api(f"repos/{repo}")["visibility"] != "private":
        raise RuntimeError("The build repository must be private.")
    release = api(f"repos/{repo}/releases/tags/{tag}")
    if release["draft"] or release["prerelease"]:
        raise RuntimeError("Select a published release.")
    version = tag.removeprefix("nxemup-")
    assets = release["assets"]
    ver = release_version(release)
    names = asset_names(ver)
    legacy_names = {n.replace("-windows-x64.zip", "-windows-x64-pgo.zip") for n in names}
    actual = {asset["name"] for asset in assets}
    no_macos = {n for n in names if "-macos-" not in n}
    legacy_no_macos = {n for n in legacy_names if "-macos-" not in n}
    if actual not in (names, legacy_names, no_macos, legacy_no_macos):
        raise RuntimeError("Release asset list is incomplete or unexpected.")
    names = actual
    output.mkdir()
    gh("release", "download", tag, "-R", repo, "-D", str(output))
    for asset in assets:
        path = output / asset["name"]
        if path.stat().st_size != asset["size"] or f"sha256:{sha256(path)}" != asset["digest"]:
            raise RuntimeError(f"GitHub asset verification failed for {path.name}.")
    subprocess.run(["sha256sum", "--strict", "-c", "SHA256SUMS.txt"], cwd=output, check=True)

    metadata = json.loads((output / "latest.json").read_text())
    if metadata["version"] != version or {item["name"] for item in metadata["files"]} != names - {"latest.json"}:
        raise RuntimeError("Release metadata does not match the approved files.")
    return metadata


def prepare(repo, tag, output):
    metadata = download_verified(repo, tag, output)
    mirror = f"https://downloads.sourceforge.net/project/{PROJECT}/{tag}"
    release_url = f"https://sourceforge.net/projects/{PROJECT}/files/{tag}/"
    for item in metadata["files"]:
        name = item["name"]
        item["url"] = f"{mirror}/{name}"
        if item["platform"] == "checksums":
            continue
        torrent = f"{name}.torrent"
        subprocess.run(["mktorrent", "-w", item["url"], "-o", torrent, name], cwd=output, check=True)
        item["torrent_url"] = f"{mirror}/{torrent}"
    metadata["release_url"] = release_url
    (output / "latest.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("release")
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    prepare(os.environ["GITHUB_REPOSITORY"], args.release, args.output)
