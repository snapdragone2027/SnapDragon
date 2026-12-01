#!/usr/bin/env python3
"""Replace visible legacy SnapTube wordmarks with SnapDragon artwork in a decoded APK."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import sys

root = Path(sys.argv[1])
import os

# Search common Linux/Termux font locations plus any caller-supplied FONT_PATH.
font_candidates = [
    Path('/system/fonts/Roboto-Bold.ttf'),
    Path('/system/fonts/RobotoCondensed-Bold.ttf'),
    Path('/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf'),
    Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
    Path('/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf'),
]
font_dirs = [Path.home() / '.fonts']
prefix = os.environ.get('PREFIX')
if prefix:
    font_dirs.append(Path(prefix) / 'share' / 'fonts')
for entry in os.environ.get('FONT_PATH', '').split(os.pathsep):
    if entry:
        candidate = Path(entry).expanduser()
        if candidate.is_dir():
            font_dirs.append(candidate)
        elif candidate.is_file():
            font_candidates.insert(0, candidate)

for directory in font_dirs:
    if directory.is_dir():
        font_candidates.extend(
            p for p in directory.rglob('*')
            if p.is_file() and p.suffix.lower() in {'.ttf', '.otf'}
            and ('bold' in p.stem.lower() or 'black' in p.stem.lower())
        )

font_path = next((p for p in font_candidates if p.is_file()), None)
try:
    fallback_font = ImageFont.load_default() if font_path is None else None
except Exception:
    fallback_font = None

def fitted_font(draw, text, max_width, start_size):
    if font_path is None:
        font = fallback_font or ImageFont.load_default()
        box = draw.textbbox((0, 0), text, font=font)
        return (font, box) if box[2] - box[0] <= max_width else (None, None)
    size = start_size
    while size > 8:
        font = ImageFont.truetype(str(font_path), size)
        box = draw.textbbox((0, 0), text, font=font)
        if box[2] - box[0] <= max_width:
            return font, box
        size -= 1
    # A missing/fallback font must never abort the APK branding pass.
    return None, None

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
    if font is not None and box is not None:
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
    if font is not None and box is not None:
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
for old in (
    drawable / 'ic_snapdragon_text.xml', drawable / 'snapdragon_logo.xml',
    drawable / 'ic_snaptube_text.xml', drawable / 'snaptube_logo.xml',
):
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

# Rename all remaining customer resource identifiers, paths, and references.
# Resource numeric IDs are preserved; only their symbolic names change.
import re

def brand_name(value):
    return value.replace('SNAPTUBE', 'SNAPDRAGON').replace('Snaptube', 'SnapDragon').replace('snaptube', 'snapdragon')

# Android resource references and name attributes (public.xml, values, layouts,
# manifest labels, IDs, styles, drawable references, and settings resources).
resource_ref = re.compile(r"(@\+?(?:[A-Za-z0-9_.]+/)?)([A-Za-z0-9_.]+)")
name_attr = re.compile(r"""(\bname=["'])([^"']+)(["'])""")
text_suffixes = {'.xml', '.smali', '.java', '.kt'}
for path in list(root.rglob('*')):
    if not path.is_file() or path.suffix.lower() not in text_suffixes:
        continue
    try:
        before = path.read_text(encoding='utf-8')
    except (UnicodeDecodeError, OSError):
        continue
    after = before
    if path.suffix.lower() == '.xml':
        after = name_attr.sub(lambda m: m.group(1) + brand_name(m.group(2)) + m.group(3), after)
        after = resource_ref.sub(lambda m: m.group(1) + brand_name(m.group(2)), after)
        after = re.sub(r"""(android:scheme=["'])snaptube(["'])""", r"\1snapdragon\2", after)
    elif path.suffix.lower() == '.smali':
        # Only rename generated Android resource field names, not third-party
        # SDK symbols or service integration class/method names.
        after = re.sub(
            r"(R\$[A-Za-z0-9_]+;->)([A-Za-z0-9_$]+)",
            lambda m: m.group(1) + brand_name(m.group(2)), after
        )
        if path.name.startswith('R$') or path.name == 'R.smali':
            after = re.sub(
                r"(?m)^(\.field\s+[^\n]*?\s)([A-Za-z0-9_$]+)(:)",
                lambda m: m.group(1) + brand_name(m.group(2)) + m.group(3), after
            )
    else:
        after = brand_name(after)
    if after != before:
        path.write_text(after, encoding='utf-8')

# Rename every resource filename containing the old brand while retaining its
# original resource directory/qualifier and preserving file bytes.
renamed_paths = 0
for path in sorted(res.rglob('*'), key=lambda p: len(p.parts), reverse=True):
    if not path.exists() or not path.name:
        continue
    new_name = brand_name(path.name)
    if new_name == path.name:
        continue
    target = path.with_name(new_name)
    if target.exists():
        # These six resources have just been regenerated as SnapDragon artwork
        # above. Keep the generated target and discard the old branded source.
        generated_replacements = {
            'ic_snaptube_text.png', 'snaptube_logo.png',
            'splash_snaptube.webp', 'splash_snaptube_gray.webp',
            'ic_dialog_snaptube_logo.webp',
        }
        if path.is_file() and target.is_file() and path.name in generated_replacements:
            path.unlink()
            continue
        if path.is_file() and target.is_file() and path.read_bytes() == target.read_bytes():
            path.unlink()
            continue
        if path.is_dir() and target.is_dir():
            for child in list(path.iterdir()):
                destination = target / child.name
                if destination.exists():
                    raise SystemExit(f'Resource directory merge collision: {child} -> {destination}')
                child.rename(destination)
            path.rmdir()
            continue
        raise SystemExit(f'Resource rename collision: {path} -> {target}')
    path.rename(target)
    renamed_paths += 1

# Confirm no old-brand resource paths, resource name attributes, or Android
# resource references remain. External URLs/SDK names outside resource IDs stay intact.
legacy_paths = [str(p.relative_to(root)) for p in res.rglob('*') if p.is_file() and 'snaptube' in p.name.lower()]
legacy_refs = []
for path in [root / 'AndroidManifest.xml', *res.rglob('*.xml')]:
    if not path.is_file():
        continue
    try:
        data = path.read_text(encoding='utf-8')
    except (UnicodeDecodeError, OSError):
        continue
    # Manifest component android:name values are class names; the dedicated
    # namespace migration runs immediately after this resource pass.
    legacy_name = path != (root / 'AndroidManifest.xml') and re.search(r"""\bname=["'][^"']*snaptube""", data, re.I)
    if legacy_name or re.search(r'@[A-Za-z0-9_+./]*snaptube', data, re.I) or 'android:scheme="snaptube"' in data:
        legacy_refs.append(str(path.relative_to(root)))
if legacy_paths or legacy_refs:
    raise SystemExit('Legacy resource identity remains. Paths=' + ', '.join(legacy_paths[:20]) + '; references=' + ', '.join(legacy_refs[:20]))
print(f'Renamed {renamed_paths} resource paths and updated Android resource references.')
print('SnapDragon wordmark, splash, and dialog assets renamed with all textual resource references updated.')
