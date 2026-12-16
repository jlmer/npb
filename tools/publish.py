"""Stage versioned files, publish them to Pixeldrain, and maintain Pages metadata."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

ORIGIN = "https://pixeldrain.com"
FILES = (
    ("windows", "Windows x64 (PGO)", "NxEmu-windows-x64.zip", "windows-x64.zip"),
    ("android", "Android ARM64", "*.apk", "android-arm64.apk"),
    ("linux", "Linux x64", "NxEmu-linux-x64.tar.gz", "linux-x64.tar.gz"),
    ("macos", "macOS Apple Silicon", "NxEmu-macos-arm64.dmg", "macos-arm64.dmg"),
    ("source", "Corresponding source", "source.tar.zst", "source.tar.zst"),
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def api(method, endpoint, data=None, *, content_type=None, length=None):
    if not endpoint.startswith("/"):
        raise ValueError("Invalid API path")
    headers = {"Accept": "application/json"}
    if method != "GET":
        headers["Authorization"] = "Bearer " + os.environ["PIXELDRAIN"]
    if content_type:
        headers["Content-Type"] = content_type
    if length is not None:
        headers["Content-Length"] = str(length)
    req = Request(ORIGIN + "/api" + endpoint, data=data, headers=headers, method=method)
    try:
        with build_opener(NoRedirect()).open(req, timeout=300) as response:
            payload = json.load(response)
    except HTTPError as error:
        if error.code == 404 and method in ("GET", "DELETE"):
            return None
        raise RuntimeError(f"Pixeldrain {method} {endpoint} returned HTTP {error.code}") from None
    except (URLError, OSError, ValueError):
        raise RuntimeError(f"Pixeldrain {method} {endpoint} could not be completed") from None
    if not payload.get("success", True):
        raise RuntimeError(f"Pixeldrain rejected {method} {endpoint}")
    return payload


def obj_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", value):
        raise ValueError("Unexpected Pixeldrain ID")
    return value


def file_ids(release):
    return {obj_id(file["id"]) for file in release["files"]}


def utc_now():
    return datetime.now(timezone.utc)


def json_write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def matches_plan(release, upstream, patches):
    if release.get("upstream_commit") != upstream or release.get("patches_sha256") != patches:
        return False
    if not release.get("version") or not release.get("files"):
        return False
    return all(api("GET", f"/file/{asset_id}/info") is not None for asset_id in file_ids(release))


def stage(directory, output, version):
    output.mkdir()
    manifest = []
    for key, label, pattern, suffix in FILES:
        files = list((directory / key).glob(pattern)) if (directory / key).is_dir() else []
        if not files and key == "macos":
            continue
        if len(files) != 1 or not files[0].is_file() or files[0].stat().st_size == 0:
            raise RuntimeError(f"Expected one non-empty {key} artifact ({pattern})")
        path = output / f"NXemuPlus-{version}-{suffix}"
        shutil.copyfile(files[0], path)
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        manifest.append({"platform": key, "label": label, "name": path.name, "sha256": digest.hexdigest()})
    checksums = output / "SHA256SUMS.txt"
    checksums.write_text(
        "".join(f'{item["sha256"]}  {item["name"]}\n' for item in manifest),
        encoding="ascii",
    )
    manifest.append({"platform": "checksums", "label": "SHA-256 checksums", "name": checksums.name})
    return manifest


def upload(directory, files, version):
    uploaded = []
    try:
        for item in files:
            path = directory / item["name"]
            size = path.stat().st_size
            with path.open("rb") as stream:
                info = api("PUT", "/file/" + quote(path.name), stream,
                           content_type="application/octet-stream", length=size)
            asset_id = obj_id(info["id"])
            uploaded.append(asset_id)
            server_info = api("GET", f"/file/{asset_id}/info")
            if server_info is None or server_info.get("name") != path.name or server_info.get("size") != size:
                raise RuntimeError(f"Upload verification failed for {path.name}")
            if item.get("sha256") and server_info.get("hash_sha256") != item["sha256"]:
                raise RuntimeError(f"SHA-256 did not match for {path.name}")
            item.update(id=asset_id, url=f"{ORIGIN}/u/{asset_id}", size=size)
        payload = {"title": f"NXEmu+ {version}", "files": [{"id": item} for item in uploaded]}
        result = api("POST", "/list", json.dumps(payload).encode(), content_type="application/json")
        list_id = obj_id(result["id"])
        listing = api("GET", f"/list/{list_id}")
        if listing is None or [item["id"] for item in listing["files"]] != uploaded:
            raise RuntimeError("Published list does not match the release")
        return f"{ORIGIN}/l/{list_id}"
    except Exception:
        for asset_id in uploaded:
            try:
                api("DELETE", f"/file/{asset_id}")
            except RuntimeError as error:
                print(f"Cleanup pending for {asset_id}: {error}")
        raise


def git_pages(site, *args):
    subprocess.run(["git", "-C", str(site), *args], check=True)


def publish(args):
    with (args.site / "latest.json").open() as stream:
        old_latest = json.load(stream)
    with (args.site / "history.json").open() as stream:
        history = json.load(stream)
    releases = history["releases"]
    retired = set(history.get("retired_ids", []))
    if args.upstream:
        version = f"{args.upstream[:12]}-{args.patches[:8]}-{args.run}"
        manifest = stage(args.artifacts, args.staging, version)
        list_url = upload(args.staging, manifest, version)
        latest = {
            "schema": 1,
            "version": version,
            "built_at": utc_now().strftime("%Y-%m-%d %H:%M"),
            "upstream_commit": args.upstream,
            "patches_sha256": args.patches,
            "list_url": list_url,
            "files": manifest,
        }
        releases = [latest, *[release for release in releases if release["version"] != version]]
    else:
        latest = old_latest
    cutoff = utc_now() - timedelta(days=30)
    keep = []
    for release in releases:
        built_at = datetime.fromisoformat(release["built_at"]).replace(tzinfo=timezone.utc)
        if release["version"] == latest["version"] or built_at >= cutoff:
            keep.append(release)
        else:
            retired.update(file_ids(release))
    retained = set().union(*(file_ids(release) for release in keep))
    retired.difference_update(retained)
    json_write(args.site / "latest.json", latest)
    json_write(args.site / "history.json", {"schema": 1, "releases": keep, "retired_ids": sorted(retired)})
    push_site(args.site, "Update release downloads")
    # Only delete files after the revision that removed their links has deployed.
    if retired and args.pages_url and pages_current(args.pages_url, latest, keep):
        for asset_id in tuple(retired):
            try:
                api("DELETE", f"/file/{obj_id(asset_id)}")
                retired.remove(asset_id)
            except RuntimeError as error:
                print(error)
        json_write(args.site / "history.json", {"schema": 1, "releases": keep, "retired_ids": sorted(retired)})
        push_site(args.site, "Record expired download cleanup")


def push_site(site, message):
    git_pages(site, "add", "--", "latest.json", "history.json")
    changed = subprocess.run(["git", "-C", str(site), "diff", "--cached", "--quiet"], check=False)
    if changed.returncode == 1:
        git_pages(site, "commit", "-m", message)
        git_pages(site, "push", "origin", "HEAD:main")
    else:
        changed.check_returncode()


def pages_current(url, latest, keep):
    try:
        req = Request(url.rstrip("/") + "/history.json", headers={"Cache-Control": "no-cache"})
        with build_opener(NoRedirect()).open(req, timeout=15) as response:
            live = json.load(response)["releases"]
        return [item["version"] for item in live] == [item["version"] for item in keep] and (
            not live or live[0]["version"] == latest["version"]
        )
    except (OSError, KeyError, ValueError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest="command", required=True)
    plan = command.add_parser("plan")
    plan.add_argument("site", type=Path)
    plan.add_argument("upstream")
    plan.add_argument("patches")
    plan.add_argument("--force", action="store_true")
    release = command.add_parser("publish")
    release.add_argument("site", type=Path)
    release.add_argument("--upstream")
    release.add_argument("--patches")
    release.add_argument("--run")
    release.add_argument("--artifacts", type=Path)
    release.add_argument("--staging", type=Path)
    release.add_argument("--pages-url")
    args = parser.parse_args()
    if args.command == "plan":
        current = json.loads((args.site / "latest.json").read_text(encoding="utf-8"))
        print("true" if args.force or not matches_plan(current, args.upstream, args.patches) else "false")
    else:
        if args.upstream and not all((args.patches, args.run, args.artifacts, args.staging)):
            parser.error("Publishing a release requires patches, run, artifacts, and staging")
        publish(args)


if __name__ == "__main__":
    main()
