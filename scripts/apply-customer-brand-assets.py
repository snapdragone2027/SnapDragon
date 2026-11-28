#!/usr/bin/env python3
"""Replace visible legacy SnapTube wordmarks with SnapDragon artwork in a decoded APK."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import sys

root = Path(sys.argv[1])
font_candidates = [
    Path('/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf'),
    Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
    Path('/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf'),
]
font_path = next((p for p in font_candidates if p.is_file()), None)
if font_path is None:
    raise SystemExit('No supported bold font found for SnapDragon brand assets')

def fitted_font(draw, text, max_width, start_size):
    size = start_size
    while size > 8:
        font = ImageFont.truetype(str(font_path), size)
        box = draw.textbbox((0, 0), text, font=font)
        if box[2] - box[0] <= max_width:
            return font, box
        size -= 1
    raise SystemExit('Could not fit SnapDragon wordmark')

def wordmark_image(width, height, color=(255, 160, 0, 255)):
    image = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    text = 'SnapDragon'
    font, box = fitted_font(draw, text, width - 16, int(height * 0.62))
    tw, th = box[2] - box[0], box[3] - box[1]
    x = (width - tw) // 2 - box[0]
    y = (height - th) // 2 - box[1]
    draw.text((x + max(1, width // 150), y + max(2, height // 50)), text, font=font, fill=(65, 65, 65, 145))
    draw.text((x, y), text, font=font, fill=color)
    return image

def dialog_logo(size):
    scale = size / 220.0
    image = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    def q(v): return int(round(v * scale))
    cx, cy, radius = q(110), q(80), q(66)
    d.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), fill=(255, 211, 35, 255))
    d.rounded_rectangle((q(64), q(52), q(156), q(108)), radius=q(14), fill=(255,255,255,255))
    orange = (255,104,0,255)
    d.rounded_rectangle((q(106),q(63),q(114),q(91)),radius=q(3),fill=orange)
    d.polygon([(q(87),q(84)),(q(110),q(108)),(q(133),q(84)),(q(120),q(84)),(q(120),q(78)),(q(100),q(78)),(q(100),q(84))],fill=orange)
    d.rounded_rectangle((q(84),q(111),q(136),q(118)),radius=q(3),fill=orange)
    text = 'SnapDragon'
    font, box = fitted_font(d, text, q(210), q(29))
    tw, th = box[2] - box[0], box[3] - box[1]
    x = (size - tw) // 2 - box[0]
    y = q(165) - box[1]
    d.text((x+q(1),y+q(2)),text,font=font,fill=(65,65,65,150))
    d.text((x,y),text,font=font,fill=(255,160,0,255))
    return image

res = root / 'res'
drawable = res / 'drawable'
drawable.mkdir(parents=True, exist_ok=True)

# Preserve the existing resource names so current layouts and code keep resolving.
for old in (drawable / 'ic_snapdragon_text.xml', drawable / 'snapdragon_logo.xml'):
    if old.exists():
        old.unlink()
wordmark_image(500, 120).save(drawable / 'ic_snapdragon_text.png', optimize=True)
wordmark_image(180, 44).save(drawable / 'snapdragon_logo.png', optimize=True)

xxhdpi = res / 'drawable-xxhdpi'
xxhdpi.mkdir(parents=True, exist_ok=True)
for old in (xxhdpi / 'splash_snapdragon.webp', xxhdpi / 'splash_snapdragon_gray.webp'):
    if old.exists():
        old.unlink()
wordmark_image(400, 160, (255,160,0,255)).save(xxhdpi / 'splash_snapdragon.webp', format='WEBP', quality=96, method=6)
wordmark_image(400, 160, (190,190,190,255)).save(xxhdpi / 'splash_snapdragon_gray.webp', format='WEBP', quality=96, method=6)

for dirname, size in (('drawable-xhdpi', 220), ('drawable-xxhdpi', 330)):
    folder = res / dirname
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / 'ic_dialog_snapdragon_logo.webp'
    if target.exists():
        target.unlink()
    dialog_logo(size).save(target, format='WEBP', quality=96, method=6)

# Update every textual resource reference to the new resource entry names.
# Resource IDs remain assigned by apktool from the decoded resource table.
resource_names = {
    'ic_snaptube_text': 'ic_snapdragon_text',
    'snaptube_logo': 'snapdragon_logo',
    'splash_snaptube_gray': 'splash_snapdragon_gray',
    'splash_snaptube': 'splash_snapdragon',
    'ic_dialog_snaptube_logo': 'ic_dialog_snapdragon_logo',
}
text_suffixes = {'.xml', '.smali', '.java', '.kt', '.json', '.txt', '.properties'}
for path in root.rglob('*'):
    if not path.is_file() or path.suffix.lower() not in text_suffixes:
        continue
    try:
        before = path.read_text(encoding='utf-8')
    except (UnicodeDecodeError, OSError):
        continue
    after = before
    for old_name, new_name in resource_names.items():
        after = after.replace(old_name, new_name)
    if after != before:
        path.write_text(after, encoding='utf-8')

# Ensure no old branded resource filenames remain after the rename.
legacy = [str(p.relative_to(root)) for p in res.rglob('*') if p.is_file() and 'snaptube' in p.name.lower()]
if legacy:
    raise SystemExit('Legacy branded resource filenames remain: ' + ', '.join(legacy))
print('SnapDragon wordmark, splash, and dialog assets renamed with all textual resource references updated.')
