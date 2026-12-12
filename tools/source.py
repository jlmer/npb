"""Archive the exact patched build tree and dependency snapshots."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tarfile


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def tracked(root):
    entries = git(root, "ls-files", "-z", "--stage").split(b"\0")
    for entry in filter(None, entries):
        metadata, raw_path = entry.split(b"\t", 1)
        mode, digest, stage = metadata.split()
        if stage != b"0":
            raise ValueError("The source index contains unresolved changes")
        path = root / raw_path.decode()
        if mode == b"160000":
            if git(path, "rev-parse", "HEAD").strip() != digest:
                raise ValueError(f"Incorrect dependency revision at {path}")
            yield from tracked(path)
        else:
            yield path


def archive(root, pipeline, output):
    root = root.resolve()
    git(root, "diff", "--exit-code", "--ignore-submodules=none")
    with tempfile.TemporaryDirectory() as work, tarfile.open(output, "w:gz", compresslevel=3) as tar:
        dependencies = Path(work) / "dependencies"
        subprocess.run(
            [sys.executable, str(pipeline / "tools/dependency-source.py"), str(root), str(dependencies)],
            check=True,
        )
        tar.add(dependencies, "NXEmuPlus/distribution/dependency-source")
        for path in tracked(root):
            if path.name.casefold() in {"prod.keys", "title.keys", "dev.keys", "keys.txt", "key_retail.bin"}:
                raise ValueError(f"Unexpected key file: {path.relative_to(root)}")
            tar.add(path, "NXEmuPlus/" + str(path.relative_to(root)), recursive=False)
        for path in (pipeline / "patches").glob("*.patch"):
            tar.add(path, "NXEmuPlus/distribution/patches/" + path.name)
        for name in ("brand.sh", "windows-pgo.ps1", "windows-pgo.cmake"):
            tar.add(pipeline / "tools" / name, "NXEmuPlus/distribution/tools/" + name)
        tar.add(pipeline / "branding", "NXEmuPlus/distribution/branding")
        tar.add(pipeline / "SOURCE.md", "NXEmuPlus/NXEmuPlus-SOURCE.md")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("upstream", type=Path)
    cli.add_argument("pipeline", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    archive(args.upstream, args.pipeline, args.output)
