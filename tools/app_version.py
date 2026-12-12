"""NXemuPlus version numbers: one number per build, shared by the app and the site.

``VERSION`` holds ``MAJOR.MINOR``.  Every published private build gets the next
patch number (``1.0.0``, ``1.0.1`` …).  The number is built into the app, used
in the file names and shown on the site, whether the build ends up as the
release or as the dev build.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = re.compile(r"[0-9]+\.[0-9]+")
VERSION = re.compile(r"([0-9]+)\.([0-9]+)\.([0-9]+)")
MARKER = re.compile(r"<!-- nxemup-version: ([0-9]+\.[0-9]+\.[0-9]+) -->")
TAG_PREFIX = "nxemup-"


def marker(version):
    if not VERSION.fullmatch(version):
        raise ValueError("Expected a MAJOR.MINOR.PATCH version.")
    return f"<!-- nxemup-version: {version} -->"


def release_version(release):
    """Version of a private release: its marker, or the build id for older ones."""
    found = MARKER.search(release.get("body") or "")
    return found.group(1) if found else release["tag_name"].removeprefix(TAG_PREFIX)


def next_version(base, bodies):
    if not BASE.fullmatch(base):
        raise ValueError("VERSION must contain MAJOR.MINOR.")
    used = [int(match.group(1)[len(base) + 1:]) for body in bodies
            for match in [MARKER.search(body or "")] if match and match.group(1).startswith(base + ".")]
    return f"{base}.{max(used) + 1 if used else 0}"


def main():
    from tools.private_release import TAG_PREFIX as PREFIX, api

    base = (ROOT / "VERSION").read_text().strip()
    pages = api(f"repos/{os.environ['GITHUB_REPOSITORY']}/releases?per_page=100", "--paginate", "--slurp")
    bodies = [release["body"] for page in pages for release in page
              if release["tag_name"].startswith(PREFIX) and not release["draft"]]
    print(next_version(base, bodies))


if __name__ == "__main__":
    sys.exit(main())
