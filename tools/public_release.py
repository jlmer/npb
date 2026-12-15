"""Publish NXemuPlus builds to 4Files, SourceForge links and the public Tuqo site.

The private build repository stays the source of truth.  This module only
copies verified release files to the public hosts and keeps ``site/data.json``
(the state rendered by the site) up to date.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from tools.app_version import MARKER
from tools.private_release import TAG_PREFIX, api as github_api
from tools.sourceforge_release import RELEASE_PATTERN, download_verified


ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
STATE = SITE / "data.json"
FOURFILES = "https://4-files.ru"
GOFILE = "https://upload.gofile.io/uploadfile"
TUQO = "https://api.tuqo.ru/api/v1"
USER_AGENT = "nxemup-pipeline"
# 4Files only accepts a fixed list of extensions; everything else is zipped.
DIRECT_EXTENSIONS = (".zip", ".apk")
WRAPPED_EXTENSIONS = (".tar.gz", ".dmg")
# 4Files keeps files at most 180 days; renew well before that.
FALLBACK_LIFETIME = timedelta(days=150)
RENEW_BEFORE = timedelta(hours=24)
HISTORY_LIMIT = 10
DIGEST_FILE = "site.sha256"
SCHEMA = 2


def utc_now():
    return datetime.now(timezone.utc)


def iso(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


# ---------------------------------------------------------------- 4Files

def upload_name(name):
    """Name under which a release file is stored on 4Files."""
    if name.endswith(DIRECT_EXTENSIONS):
        return name
    for extension in WRAPPED_EXTENSIONS:
        if name.endswith(extension):
            return name[: -len(extension)] + ".zip"
    return name + ".zip"


def wrap(path, directory):
    """Return a file 4Files accepts, zipping (without recompression) when needed."""
    name = upload_name(path.name)
    if name == path.name:
        return path
    target = Path(directory) / name
    with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as archive:
        archive.write(path, path.name)
    return target


def parse_upload_response(text):
    if "Fatal error" in text or "Uncaught" in text:
        raise RuntimeError("4Files reported a server error while storing the file.")
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise RuntimeError("4Files returned an unexpected response.")
    try:
        payload = json.loads(match.group(0))
    except ValueError:
        raise RuntimeError("4Files returned an unreadable response.") from None
    return payload


def unwrap(payload):
    data = payload.get("data", payload) if isinstance(payload, dict) else payload
    if isinstance(data, list):
        data = data[0] if data else {}
    return data if isinstance(data, dict) else {}


def file_id(info):
    value = info.get("id")
    if value is None:
        for key in ("url", "file", "link"):
            match = re.search(r"/file(\d+)", str(info.get(key, "")))
            if match:
                value = match.group(1)
                break
    if value is None or not re.fullmatch(r"[0-9]{1,12}", str(value)):
        raise RuntimeError("4Files did not return a file identifier.")
    return str(value)


def curl(*arguments):
    result = subprocess.run(
        ["curl", "-sS", "--max-time", "1800", "-A", USER_AGENT, *arguments],
        check=True, text=True, capture_output=True,
    )
    return result.stdout


def lookup_4files(identifier):
    text = curl(f"{FOURFILES}/api/file.php?id={identifier}")
    return unwrap(parse_upload_response(text))


def parse_redirect_id(headers):
    match = re.search(r"(?im)^location:\s*(?:https?://[^/]+)?/file(\d+)\b", headers)
    if not match:
        raise RuntimeError("4Files did not return a file location.")
    return match.group(1)


def upload_4files(path, now=None, attempts=3):
    """Upload one file via the 4Files web endpoint (180-day retention) and verify it."""
    last = None
    for attempt in range(1, attempts + 1):
        try:
            headers = curl("-D", "-", "-o", os.devnull,
                           "-F", f"filename=@{path}",
                           "-F", "avtor=NXemuPlus",
                           "-F", "del=",
                           "-F", "submit=Загрузить",
                           f"{FOURFILES}/add_file")
            identifier = parse_redirect_id(headers)
            info = lookup_4files(identifier)
            if str(info.get("id")) != identifier:
                raise RuntimeError("4Files did not confirm the uploaded file.")
            break
        except (RuntimeError, subprocess.CalledProcessError) as error:
            last = error if isinstance(error, RuntimeError) else RuntimeError("4Files upload request failed.")
            if attempt == attempts:
                raise last from None
            time.sleep(15 * attempt)
    now = now or utc_now()
    expires = datetime.fromtimestamp(info["time_del"], timezone.utc) if isinstance(info.get("time_del"), int) \
        else now + FALLBACK_LIFETIME
    return {"host": "4files", "label": "4Files", "url": f"{FOURFILES}/file{identifier}", "expires": iso(expires)}


# ---------------------------------------------------------------- state

def empty_state():
    return {"schema": SCHEMA, "release": None, "daily": None, "history": [], "updated": None}


def load_state(path=STATE):
    state = json.loads(Path(path).read_text(encoding="utf-8"))
    if state.get("schema") != SCHEMA:
        return empty_state()
    return state


def save_state(state, path=STATE):
    Path(path).write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def latest_private_tag(repo):
    pages = github_api(f"repos/{repo}/releases?per_page=100", "--paginate", "--slurp")
    releases = [
        release for page in pages for release in page
        if release["tag_name"].startswith(TAG_PREFIX) and RELEASE_PATTERN.fullmatch(release["tag_name"])
        and not release["draft"] and not release["prerelease"] and release["published_at"]
        and MARKER.search(release["body"] or "")
        and any(a["name"].endswith("-source.tar.zst") for a in release.get("assets", []))
    ]
    latest = max(releases, key=lambda release: release["published_at"], default=None)
    return latest["tag_name"] if latest else None


def needs_daily(state, tag):
    known = {(state.get(slot) or {}).get("tag") for slot in ("daily", "release")}
    return tag is not None and tag not in known


def expiring(entry, now, margin=RENEW_BEFORE):
    """True when a Gofile link is missing or within 24h of refresh."""
    if not entry:
        return False
    for item in entry["files"]:
        links = [link for link in item["links"] if link["host"] == "gofile"]
        if not links or any(parse_time(link["expires"]) - now < margin for link in links):
            return True
    return False


def promote(state, entry):
    """Make ``entry`` the highlighted release and archive the previous one."""
    previous = state.get("release")
    if previous and previous["tag"] != entry["tag"]:
        state["history"] = [previous, *[item for item in state["history"] if item["tag"] != entry["tag"]]]
    state["release"] = entry
    state["history"] = state["history"][:HISTORY_LIMIT]


def prune(state, now):
    """Drop links that no longer exist from archived releases."""
    kept = []
    for entry in state["history"]:
        for item in entry["files"]:
            item["links"] = [
                link for link in item["links"]
                if link["host"] not in ("4files", "easysend") or parse_time(link["expires"]) > now
            ]
        if any(item["links"] for item in entry["files"]):
            kept.append(entry)
    state["history"] = kept


# ---------------------------------------------------------------- entries

SOURCEFORGE_MIRROR = "https://downloads.sourceforge.net/project/nxemuplus"


def upload_sourceforge(directory, tag):
    """Mirror a verified build on SourceForge; False when no key is configured."""
    if not os.environ.get("SOURCEFORGE_SSH_KEY"):
        print("::warning::SOURCEFORGE_SSH_KEY is not set; skipping the SourceForge mirror.")
        return False
    subprocess.run(["bash", str(ROOT / "tools/upload-sourceforge.sh"), str(directory)], check=True,
                   env={**os.environ, "RELEASE_TAG": tag, "PUBLISH": "true"})
    return True


def sourceforge_urls(metadata, tag):
    """Point every file at its SourceForge mirror URL (nightly builds have no torrents)."""
    for item in metadata["files"]:
        item["url"] = f"{SOURCEFORGE_MIRROR}/{tag}/{item['name']}"
        item.pop("torrent_url", None)


def host_files(metadata, directory, with_sourceforge):
    files = []
    for item in metadata["files"]:
        if item["platform"] == "checksums":
            continue
        record = {
            "platform": item["platform"],
            "label": item["label"],
            "name": item["name"],
            "size": (directory / item["name"]).stat().st_size,
            "sha256": item["sha256"],
            "links": [],
            "torrent": None,
        }
        if with_sourceforge:
            record["links"].append({"host": "sourceforge", "label": "SourceForge", "url": item["url"]})
            record["torrent"] = item.get("torrent_url")
        files.append(record)
    return files


def upload_gofile(path, now=None, attempts=3):
    """Upload one file to Gofile.io (no size limit, any extension, no auth)."""
    last = None
    for attempt in range(1, attempts + 1):
        try:
            text = curl("-F", f"file=@{path}", GOFILE)
            payload = json.loads(text)
            url = (payload.get("data") or {}).get("downloadPage", "")
            if payload.get("status") != "ok" or not re.fullmatch(r"https://gofile\.io/d/[A-Za-z0-9]+", url):
                raise RuntimeError(f"Gofile returned an unexpected response: {text[:120]}")
            break
        except (RuntimeError, ValueError, subprocess.CalledProcessError) as error:
            last = error if isinstance(error, RuntimeError) else RuntimeError("Gofile upload request failed.")
            if attempt == attempts:
                raise last from None
            time.sleep(10 * attempt)
    now = now or utc_now()
    # Gofile keeps inactive anonymous uploads ~10 days; refresh every 7 days.
    return {"host": "gofile", "label": "Gofile", "url": url, "expires": iso(now + timedelta(days=8))}

_fourfiles_ok = None


def fourfiles_available():
    """Upload a tiny probe once per run, so an outage does not cost full uploads of every build file."""
    global _fourfiles_ok
    if _fourfiles_ok is None:
        with tempfile.TemporaryDirectory() as scratch:
            probe = Path(scratch) / "nxemuplus-probe.txt"
            probe.write_text("NXemuPlus upload check\n")
            try:
                upload_4files(probe, attempts=1)
                _fourfiles_ok = True
            except RuntimeError as error:
                print(f"::warning::4Files is unavailable ({error}); keeping the mirror links for now.")
                _fourfiles_ok = False
    return _fourfiles_ok


def upload_files(files, directory, now=None):
    """Upload every file to Gofile.io directly (no size limit, no zip wrapping)."""
    for item in files:
        original = directory / item["name"]
        link = upload_gofile(original, now)
        item["download_name"] = original.name
        item["links"] = [link]
        item["torrent"] = None
    return 0

def build_entry(kind, tag, directory, metadata, title, with_sourceforge=False, now=None):
    now = now or utc_now()
    files = host_files(metadata, directory, with_sourceforge)
    upload_files(files, directory, now)
    return {
        "kind": kind,
        "tag": tag,
        "version": metadata["app_version"],
        "title": title,
        "built_at": metadata["build_date"],
        "published_at": iso(now),
        "upstream_commit": metadata["upstream_commit"],
        "files": files,
    }


def read_metadata(directory):
    return json.loads((directory / "latest.json").read_text(encoding="utf-8"))


def command_daily(args):
    state = load_state()
    tag = latest_private_tag(args.repo)
    if not needs_daily(state, tag):
        print(f"No new build to publish (latest private build: {tag}).")
        return
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work) / "files"
        metadata = download_verified(args.repo, tag, directory)
        (directory / "latest.json").unlink()
        state["daily"] = build_entry("daily", tag, directory, metadata,
                                     f"NXemuPlus {metadata['app_version']}", with_sourceforge=False)
    state["updated"] = iso(utc_now())
    save_state(state)
    print(f"Published nightly build {tag}.")


def command_release(args):
    tag = args.tag
    state = load_state()
    current = state.get("release")
    if current and current.get("tag") == tag and (not args.version or current.get("version") == args.version) and not expiring(current, utc_now()):
        print(f"Release {tag} ({current['version']}) is already published and up to date.")
        return
    with tempfile.TemporaryDirectory() as work:
        if args.files:
            directory = Path(args.files)
            metadata = read_metadata(directory)
        else:
            directory = Path(work) / "files"
            metadata = download_verified(args.repo, tag, directory)
        if metadata["version"] != tag.removeprefix(TAG_PREFIX):
            raise RuntimeError("The prepared files do not belong to the selected release.")
        if args.version:
            metadata["app_version"] = args.version
        state = load_state()
        entry = build_entry("release", tag, directory, metadata,
                            args.title or f"NXemuPlus {metadata['app_version']}",
                            with_sourceforge=False)
    promote(state, entry)
    state["updated"] = iso(utc_now())
    save_state(state)
    print(f"Published release {tag} ({entry['version']}).")


def command_refresh(args):
    state = load_state()
    now = utc_now()
    changed = False
    for slot in ("release", "daily"):
        entry = state.get(slot)
        if not expiring(entry, now):
            continue
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work) / "files"
            download_verified(args.repo, entry["tag"], directory)
            upload_files(entry["files"], directory, now)
        changed = True
        print(f"Renewed the 4Files links of {entry['tag']}.")
    before = json.dumps(state["history"])
    prune(state, now)
    if changed or before != json.dumps(state["history"]):
        state["updated"] = iso(now)
        save_state(state)


# ---------------------------------------------------------------- Tuqo

def tuqo(method, path, key, body=None, content_type="application/json"):
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": USER_AGENT}
    if body is not None:
        headers["Content-Type"] = content_type
    request = Request(TUQO + path, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=300) as response:
            return json.load(response)
    except HTTPError as error:
        raise RuntimeError(f"Tuqo {method} {path} returned HTTP {error.code}") from None
    except (URLError, OSError, ValueError):
        raise RuntimeError(f"Tuqo {method} {path} could not be completed") from None


def choose_site(sites, wanted=None):
    if wanted:
        for site in sites:
            if site["id"] == wanted:
                return site
        raise RuntimeError("The configured Tuqo site is not part of this project.")
    if len(sites) == 1:
        return sites[0]
    matching = [site for site in sites if "nxemu" in f"{site['name']} {site['subdomain']}".lower()]
    if len(matching) == 1:
        return matching[0]
    names = ", ".join(f"{site['name']} ({site['id']})" for site in sites) or "none"
    raise RuntimeError(f"Set the TUQO_SITE_ID variable to one of the project sites: {names}")


def archive_site(directory, digest=None):
    handle = tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False)
    handle.close()
    with tarfile.open(handle.name, "w:gz") as archive:
        for path in sorted(Path(directory).rglob("*")):
            if path.is_file() and path.name != DIGEST_FILE:
                name = path.relative_to(directory).as_posix()
                if digest and name == "index.html":
                    # Browsers keep CSS and JS for a while: version their URLs.
                    page = path.read_text(encoding="utf-8")
                    for asset in ("style.css", "downloads.js"):
                        page = page.replace(f'"{asset}"', f'"{asset}?v={digest[:12]}"')
                    data = page.encode("utf-8")
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    archive.addfile(info, io.BytesIO(data))
                else:
                    archive.add(path, name)
        if digest:
            info = tarfile.TarInfo(DIGEST_FILE)
            data = (digest + "\n").encode()
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return Path(handle.name)


def site_digest(directory):
    """Fingerprint of every site file, so page changes are deployed as well as data changes."""
    digest = hashlib.sha256()
    for path in sorted(Path(directory).rglob("*")):
        if path.is_file() and path.name != DIGEST_FILE:
            digest.update(path.relative_to(directory).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def live_matches(address, digest):
    """True when the published site already serves exactly these files."""
    try:
        request = Request(address.rstrip("/") + "/" + DIGEST_FILE,
                          headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"})
        with urlopen(request, timeout=30) as response:
            return response.read().decode().strip() == digest
    except (URLError, OSError, ValueError):
        return False


def command_deploy(args):
    key = os.environ["TUQO"]
    tuqo("GET", "/whoami", key)
    site = choose_site(tuqo("GET", "/sites", key), os.environ.get("TUQO_SITE_ID") or None)
    digest = site_digest(SITE)
    if not args.force and site.get("url") and live_matches(site["url"], digest):
        print("The published site is already up to date.")
        return
    archive = archive_site(SITE, digest)
    try:
        deploy = tuqo("POST", f"/sites/{site['id']}/deploys", key, archive.read_bytes(), "application/gzip")
    finally:
        archive.unlink()
    for _ in range(60):
        deploy = tuqo("GET", f"/deploys/{deploy['id']}", key)
        if deploy["status"] == "active":
            break
        if deploy["status"] in ("failed", "skipped"):
            raise RuntimeError(f"Tuqo deploy {deploy['status']}: {deploy.get('error') or 'no details'}")
        time.sleep(5)
    else:
        raise RuntimeError("Tuqo did not activate the deploy in time.")
    address = site.get("url") or ""
    print(f"Site deployed: {address}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as stream:
            stream.write(f"Public site deployed: {address}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    repo = os.environ.get("GITHUB_REPOSITORY")
    for name in ("daily", "refresh"):
        commands.add_parser(name).add_argument("--repo", default=repo)
    release = commands.add_parser("release")
    release.add_argument("tag")
    release.add_argument("files", nargs="?")
    release.add_argument("--repo", default=repo)
    release.add_argument("--version")
    release.add_argument("--title")
    commands.add_parser("deploy").add_argument("--force", action="store_true")
    args = parser.parse_args()
    {"daily": command_daily, "refresh": command_refresh,
     "release": command_release, "deploy": command_deploy}[args.command](args)


if __name__ == "__main__":
    main()
