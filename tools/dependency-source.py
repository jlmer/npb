"""Download full source for the binary dependencies of the official build recipes."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.request import urlopen


FFMPEG_BIN = "e6a57813e1e6c673c777da49317e5046a57e13fc"
FFMPEG_CODE = "eaddd1d7140bab19e5a4403d3c0f61fe5f59cb75"
MOLTEN_VK = "fb1afa9b968226f694efa45625bb7ef90928f4df"
DEPS = {
    "FFmpeg/FFmpeg": FFMPEG_CODE,
    "fab918/MoltenVK": MOLTEN_VK,
    "USCiLab/cereal": "a56bad8bbb770ee266e930c95d37fff2a5be7fea",
    "KhronosGroup/Vulkan-Headers": "e3b1eec08173d6b825cd3ac88c885a63b621504a",
    "KhronosGroup/SPIRV-Cross": "aa217aeb6c9f0ace7a0ab233b28807edf45eb165",
    "KhronosGroup/SPIRV-Tools": "0d6fd73ca73830ccab5fa1f00ed5ed40124e2c55",
    "KhronosGroup/SPIRV-Headers": "29981f65241605e08b0ede4cfeb999fe3b723c6a",
    "KhronosGroup/Vulkan-Tools": "8c66b352925cb771f793a4d3220b1321ae0febf1",
    "zeux/Volk": "776893306c5d3b22b6185b5d4a258b81d94572bf",
}
PLATFORMS = {
    "Windows x64": "libavutil.lib",
    "Android ARM64": "arm64-v8a/libavutil.a",
    "Linux x64": "linux-x64/libavutil.a",
    "macOS ARM64": "macos-arm64/libavutil.a",
}


def run(root, output):
    if subprocess.check_output(
        ["git", "-C", str(root / "external/ffmpeg"), "rev-parse", "HEAD"], text=True
    ).strip() != FFMPEG_BIN:
        raise ValueError("The upstream FFmpeg binary revision changed. Audit corresponding source.")
    cmake = (root / "external/CMakeLists.txt").read_text()
    if not re.search(r'set\(_nxemu_moltenvk_tag "' + MOLTEN_VK + r'"\)', cmake):
        raise ValueError("The upstream MoltenVK revision changed. Update corresponding source.")
    output.mkdir()
    with (output / "ffmpeg-configure.txt").open("w") as stream:
        for name, library in PLATFORMS.items():
            path = root / "external/ffmpeg/lib" / library
            build_info = path.with_name("BUILDINFO.txt")
            if build_info.is_file():
                print(name, build_info.read_text(), sep="\n", file=stream)
                continue
            strings = subprocess.check_output(
                ["strings", str(path)],
                text=True, errors="replace"
            )
            recipe = next((line for line in strings.splitlines() if line.startswith("--prefix=")), None)
            if recipe is None:
                raise ValueError(f"No recorded FFmpeg build configuration for {name}")
            print(name, recipe, "", sep="\n", file=stream)

    def download(item):
        repo, revision = item
        name = repo.split("/")[1]
        url = f"https://codeload.github.com/{repo}/tar.gz/{revision}"
        with urlopen(url, timeout=90) as response, (output / (name + ".tar.gz")).open("wb") as file:
            shutil.copyfileobj(response, file)
        return f"{name}: https://github.com/{repo}/tree/{revision}\n"

    with ThreadPoolExecutor(max_workers=4) as pool:
        (output / "revisions.txt").write_text("".join(pool.map(download, DEPS.items())))


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
