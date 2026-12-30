"""Generate Replay panel spans and Noto Sans masks for the in-game menu."""
from itertools import groupby
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[1]
assets = root / "output/tauri-redunar/ui/assets"


def font(size, weight):
    face = ImageFont.truetype(assets / "noto-sans.ttf", size * 3)
    face.set_variation_by_axes([weight])
    return face


panel = Image.new("RGBA", (528 * 3, 348 * 3))
draw = ImageDraw.Draw(panel)
draw.rounded_rectangle((0, 0, 1583, 1043), 42, "#101010", "#343434", 3)
draw.rounded_rectangle((3, 3, 1580, 212), 39, "#141414")
draw.rectangle((3, 159, 1580, 209), "#141414")
draw.rectangle((3, 210, 1580, 443), "#0d0d0d")
mark = Image.open(assets / "redunar-wordmark.png")
panel.alpha_composite(mark.resize((282, 30), Image.Resampling.LANCZOS), (69, 93))
draw.line((393, 81, 393, 135), "#303030", 3)
draw.text((438, 106), "Instant Replay", "#eee", font(16, 600), anchor="lm")
for y in (70, 148):
    draw.line((3, y * 3, 1578, y * 3), "#303030", 3)
for index, title in enumerate(("Capture", "Quality", "Available")):
    x = 23 + index * 173
    if index:
        draw.line(((x - 22) * 3, 267, (x - 22) * 3, 387), "#303030", 3)
    draw.text((x * 3, 286), title, "#a7a7a7", font(12, 400), anchor="lm")
draw.line((69, 837, 1515, 837), "#303030", 3)
draw.text((69, 937), "Save last", "#a7a7a7", font(13, 400), anchor="lm")
pixels = panel.resize((844, 556), Image.Resampling.LANCZOS).convert("RGBa")
# Fixed length runs bound expansion to one panel. No runtime image decoder.
spans = bytearray()
for color, group in groupby(pixels.get_flattened_data()):
    spans.extend(len(list(group)).to_bytes(2, "little"))
    spans.extend(color)
masks = bytearray()
for size, weight in [(13, 500), (17, 550), (11, 450)]:
    face = font(size, weight)
    for code in range(32, 127):
        glyph = Image.new("L", (60, 72))
        ImageDraw.Draw(glyph).text((3, 34), chr(code), 255, face, anchor="lm")
        advance = face.getlength(chr(code)) / 3
        masks.extend((round(advance * 1.6), round(advance)))
        masks.extend(glyph.resize((32, 38), Image.Resampling.LANCZOS).tobytes())
# Mirror a single antialiased corner for each button. The two masks
# describe how much of the pixel is covered by the border and the fill.
corner = Image.new("RGB", (192, 192))
ImageDraw.Draw(corner).rounded_rectangle(
    (0, 0, 191, 191), 96, fill="lime", outline="red", width=8
)
for border, fill, _ in corner.resize((24, 24), Image.Resampling.BOX).crop((0, 0, 12, 12)).get_flattened_data():
    masks.extend((border, min(fill, 255 - border)))
(root / "crates/redunar-capture/src/menu.rgba").write_bytes(masks + spans)
