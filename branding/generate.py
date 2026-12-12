"""Regenerate every NXemuPlus icon from branding/logo-1024.jpg (needs Pillow).

The output mirrors the NXEmu source tree under branding/assets/, so
tools/brand.sh can copy it over the patched sources, plus the site images.
"""
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
OUT = HERE / "assets"
SITE = HERE.parent / "site"
BACKGROUND = (10, 8, 9)  # sampled from the logo's corners
MASTER = Image.open(HERE / "logo-1024.jpg").convert("RGB")
ANDROID = "src/android/app/src/main"
DENSITIES = {  # name: launcher px (legacy), foreground px (108 dp canvas)
    "ldpi": (36, None), "mdpi": (48, 108), "hdpi": (72, 162),
    "xhdpi": (96, 216), "xxhdpi": (144, 324), "xxxhdpi": (192, 432),
}


def scaled(size, source=MASTER):
    return source.resize((size, size), Image.LANCZOS)


def mask(size, shape, radius=0.22):
    layer = Image.new("L", (size * 4, size * 4), 0)
    draw = ImageDraw.Draw(layer)
    box = (0, 0, size * 4 - 1, size * 4 - 1)
    if shape == "circle":
        draw.ellipse(box, fill=255)
    else:
        draw.rounded_rectangle(box, radius=int(size * 4 * radius), fill=255)
    return layer.resize((size, size), Image.LANCZOS)


def shaped(size, shape):
    image = scaled(size).convert("RGBA")
    image.putalpha(mask(size, shape))
    return image


def foreground(size):
    """Adaptive icon layer: the logo inside the 72/108 safe zone."""
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    inner = round(size * 72 / 108)
    layer.paste(scaled(inner).convert("RGBA"), ((size - inner) // 2,) * 2)
    return layer


def save(image, relative, **options):
    target = OUT / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target, **options)


def main():
    for size, relative in ((300, "src/nxemu/ui/assets/images/nxemu-logo.png"),
                           (128, "src/nxemu/ui/assets/images/window-icon.png"),
                           (300, f"{ANDROID}/assets/ui/images/nxemu-logo.png"),
                           (128, f"{ANDROID}/assets/ui/images/window-icon.png"),
                           (512, f"{ANDROID}/res/drawable/ic_nxemu_splash.png")):
        save(scaled(size), relative, optimize=True)

    for name, (legacy, fg) in DENSITIES.items():
        save(shaped(legacy, "square"), f"{ANDROID}/res/mipmap-{name}/ic_launcher.webp", quality=95)
        save(shaped(legacy, "circle"), f"{ANDROID}/res/mipmap-{name}/ic_launcher_round.webp", quality=95)
        if fg:
            save(foreground(fg), f"{ANDROID}/res/mipmap-{name}/ic_launcher_foreground.webp", lossless=True)
    background = "#%02x%02x%02x" % BACKGROUND
    target = OUT / f"{ANDROID}/res/values/ic_launcher_background.xml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
                      f'    <color name="ic_launcher_background">{background}</color>\n</resources>\n')

    ico = shaped(256, "square")
    save(ico, "src/nxemu/windows/icons/nxemu.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])

    with tempfile.TemporaryDirectory() as work:
        iconset = Path(work) / "nxemu.iconset"
        iconset.mkdir()
        for base in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                name = f"icon_{base}x{base}{'@2x' if scale == 2 else ''}.png"
                shaped(base * scale, "square").save(iconset / name)
        target = OUT / "src/nxemu/macos/nxemu.icns"
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(target)], check=True)

    SITE.mkdir(exist_ok=True)
    scaled(512).save(SITE / "logo.png", optimize=True)
    scaled(180).save(SITE / "apple-touch-icon.png", optimize=True)
    shaped(64, "square").save(SITE / "favicon.png", optimize=True)
    scaled(1024).save(SITE / "social.jpg", quality=88)


if __name__ == "__main__":
    main()
