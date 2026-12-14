"""Build a minimal, reproducible .tar.zst source archive with dependencies.lock.json."""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile

ARCHIVE_ROOT = "NXemuPlus"
FORBIDDEN_KEYS = {"prod.keys", "title.keys", "dev.keys", "keys.txt", "key_retail.bin"}
FORBIDDEN_MARKERS = (b"jlmer", b"jlmer/npb", b"io.github.jlmer")

EXTERNAL_SOURCES = {
    "FFmpeg": {"repo": "FFmpeg/FFmpeg", "commit": "eaddd1d7140bab19e5a4403d3c0f61fe5f59cb75"},
    "MoltenVK": {"repo": "KhronosGroup/MoltenVK", "commit": "fb1afa9b968226f694efa45625bb7ef90928f4df"},
    "cereal": {"repo": "USCiLab/cereal", "commit": "a56bad8bbb770ee266e930c95d37fff2a5be7fea"},
    "Vulkan-Headers": {"repo": "KhronosGroup/Vulkan-Headers", "commit": "e3b1eec08173d6b285cd3ac88c885a63b621504a"},
    "SPIRV-Cross": {"repo": "KhronosGroup/SPIRV-Cross", "commit": "aa217aeb6c9f0ace7a0ab233b28807edf45eb165"},
    "SPIRV-Tools": {"repo": "KhronosGroup/SPIRV-Tools", "commit": "0d6fd73ca73830ccab5fa1f00ed5ed40124e2c55"},
    "SPIRV-Headers": {"repo": "KhronosGroup/SPIRV-Headers", "commit": "29981f65241605e08b0ede4cfeb999fe3b723c6a"},
    "Vulkan-Tools": {"repo": "KhronosGroup/Vulkan-Tools", "commit": "8c66b352925cb771f793a4d3220b1321ae0febf1"},
    "Volk": {"repo": "zeux/Volk", "commit": "776893306c5d3b22b6185b5d4a258b81d94572bf"},
}

FETCH_SCRIPT = '''#!/usr/bin/env python3
"""Fetch all pinned submodules and external sources listed in dependencies.lock.json."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def fetch_submodule(entry: dict) -> None:
    target = ROOT / entry["path"]
    commit = entry["commit"]
    url = entry["url"]
    if (target / ".git").exists():
        head = subprocess.run(["git", "-C", str(target), "rev-parse", "HEAD"],
                              text=True, capture_output=True).stdout.strip()
        if head == commit:
            return
    target.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "-C", str(target), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(target), "fetch", "-q", "--depth", "1", url, commit], check=True)
    subprocess.run(["git", "-C", str(target), "checkout", "-q", "--detach", "FETCH_HEAD"], check=True)
    print(f"Prepared {entry['path']} @ {commit[:12]}")


def fetch_external(name: str, entry: dict, out_dir: Path) -> None:
    dest = out_dir / f"{name}-{entry['commit'][:12]}.tar.gz"
    if dest.exists():
        return
    with urlopen(entry["tarball_url"], timeout=120) as resp, dest.open("wb") as handle:
        shutil.copyfileobj(resp, handle)
    print(f"Downloaded {dest.name}")


def main() -> int:
    lock = json.loads((ROOT / "dependencies.lock.json").read_text(encoding="utf-8"))
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(fetch_submodule, lock["submodules"]))
    if "--with-external-sources" in sys.argv:
        out_dir = ROOT / "external-sources"
        out_dir.mkdir(exist_ok=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(fetch_external, name, info, out_dir)
                    for name, info in lock["external_sources"].items()]
            for fut in futs:
                fut.result()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(root), *args])


def parse_gitmodules(root: Path) -> dict[str, str]:
    gm = root / ".gitmodules"
    if not gm.is_file():
        return {}
    out = subprocess.check_output(
        ["git", "config", "--file", str(gm), "--get-regexp", r"^submodule\..*\.(path|url)$"],
        text=True,
    )
    by_name: dict[str, dict[str, str]] = {}
    for line in out.splitlines():
        key, _, value = line.partition(" ")
        parts = key.split(".")
        field = parts[-1]
        name = ".".join(parts[1:-1])
        by_name.setdefault(name, {})[field] = value.strip()
    return {v["path"]: v["url"] for v in by_name.values() if "path" in v and "url" in v}


def collect_entries(root: Path):
    urls = parse_gitmodules(root)
    files: list[Path] = []
    submodules: list[dict[str, str]] = []
    entries = git(root, "ls-files", "-z", "--stage").split(b"\0")
    for entry in filter(None, entries):
        metadata, raw_path = entry.split(b"\t", 1)
        mode, digest, stage = metadata.split()
        if stage != b"0":
            raise ValueError("The source index contains unresolved changes")
        rel = raw_path.decode()
        path = root / rel
        if mode == b"160000":
            submodules.append({
                "path": rel,
                "url": urls.get(rel, ""),
                "commit": digest.decode(),
            })
        else:
            if path.name.casefold() in FORBIDDEN_KEYS:
                raise ValueError(f"Unexpected key file: {rel}")
            files.append(path)
    return files, submodules


def build_lock(root: Path, submodules: list[dict[str, str]]) -> dict:
    commit = git(root, "rev-parse", "HEAD").decode().strip()
    ext = {}
    for name, info in EXTERNAL_SOURCES.items():
        repo = info["repo"]
        rev = info["commit"]
        ext[name] = {
            "repo": repo,
            "commit": rev,
            "url": f"https://github.com/{repo}/tree/{rev}",
            "tarball_url": f"https://codeload.github.com/{repo}/tar.gz/{rev}",
        }
    return {
        "schema": 1,
        "upstream_repo": "https://github.com/N3xoX1/nxemu",
        "upstream_commit": commit,
        "submodules": submodules,
        "external_sources": ext,
    }


def add_bytes(tar: tarfile.TarFile, arcname: str, data: bytes, mode: int = 0o644) -> None:
    info = tarfile.TarInfo(arcname)
    info.size = len(data)
    info.mode = mode
    tar.addfile(info, io.BytesIO(data))


def check_clean(rel: str, data: bytes) -> None:
    low = data.lower()
    for marker in FORBIDDEN_MARKERS:
        if marker in low:
            raise ValueError(f"Forbidden personal reference ({marker.decode()}) found in {rel}")


def archive(root: Path, pipeline: Path, output: Path) -> None:
    root = root.resolve()
    git(root, "diff", "--exit-code", "--ignore-submodules=all")
    files, submodules = collect_entries(root)
    lock = build_lock(root, submodules)
    lock_bytes = (json.dumps(lock, indent=2) + "\n").encode("utf-8")
    source_md = (pipeline / "SOURCE.md").read_bytes()
    check_clean("NXemuPlus-SOURCE.md", source_md)
    check_clean("dependencies.lock.json", lock_bytes)

    proc = subprocess.Popen(
        ["zstd", "-19", "-T0", "-f", "-o", str(output)],
        stdin=subprocess.PIPE,
    )
    assert proc.stdin is not None
    try:
        with tarfile.open(fileobj=proc.stdin, mode="w|") as tar:
            for path in files:
                rel = path.relative_to(root).as_posix()
                data = path.read_bytes()
                check_clean(rel, data)
                mode = 0o755 if (path.stat().st_mode & 0o111) else 0o644
                add_bytes(tar, f"{ARCHIVE_ROOT}/{rel}", data, mode)
            add_bytes(tar, f"{ARCHIVE_ROOT}/dependencies.lock.json", lock_bytes)
            add_bytes(tar, f"{ARCHIVE_ROOT}/fetch-dependencies.py", FETCH_SCRIPT.encode("utf-8"), 0o755)
            add_bytes(tar, f"{ARCHIVE_ROOT}/NXemuPlus-SOURCE.md", source_md)
    finally:
        proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("zstd compression failed")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("upstream", type=Path)
    cli.add_argument("pipeline", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    archive(args.upstream, args.pipeline, args.output)
