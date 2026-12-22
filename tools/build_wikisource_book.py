#!/usr/bin/env python3
"""Build an eSahitya book repository from chapters cleaned by wikisource_chapters.py.

Usage: build_wikisource_book.py <config.json> <chapters.json> <template-book-dir> <out-dir>

The template is an existing book (premchand-idgah). Its CSS, front and back matter,
licence, and workflow are reused, with names and URLs swapped for the new book.
"""
import base64
import html
import io
import json
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DIGITS = "०१२३४५६७८९"
FONT_BOLD = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"
GOLD = (200, 165, 87)


def devanagari(n):
    return "".join(DIGITS[int(c)] for c in str(n))


def esc(s):
    return html.escape(s, quote=False)


def wiki_url(title):
    return "https://hi.wikisource.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"), safe=":/")


def make_cover(cfg, jpg_path):
    """A plain cloth-bound cover: gold title and author on a solid colour, thin gold frame."""
    w, h = 1400, 2100
    im = Image.new("RGB", (w, h), tuple(cfg["cover_color"]))
    d = ImageDraw.Draw(im)
    d.rectangle([110, 110, w - 110, h - 110], outline=GOLD, width=4)

    def centered(text, font_path, size, y, max_w=1000):
        while True:
            f = ImageFont.truetype(font_path, size, layout_engine=ImageFont.Layout.RAQM)
            box = d.textbbox((0, 0), text, font=f)
            if box[2] - box[0] <= max_w or size < 60:
                break
            size -= 8
        d.text(((w - (box[2] - box[0])) / 2 - box[0], y), text, font=f, fill=GOLD)
        return box

    box = centered(cfg["title"], FONT_BOLD, 330, 760)
    d.line([(610, 1225), (790, 1225)], fill=GOLD, width=3)
    centered(cfg["author"], FONT_REG, 120, 1320)
    im.save(jpg_path, "JPEG", quality=92)


def cover_svg(cfg, href):
    t = f"The cover for {cfg['title_latin']}, by {cfg['author']}"
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" viewBox="0 0 1400 2100">\n'
            f"\t<title>{esc(t)}</title>\n"
            f'\t<image height="2100" width="1400" x="0" y="0" xlink:href="{href}"/>\n'
            "</svg>\n")


def chapter_xhtml(cfg, n, blocks):
    num = devanagari(n)
    out = []
    for b in blocks:
        if b["type"] == "p":
            out.append(f"\t\t\t<p>{esc(b['text'])}</p>")
        elif b["type"] == "break":
            out.append("\t\t\t<hr/>")
        elif b["type"] == "verse":
            spans = "\n\t\t\t\t\t<br/>\n".join(f"\t\t\t\t\t<span>{esc(l)}</span>" for l in b["lines"])
            out.append('\t\t\t<blockquote epub:type="z3998:verse">\n\t\t\t\t<p>\n' + spans + "\n\t\t\t\t</p>\n\t\t\t</blockquote>")
    body = "\n".join(out)
    lang = "hi"
    local_css = ""
    if any(b["type"] == "verse" for b in blocks):
        local_css = '\n\t\t<link href="../css/local.css" rel="stylesheet" type="text/css"/>'
    return f'''<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" epub:prefix="z3998: http://www.daisy.org/z3998/2012/vocab/structure/, se: https://standardebooks.org/vocab/1.0" xml:lang="{lang}">
	<head>
		<title>{num}</title>
		<link href="../css/core.css" rel="stylesheet" type="text/css"/>
		<link href="../css/se.css" rel="stylesheet" type="text/css"/>{local_css}
	</head>
	<body epub:type="bodymatter z3998:fiction">
		<section id="chapter-{n}" epub:type="chapter">
			<h2 epub:type="title">{num}</h2>
{body}
		</section>
	</body>
</html>
'''


def count_words(chapters):
    n = 0
    for c in chapters:
        for b in c["blocks"]:
            if b["type"] == "p":
                n += len(b["text"].split())
            elif b["type"] == "verse":
                n += sum(len(l.split()) for l in b["lines"])
    return n


def main():
    cfg_path, chapters_path, template, out = sys.argv[1:5]
    cfg = json.load(open(cfg_path))
    chapters = json.load(open(chapters_path))
    template, out = Path(template), Path(out)
    n_ch = len(chapters)

    if out.exists():
        sys.exit(f"{out} already exists")
    shutil.copytree(template, out, ignore=shutil.ignore_patterns(".git", "text", "images", "toc.xhtml", "content.opf"))
    (out / "src/epub/text").mkdir(parents=True, exist_ok=True)
    (out / "src/epub/images").mkdir(parents=True, exist_ok=True)
    (out / "images").mkdir(exist_ok=True)

    old = {  # strings in the template book that are specific to it
        "title": "ईदगाह", "title_latin": "Idgah", "slug": "idgah", "repo": "premchand-idgah",
    }
    old_text_url = wiki_url("प्रेमचंद की सर्वश्रेष्ठ कहानियां/ईदगाह")
    old_scan_url = wiki_url("चित्र:प्रेमचंद की सर्वश्रेष्ठ कहानियां.djvu")
    release_iso = cfg["date"] + "T00:00:00Z"
    release_human = cfg["date_human"]

    def retarget(s):
        s = s.replace(old_text_url, cfg["text_url"]).replace(old_scan_url, cfg["scan_url"])
        s = s.replace("2026-12-20T00:00:00Z", release_iso).replace("December 20, 2026", release_human)
        s = s.replace(old["repo"], cfg["repo"])
        s = s.replace("premchand/idgah", f"{cfg['author_slug']}/{cfg['slug']}")
        s = s.replace(old["title"], cfg["title"]).replace(old["title_latin"], cfg["title_latin"])
        s = s.replace("died in 1936", f"died in {cfg['author_died']}")
        return s

    # Front and back matter: reuse the template's wording.
    for name in ("titlepage", "imprint", "colophon", "uncopyright"):
        s = (template / f"src/epub/text/{name}.xhtml").read_text(encoding="utf-8")
        (out / f"src/epub/text/{name}.xhtml").write_text(retarget(s), encoding="utf-8")

    # Chapters.
    for i, c in enumerate(chapters, 1):
        (out / f"src/epub/text/chapter-{i}.xhtml").write_text(chapter_xhtml(cfg, i, c["blocks"]), encoding="utf-8")

    if any(b["type"] == "verse" for c in chapters for b in c["blocks"]):
        with open(out / "src/epub/css/local.css", "a", encoding="utf-8") as f:
            f.write("\n[epub|type~=\"z3998:verse\"] p{\n\ttext-align: initial;\n\ttext-indent: 0;\n}\n\n"
                    "[epub|type~=\"z3998:verse\"] span{\n\tdisplay: block;\n\tpadding-left: 1em;\n\ttext-indent: -1em;\n}\n")

    # Cover.
    make_cover(cfg, out / "images/cover.jpg")
    (out / "images/cover.svg").write_text(cover_svg(cfg, "cover.jpg"), encoding="utf-8")
    b64 = base64.b64encode((out / "images/cover.jpg").read_bytes()).decode()
    (out / "src/epub/images/cover.svg").write_text(cover_svg(cfg, "data:image/jpeg;base64," + b64), encoding="utf-8")

    # Table of contents.
    toc_items = "".join(
        f'\t\t\t\t<li>\n\t\t\t\t\t<a href="text/chapter-{i}.xhtml#chapter-{i}">{devanagari(i)}</a>\n\t\t\t\t</li>\n'
        for i in range(1, n_ch + 1))
    toc = (template / "src/epub/toc.xhtml").read_text(encoding="utf-8")
    toc = re.sub(r'(\t\t\t\t<li>\n\t\t\t\t\t<a href="text/chapter-1\.xhtml#chapter-1">[^<]*</a>\n\t\t\t\t</li>\n)', lambda m: toc_items, toc, count=1)
    toc = re.sub(r'(<a href="text/chapter-1\.xhtml" epub:type="bodymatter">)[^<]*(</a>)', rf"\g<1>{cfg['title']}\g<2>", toc)
    (out / "src/epub/toc.xhtml").write_text(toc, encoding="utf-8")

    # Package file.
    opf = (template / "src/epub/content.opf").read_text(encoding="utf-8")
    opf = retarget(opf)
    opf = re.sub(r'<dc:source>.*?</dc:source>\n\t\t<dc:source>.*?</dc:source>',
                 f"<dc:source>{cfg['text_url']}</dc:source>\n\t\t<dc:source>{cfg['scan_url']}</dc:source>", opf, flags=re.S)
    opf = re.sub(r'<meta property="file-as" refines="#title">[^<]*</meta>',
                 f'<meta property="file-as" refines="#title">{cfg["title_latin"]}</meta>', opf)
    opf = re.sub(r'<dc:subject id="subject-1">[^<]*</dc:subject>', f'<dc:subject id="subject-1">{cfg["subject"]}</dc:subject>', opf)
    opf = re.sub(r'<meta property="schema:abstract">[^<]*</meta>', f'<meta property="schema:abstract">{esc(cfg["abstract"])}</meta>', opf)
    opf = re.sub(r"(<dc:description>\s*)&lt;p&gt;.*?&lt;/p&gt;(\s*</dc:description>)",
                 lambda m: f"{m.group(1)}&lt;p&gt;{esc(cfg['abstract'])}&lt;/p&gt;{m.group(2)}", opf, flags=re.S)
    opf = re.sub(r'<meta property="schema:wordCount">\d+</meta>',
                 f'<meta property="schema:wordCount">{count_words(chapters)}</meta>', opf)
    # Reading ease is an English-language score, so it is left out for Hindi books.
    opf = re.sub(r'\t\t<meta property="schema:educationalLevel">[^<]*</meta>\n', "", opf)
    chapter_items = "".join(
        f'\t\t<item href="text/chapter-{i}.xhtml" id="chapter-{i}.xhtml" media-type="application/xhtml+xml"/>\n'
        for i in range(1, n_ch + 1))
    opf = opf.replace('\t\t<item href="text/chapter-1.xhtml" id="chapter-1.xhtml" media-type="application/xhtml+xml"/>\n', chapter_items)
    spine_items = "".join(f'\t\t<itemref idref="chapter-{i}.xhtml"/>\n' for i in range(1, n_ch + 1))
    opf = opf.replace('\t\t<itemref idref="chapter-1.xhtml"/>\n', spine_items)
    (out / "src/epub/content.opf").write_text(opf, encoding="utf-8")
    print(f"built {out} with {n_ch} chapters, {count_words(chapters)} words")


if __name__ == "__main__":
    main()
