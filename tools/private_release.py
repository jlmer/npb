"""Publish verified release assets to the private build repository."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from tools.app_version import VERSION, marker, release_version
from tools.publish import FILES, json_write, stage, utc_now


TAG_PREFIX = "nxemup-"
METADATA = "latest.json"


def gh(*args, capture=False):
    return subprocess.run(
        ["gh", *args], check=True, text=True, capture_output=capture,
    ).stdout


def api(endpoint, *args):
    output = subprocess.check_output(["gh", "api", endpoint, *args], text=True)
    return json.loads(output)


def asset_names(version):
    return {
        *(f"NXemuPlus-{version}-{suffix}" for _, _, _, suffix in FILES),
        "SHA256SUMS.txt",
        METADATA,
    }


def signature(upstream, patches):
    return f"<!-- nxemup-input: {upstream} {patches} -->"


def matches(release, upstream, patches):
    version = release_version(release)
    assets = release["assets"]
    return (
        signature(upstream, patches) in (release["body"] or "")
        and {asset["name"] for asset in assets} in (asset_names(version), {n for n in asset_names(version) if "-macos-" not in n})
        and all(asset["state"] == "uploaded" and asset["size"] > 0 for asset in assets)
    )


def plan(repo, upstream, patches, force):
    if force:
        return True
    pages = api(f"repos/{repo}/releases?per_page=100", "--paginate", "--slurp")
    releases = (
        release for page in pages for release in page
        if release["tag_name"].startswith(TAG_PREFIX)
        and not release["draft"] and not release["prerelease"] and release["published_at"]
    )
    latest = max(releases, key=lambda release: release["published_at"], default=None)
    return latest is None or not matches(latest, upstream, patches)


def verify_assets(assets, expected):
    actual = {
        asset["name"]: (asset["size"], asset["digest"])
        for asset in assets
        if asset["state"] == "uploaded"
    }
    if len(assets) != len(expected) or actual != expected:
        raise RuntimeError("GitHub release asset names, sizes or SHA-256 digests differ from local files.")


def publish(repo, upstream, patches, run, artifacts, output, app_version):
    if not VERSION.fullmatch(app_version):
        raise ValueError("Expected the NXemuPlus version (MAJOR.MINOR.PATCH).")
    tag = f"{TAG_PREFIX}{upstream[:12]}-{patches[:8]}-{run}"
    version = app_version
    base = f"https://github.com/{repo}/releases"
    files = stage(artifacts, output, version)
    for item in files:
        item["url"] = f"{base}/download/{tag}/{item['name']}"
    json_write(output / METADATA, {
        "version": tag.removeprefix(TAG_PREFIX),
        "app_version": app_version,
        "upstream_commit": upstream,
        "patches_sha256": patches,
        "build_date": utc_now().isoformat(),
        "release_url": f"{base}/tag/{tag}",
        "files": files,
    })
    digests = {item["name"]: item["sha256"] for item in files if "sha256" in item}
    expected = {}
    for path in output.iterdir():
        size = path.stat().st_size
        if size >= 2 * 1024**3:
            raise RuntimeError(f"{path.name} exceeds the GitHub Releases per-file limit.")
        digest = digests.get(path.name) or hashlib.sha256(path.read_bytes()).hexdigest()
        expected[path.name] = (size, f"sha256:{digest}")
    links = "\n".join(f"- [{item['label']}]({item['url']})" for item in files)
    notes = (
        f"{signature(upstream, patches)}\n{marker(app_version)}\n\n"
        f"Upstream commit `{upstream}`.\n\n{links}\n\n"
        f"- [Release metadata]({base}/download/{tag}/{METADATA})"
    )
    gh("release", "create", tag, "-R", repo, "--draft", "--target", os.environ["GITHUB_SHA"],
       "--title", f"NXemuPlus {app_version}", "--notes", notes)
    gh("release", "upload", tag, "-R", repo, *(str(output / name) for name in sorted(expected)))
    release_id = gh("release", "view", tag, "-R", repo, "--json", "databaseId", "--jq", ".databaseId", capture=True).strip()
    if not release_id.isdecimal():
        raise RuntimeError("GitHub did not return a valid release ID.")
    release = api(f"repos/{repo}/releases/{release_id}")
    if not release["draft"] or release["tag_name"] != tag:
        raise RuntimeError("Expected the draft release created for this run.")
    verify_assets(release["assets"], expected)
    gh("release", "edit", tag, "-R", repo, "--draft=false", "--latest")
    print(f"{base}/tag/{tag}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream")
    parser.add_argument("patches")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan").add_argument("--force", action="store_true")
    upload = commands.add_parser("publish")
    upload.add_argument("run")
    upload.add_argument("artifacts", type=Path)
    upload.add_argument("output", type=Path)
    upload.add_argument("--app-version", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.upstream) or not re.fullmatch(r"[a-f0-9]{64}", args.patches):
        parser.error("Expected a complete upstream commit and patch digest.")
    repo = os.environ["GITHUB_REPOSITORY"]
    if api(f"repos/{repo}")["visibility"] != "private":
        raise RuntimeError("NXEmu+ releases require a private repository.")
    if args.command == "plan":
        print(str(plan(repo, args.upstream, args.patches, args.force)).lower())
    else:
        if not re.fullmatch(r"[0-9]+\.[0-9]+", args.run):
            parser.error("Expected the GitHub run number and attempt.")
        publish(repo, args.upstream, args.patches, args.run, args.artifacts, args.output, args.app_version)


if __name__ == "__main__":
    main()
