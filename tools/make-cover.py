#!/usr/bin/env python3
"""Make the default eSahitya cover: a plain cloth-bound look with a thin gilt frame, the title and the author.

Usage: make-cover.py --book-dir DIR --title TITLE --author AUTHOR [--english-title T] [--bg '#hex'] [--fg '#hex']
Writes DIR/images/cover.jpg, DIR/images/cover.svg and DIR/src/epub/images/cover.svg.
Needs Pillow with libraqm for Devanagari shaping, and the Noto Serif Devanagari fonts.
"""
import argparse, base64, io, os, random
from PIL import Image, ImageDraw, ImageFont, ImageFilter

FONT_DIR = '/usr/share/fonts/truetype/noto/'
W, H = 1400, 2100

ap = argparse.ArgumentParser()
ap.add_argument('--book-dir', required=True)
ap.add_argument('--title', required=True)
ap.add_argument('--author', required=True)
ap.add_argument('--english-title', default=None, help='Used only for the image description.')
ap.add_argument('--bg', default='#26304a', help='Cloth colour.')
ap.add_argument('--fg', default='#c8a85a', help='Gilt colour.')
a = ap.parse_args()

def hex_rgb(h): h = h.lstrip('#'); return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
bg, fg = hex_rgb(a.bg), hex_rgb(a.fg)

# Cloth: the base colour with very fine grain, so it does not look like a flat screen.
random.seed(7)
grain = Image.effect_noise((W, H), 14).convert('L')
base = Image.new('RGB', (W, H), bg)
im = Image.blend(base, Image.merge('RGB', (grain, grain, grain)), 0.045)
d = ImageDraw.Draw(im)

# One thin gilt frame, inset from the edge.
m = 110
d.rectangle([m, m, W - m, H - m], outline=fg, width=4)

E = ImageFont.Layout.RAQM
def fit(text, path, start, maxw):
    size = start
    while size > 40:
        f = ImageFont.truetype(path, size, layout_engine=E)
        b = d.textbbox((0, 0), text, font=f, language='hi')
        if b[2] - b[0] <= maxw: return f
        size -= 6
    return f

def centred(text, font, y, fill):
    b = d.textbbox((0, 0), text, font=font, language='hi')
    d.text(((W - (b[2] - b[0])) // 2 - b[0], y - b[1]), text, font=font, fill=fill, language='hi')
    return b[3] - b[1]

title_font = fit(a.title, FONT_DIR + 'NotoSerifDevanagari-Bold.ttf', 300, W - 2 * (m + 120))
author_font = fit(a.author, FONT_DIR + 'NotoSerifDevanagari-Regular.ttf', 110, W - 2 * (m + 160))

th = centred(a.title, title_font, 760, fg)
rule_y = 760 + th + 150
d.line([(W // 2 - 90, rule_y), (W // 2 + 90, rule_y)], fill=fg, width=3)
centred(a.author, author_font, rule_y + 110, fg)

out = os.path.join(a.book_dir, 'images'); os.makedirs(out, exist_ok=True)
jpg = os.path.join(out, 'cover.jpg')
im.save(jpg, quality=90, optimize=True)

desc = a.english_title or a.title
title_text = f'The cover for {desc}, by {a.author}'
svg = lambda href: f'''<?xml version="1.0" encoding="utf-8"?>
<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" viewBox="0 0 {W} {H}">
	<title>{title_text}</title>
	<image height="{H}" width="{W}" x="0" y="0" xlink:href="{href}"/>
</svg>
'''
open(os.path.join(out, 'cover.svg'), 'w', encoding='utf8').write(svg('cover.jpg'))
b64 = base64.b64encode(open(jpg, 'rb').read()).decode()
epub_img = os.path.join(a.book_dir, 'src', 'epub', 'images'); os.makedirs(epub_img, exist_ok=True)
open(os.path.join(epub_img, 'cover.svg'), 'w', encoding='utf8').write(svg('data:image/jpeg;base64,' + b64))
im.resize((420, 630), Image.LANCZOS).save(os.path.join(os.path.dirname(os.path.abspath(a.book_dir)), '.cover-preview.png'))
print('wrote', jpg)
