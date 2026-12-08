"""Draws the app icon: icon.png (tray, 256 px) and icon.ico (window/taskbar,
and the binary). Run after changing the design:

    .venv/Scripts/python app/gui/assets/make_icon.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
S = 1024  # drawn large, scaled down for smooth edges

GREEN = (30, 215, 96, 255)
DARK = (18, 18, 18, 255)


def draw() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Green rounded tile.
    d.rounded_rectangle((32, 32, S - 32, S - 32), radius=220, fill=GREEN)
    # A dark keycap, slightly 3D: base + top face.
    d.rounded_rectangle((196, 236, S - 196, S - 156), radius=110, fill=(10, 10, 10, 255))
    d.rounded_rectangle((196, 196, S - 196, S - 216), radius=110, fill=DARK)
    # Green play triangle on the keycap.
    cx, cy, r = S // 2 + 20, (196 + S - 216) // 2, 170
    d.polygon([(cx - r * 0.75, cy - r), (cx - r * 0.75, cy + r), (cx + r, cy)], fill=GREEN)
    return img


def main() -> None:
    big = draw()
    big.resize((256, 256), Image.LANCZOS).save(HERE / "icon.png")
    big.save(HERE / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("wrote icon.png, icon.ico")


if __name__ == "__main__":
    main()
