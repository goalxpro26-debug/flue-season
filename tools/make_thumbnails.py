#!/usr/bin/env python3
"""Flue Season - GD thumbnails from real gameplay screenshots.
Rules enforced: JPG only; exact sizes 512x384 / 512x512 / 200x120 /
1280x720 / 1280x550; no squeezing (crops match target aspect exactly);
200x120 and 1280x550 have NO added text, logo, or buttons; main sizes
carry the bold FLUE SEASON title in old style serif; no IP (all
original art).
Usage: python3 tools/make_thumbnails.py [source.png]
Default source: verify/midgame.png (level 8 wall part-sealed by the
autoplay bot, captured by verify/shot_midgame.js). 1280x720 is the
title screen (title already rendered in-game).
Layout (page coords, PNG y down = 640 - GUI y): top bar y 0-48,
wall x 40-770 y 62-544, tray x 790-1116, ROTATE/HINT/UNDO buttons
y 508-564 (avoided in no-text crops).
"""
import sys
import os
from PIL import Image, ImageDraw, ImageFont

FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf'
HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)


def crop_exact(im, box, tw, th):
    """Crop `box` adjusted to exactly tw:th aspect, centred."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    want = tw / th
    if w / h > want:
        nw = int(h * want)
        cx = (x0 + x1) // 2
        x0, x1 = cx - nw // 2, cx + nw // 2
    else:
        nh = int(w / want)
        cy = (y0 + y1) // 2
        y0, y1 = cy - nh // 2, cy + nh // 2
    return im.crop((x0, y0, x1, y1)).resize((tw, th), Image.LANCZOS)


def add_title(im, lines, y_frac, scale=0.16):
    """Bold outlined FLUE SEASON title, one word per line."""
    d = ImageDraw.Draw(im)
    W, H = im.size
    fs = int(W * scale)
    fills = [(216, 96, 48), (38, 138, 146)]
    while True:
        font = ImageFont.truetype(FONT, fs)
        widths = [d.textbbox((0, 0), ln, font=font,
                             stroke_width=max(2, fs // 10))[2]
                  for ln in lines]
        if max(widths) <= int(W * 0.92) or fs <= 10:
            break
        fs = int(fs * 0.92)
    lh = int(fs * 1.18)
    y = int(H * y_frac - lh * len(lines) / 2)
    for i, line in enumerate(lines):
        d.text((W // 2, y), line, font=font, fill=fills[i % len(fills)],
               stroke_width=max(2, fs // 10),
               stroke_fill=(247, 238, 216), anchor="ma")
        y += lh
    return im


def save(im, path):
    im.convert('RGB').save(path, 'JPEG', quality=90)
    print('wrote', path, im.size)



def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        PROJ, 'verify', 'midgame.png')
    im = Image.open(src).convert('RGB')
    out = os.path.join(PROJ, 'dist', 'gd-upload')
    os.makedirs(out, exist_ok=True)
    jobs = [
        # Wall + tray edge, exact 4:3 box. Title over the top bar.
        ('thumbnail_512x384.jpg', (0, 0, 853, 640), 512, 384,
         ['FLUE SEASON'], 0.09, None, 0.085),
        ('thumbnail_512x512.jpg', (0, 20, 620, 640), 512, 512,
         ['FLUE', 'SEASON'], 0.13, None, 0.125),
        # Wall band, exact 5:3, no added text, no buttons, no top bar.
        ('thumbnail_200x120.jpg', (30, 60, 783, 512), 200, 120,
         None, 0, None),
        # Title screen: FLUE SEASON already rendered in-game.
        ('thumbnail_1280x720.jpg', (0, 0, 1136, 640), 1280, 720,
         None, 0, 'verify/01-title.png'),
        # Wall + tray band, exact aspect, ends above the buttons.
        # No added title.
        ('thumbnail_1280x550.jpg', (33, 48, 1103, 508), 1280, 550,
         None, 0, None),
    ]
    for job in jobs:
        name, box, tw, th, title, y_frac, srcname = job[:7]
        tscale = job[7] if len(job) > 7 else 0.16
        sim = Image.open(os.path.join(PROJ, srcname)).convert('RGB') \
            if srcname else im
        img = crop_exact(sim, box, tw, th)
        if title:
            img = img.convert('RGBA')
            img = add_title(img, title, y_frac, tscale)
        save(img, os.path.join(out, name))


if __name__ == '__main__':
    main()
