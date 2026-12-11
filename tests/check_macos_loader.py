"""Run the synthetic NCA and firmware staging checks against a CMake macOS build."""
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile


def main():
    build = Path(sys.argv[1]).resolve()
    tests = Path(__file__).resolve().parent
    database = json.loads((build / "compile_commands.json").read_text())
    tool = next(item for item in database if item["file"].endswith("/firmware_install.cpp"))
    loader = build / "modules/arm64/Release/loader/libnxemu-loader.dylib"
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        for test, fixture in (
            ("nca_read_test", "nca_fixtures.py"),
            ("firmware_stage_test", "firmware_fixtures.py"),
        ):
            inputs = root / test
            subprocess.run([sys.executable, tests / fixture, inputs], check=True)
            args = shlex.split(tool["command"])
            args[args.index(tool["file"])] = str(tests / f"{test}.cpp")
            args[args.index("-o") + 1] = str(root / "test.o")
            subprocess.run(args + ["-O0", "-fno-lto"], cwd=tool["directory"], check=True)
            executable = root / "test"
            subprocess.run(
                ["clang++", root / "test.o", loader, "-Wl,-rpath," + str(loader.parent), "-o", executable],
                check=True,
            )
            subprocess.run([executable, inputs], check=True)
            print(f"{test} passed")


if __name__ == "__main__":
    main()
