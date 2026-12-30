"""Rebuild the premultiplied Replay notice and its bounded metadata alphabet."""
from io import BytesIO
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFilter, ImageFont

root = Path(__file__).resolve().parents[1]
font = root / "output/tauri-redunar/ui/assets/noto-sans.ttf"
logo = (root / "assets/branding/redunar-logo.svg").read_text()
mark = logo.replace("#8F1F35", "#e7474f").replace('fill="#000000"', 'fill="none"')
icon = subprocess.run(["rsvg-convert", "-w", "168"], input=mark.encode(),
                      capture_output=True, check=True)
surface = Image.new("RGBA", (224 * 4, 88 * 4))
draw = ImageDraw.Draw(surface)
draw.rounded_rectangle((24, 28, 871, 323), 60, fill=(0, 0, 0, 96))
surface = surface.filter(ImageFilter.GaussianBlur(12))
draw = ImageDraw.Draw(surface)
draw.rounded_rectangle((24, 20, 871, 315), 60, "#141414", "#303030", 4)
draw.rounded_rectangle((80, 76, 263, 259), 48, "#0c0c0c", "#303030", 4)
surface.alpha_composite(Image.open(BytesIO(icon.stdout)).convert("RGBA"), (88, 84))
heading = ImageFont.truetype(font, 68)
heading.set_variation_by_axes([650])
draw.text((320, 152), "Replay saved", "#eeeeee", font=heading, anchor="ls")
pixels = surface.resize((224, 88), Image.Resampling.LANCZOS).convert("RGBa").tobytes()
small = ImageFont.truetype(font, 52)
for char in "0123456789 sec·MB<.":
    glyph = Image.new("L", (56, 80))
    ImageDraw.Draw(glyph).text((0, 60), char, 255, font=small, anchor="ls")
    pixels += bytes([round(small.getlength(char) / 4)])
    pixels += glyph.resize((14, 20), Image.Resampling.LANCZOS).tobytes()
(root / "crates/redunar-capture/src/notice.rgba").write_bytes(pixels)
