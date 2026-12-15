"""NXemuPlus version numbers: the same as NXEmu's, shown by the app and the site.

A build of an upstream release tag (``0.7.0-589-d64b219``) is ``0.7.0``.  A build
of ``master`` is ``<version of the source>-dev-<commit>`` (``0.9.0-dev-881959d``),
which is what the app itself reports (``Dev-0.9.0.<n>-<commit>``).  Rebuilding the
same upstream commit with new patches adds ``-r2``, ``-r3``, ….
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from urllib.request import urlopen

UPSTREAM = "https://github.com/N3xoX1/nxemu.git"
HEADER_URL = "https://raw.githubusercontent.com/N3xoX1/nxemu/{commit}/src/nxemu-core/version.h.in"
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:-dev-[0-9a-f]{7})?(?:-r[0-9]+)?")
MARKER = re.compile(r"<!-- nxemup-version: ([0-9][0-9A-Za-z.-]*) -->")
TAG_PREFIX = "nxemup-"


def marker(version):
    if not VERSION.fullmatch(version):
        raise ValueError("Expected an NXEmu style version.")
    return f"<!-- nxemup-version: {version} -->"


def release_version(release):
    """Version of a private release: its marker, or the build id for older ones."""
    found = MARKER.search(release.get("body") or "")
    return found.group(1) if found else release["tag_name"].removeprefix(TAG_PREFIX)


def parse_header(text):
    numbers = [re.search(rf"#define VERSION_{name}\s+(\d+)", text) for name in ("MAJOR", "MINOR", "REVISION")]
    if not all(numbers):
        raise ValueError("The upstream version header has an unexpected format.")
    return ".".join(match.group(1) for match in numbers)


def tagged_version(commit, ls_remote):
    """Version of the upstream release tag pointing at ``commit``, if any."""
    for line in ls_remote.splitlines():
        sha, _, ref = line.partition("\t")
        name = ref.removeprefix("refs/tags/").removesuffix("^{}")
        found = re.match(r"([0-9]+\.[0-9]+\.[0-9]+)", name)
        if sha == commit and found:
            return found.group(1)
    return None


def is_dev_header(text):
    match = re.search(r'#define VERSION_PREFIX\s+"([^"]*)"', text)
    if not match:
        return True
    return "dev" in match.group(1).lower()


def upstream_version(commit, header, ls_remote):
    tagged = tagged_version(commit, ls_remote)
    if tagged:
        return tagged
    base = parse_header(header)
    return f"{base}-dev-{commit[:7]}" if is_dev_header(header) else base


def unique_version(version, bodies):
    """Add ``-rN`` when this exact version was already published."""
    taken = {match.group(1) for body in bodies for match in [MARKER.search(body or "")] if match}
    if version not in taken:
        return version
    revision = 2
    while f"{version}-r{revision}" in taken:
        revision += 1
    return f"{version}-r{revision}"


def main():
    from tools.private_release import TAG_PREFIX as PREFIX, api

    commit = sys.argv[1]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise SystemExit("Expected a complete upstream commit.")
    with urlopen(HEADER_URL.format(commit=commit), timeout=60) as response:
        header = response.read().decode("utf-8-sig")
    tags = subprocess.check_output(["git", "ls-remote", "--tags", UPSTREAM], text=True)
    version = upstream_version(commit, header, tags)
    pages = api(f"repos/{os.environ['GITHUB_REPOSITORY']}/releases?per_page=100", "--paginate", "--slurp")
    bodies = [release["body"] for page in pages for release in page
              if release["tag_name"].startswith(PREFIX) and not release["draft"]]
    print(unique_version(version, bodies))


if __name__ == "__main__":
    main()
