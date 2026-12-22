#!/usr/bin/env python3
"""Fetch the chapters of a Hindi Wikisource work and clean them into paragraphs.

Usage: wikisource_chapters.py <out.json> <page title> <chapter suffix>...

Each chapter is fetched as rendered HTML from the MediaWiki API (so transcluded
Page: namespace text is expanded), then reduced to a list of blocks:
  {"type": "p", "text": "..."}                paragraph
  {"type": "verse", "lines": ["...", ...]}    poem / quoted verse
The cleanup handles the transcription problems found in practice:
  * page-number spans, indent spans, and invisible joiner characters
  * stray printed page numbers sitting between paragraphs
  * <pre> and one-item <ul> blocks that are really paragraphs
  * "{{Gap...}}" template typos that mark an inline paragraph break
  * straight quotes and "--" turned into curly quotes and em dashes
Anything it does not recognise is printed as a warning so it can be reviewed.
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

import lxml.html as L

API = "https://hi.wikisource.org/w/api.php"
UA = "esahitya-book-builder/0.1 (public-domain ebook production)"
DIGITS = "०१२३४५६७८९"
INVISIBLE = "\u2060\u200b\ufeff\u200c\u200d"


def fetch_html(title):
    cache = os.environ.get("WS_CACHE")
    cached = os.path.join(cache, urllib.parse.quote(title, safe="") + ".html") if cache else None
    if cached and os.path.exists(cached):
        return open(cached, encoding="utf-8").read()
    html = _fetch_html(title)
    if cached:
        os.makedirs(cache, exist_ok=True)
        open(cached, "w", encoding="utf-8").write(html)
    return html


def _fetch_html(title):
    q = urllib.parse.urlencode(
        {"action": "parse", "page": title, "prop": "text", "disableeditsection": "1",
         "format": "json", "formatversion": "2", "maxlag": "5"})
    for attempt in range(5):
        try:
            req = urllib.request.Request(API + "?" + q, headers={"User-Agent": UA})
            data = json.load(urllib.request.urlopen(req, timeout=60))
            time.sleep(1.5)
            return data["parse"]["text"]
        except Exception as e:  # rate limits and transient errors
            if attempt == 4:
                raise
            time.sleep(20 * (attempt + 1))


def smart_quotes(s):
    # These books mark dialogue with single quotes, and the transcriptions mix in stray double ones.
    s = s.replace("‘", "'").replace("’", "'").replace("“", "'").replace("”", "'").replace('"', "'")
    out = []
    for i, c in enumerate(s):
        prev = s[i - 1] if i else " "
        opening = prev.isspace() or prev in "—(‘“[-"
        if c == "'":
            out.append("‘" if opening else "’")
        elif c == '"':
            out.append("“" if opening else "”")
        else:
            out.append(c)
    return "".join(out)


def clean_text(s):
    for ch in INVISIBLE:
        s = s.replace(ch, "")
    s = re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip()
    s = re.sub(r"\s+([?!।,;])", r"\1", s)            # no space before closing punctuation
    s = re.sub(r"\|$", "।", s)                        # a danda typed as a pipe at the end
    s = re.sub(r"(?<=[\u0900-\u097F])\|(?= )", "।", s)
    s = re.sub(r"-{2,}|–+", "—", s)
    # A single hyphen straight after a speech verb is a dash that was typed with the wrong key.
    s = re.sub(r"(?<![\u0900-\u097F])(कहा|बोला|बोली|बोले|बोलीं|पूछा|पूछी|पूछे)-\+?\s*(?=[‘'A-Za-z\u0900-\u097F])", r"\1—", s)
    s = re.sub(r"(?<=[\u0900-\u097F])- (?=[\u0900-\u097F])", "-", s)  # "थोड़ा- बहुत" -> "थोड़ा-बहुत"
    s = re.sub(r"\s*—\s*", "—", s)
    s = s.replace("—+", "—").replace("-—", "—").replace("—-", "—")
    s = re.sub(r"—{2,}", "—", s)                                  # a trailing dash is a single em dash
    s = re.sub(r"(?<=[?!।])-(?=[\u0900-\u097F])", "—", s)         # "धन्यवाद!-और" -> "धन्यवाद!—और"
    s = re.sub(r"(।)\s+[:;,]+$", r"\1", s)                        # stray punctuation after a final danda
    s = s.replace("छ:", "छः")                                      # the visarga of "छः" (six) typed as a colon
    s = re.sub(r"(?<=[\u0900-\u097F]):(?=[\u0900-\u097F])", ": ", s)
    s = re.sub(r"([,;])(?=[\u0900-\u097F‘“'\"])", r"\1 ", s)  # "सुना,सब" -> "सुना, सब"
    return smart_quotes(s).strip()


# "{{Gap}}" was meant to indent a new paragraph, but it was often mistyped and left inline:
# "{{Gap]", "{{Gap{{", "साँचा:GaP", "<gap>", "GP", and so on. Each one marks a paragraph break.
GAP = re.compile(
    r"(?:\{+\s*[Gg][Aa][Pp]|साँचा:\s*(?:[Gg][Aa][Pp]|GP|Gpa)|<\s*gap\s*>)[\}\]\{\)\(@>/]*")
SCENE_BREAK = re.compile(r"[+×*•·\s]{3,}")


FIXES = json.load(open(os.environ["WS_FIXES"])) if os.environ.get("WS_FIXES") else []


def apply_fixes(t):
    for old, new in FIXES:
        t = t.replace(old, new)
    return t


def split_gaps(text):
    parts = [p for p in GAP.split(text)]
    return [p for p in parts if p.strip()]


def blocks_from_html(html, label, warn):
    root = L.fromstring(html)
    boxes = root.xpath('//div[contains(@style,"max-width:36em")]')
    if not boxes:
        warn(f"{label}: no content box found")
        return []
    box = boxes[0]
    blocks = []
    chapter_no_seen = False
    for el in box:
        cls = el.get("class") or ""
        raw = el.text_content()
        text_only = re.sub(r"[\s" + INVISIBLE + "]", "", raw)
        if not text_only:
            continue                                    # page-break markers and empty wrappers
        if "tiInherit" in cls:
            if re.fullmatch(r"[" + DIGITS + r"0-9]+", text_only):
                if not chapter_no_seen:
                    chapter_no_seen = True              # the chapter number, replaced by our own heading
                continue                                # otherwise a stray printed page number
            warn(f"{label}: centred block kept as paragraph: {text_only[:40]!r}")
            blocks.append({"type": "p", "text": clean_text(raw)})
            continue
        if el.tag in ("p", "pre"):
            for part in split_gaps(raw):
                t = apply_fixes(clean_text(part))
                if SCENE_BREAK.fullmatch(t):
                    blocks.append({"type": "break"})
                elif t:
                    blocks.append({"type": "p", "text": t})
        elif el.tag == "ul":
            for li in el.findall("li"):
                t = clean_text(li.text_content())
                if t:
                    blocks.append({"type": "p", "text": t})
        elif el.tag == "div" and "poem" in cls:
            lines = [clean_text(x) for x in re.split(r"<br\s*/?>|\n", L.tostring(el, encoding="unicode"))]
            lines = [clean_text(L.fromstring("<x>" + x + "</x>").text_content()) for x in lines if x.strip()]
            blocks.append({"type": "verse", "lines": [x for x in lines if x]})
        else:
            warn(f"{label}: unhandled <{el.tag} class={cls!r}>: {text_only[:50]!r}")
    return blocks


def main():
    out, page, *suffixes = sys.argv[1:]
    warnings = []
    chapters = []
    for suf in suffixes:
        title = f"{page}/{suf}"
        chapters.append({"title": title, "blocks": blocks_from_html(fetch_html(title), title, warnings.append)})
    json.dump(chapters, open(out, "w"), ensure_ascii=False, indent=1)
    for w in warnings:
        print("WARN", w)
    print(f"{len(chapters)} chapters, {sum(len(c['blocks']) for c in chapters)} blocks")


if __name__ == "__main__":
    main()
