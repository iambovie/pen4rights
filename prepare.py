"""Content preparation for the Pen for Rights site (the Astro templates in src/ render the pages).

Reads the WordPress data in ./data (refreshed by sync.py) and writes:
  src/data/articles.json   cleaned article HTML with linked footnotes, contents list, excerpt, metadata
  src/data/sections.json   About / Advocacy / Research / Standards / Support us / Downloads pages
  src/data/images.json     responsive image variants (WebP 480/960/1600 + 1200px JPEG for social cards)
  public/media, public/img   originals in use and their optimised variants
  public/_redirects, public/_headers, public/assets/legacy.js   old-URL handling

Normally run through npm:  npm run build  (prepare.py -> astro build -> pagefind)  or  npm run dev.
Standard library only; Pillow (optional) makes the image variants.
"""
import html
import json
import math
import os
import re
import shutil
from collections import Counter
from datetime import datetime
from html.parser import HTMLParser

import pairing

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "public")          # static files copied as-is by Astro
SRC_DATA = os.path.join(ROOT, "src", "data")  # JSON read by the Astro content collections
ORIGIN = "https://maldivians4chagos.com"  # the WordPress site's address as it appears in the content
UPLOADS = ORIGIN + "/wp-content/uploads/"
# Where WordPress lives now (sync.py reads from it). If it moves to e.g. https://cms.maldivians4chagos.com
# so the static site can take the main domain, set WP_URL: links to either address are still recognised.
WP_URL = os.environ.get("WP_URL", ORIGIN).rstrip("/")
_ORIGIN_RE = re.compile(r"^https?://(?:www\.)?(?:maldivians4chagos\.com|%s)(?=/|$)"
                        % re.escape(re.sub(r"^https?://(www\.)?", "", WP_URL)), re.I)


def canon(url):
    """Rewrite any known WordPress address (old domain, www., http:, WP_URL) to ORIGIN."""
    return _ORIGIN_RE.sub(ORIGIN, url or "")


try:
    from PIL import Image  # optional
except ImportError:
    Image = None

# --------------------------------------------------------------------------- strings
# Interface text and categories live in src/i18n/ui.json, shared with the Astro templates.
with open(os.path.join(ROOT, "src", "i18n", "ui.json"), encoding="utf-8") as _f:
    UI = json.load(_f)
CATEGORIES = [(c["id"], c["en"], c["dv"], c["wp"], c["long"]) for c in UI["categories"]]
CAT = {c[0]: c for c in CATEGORIES}
WPSLUG_TO_CAT = {c[3]: c[0] for c in CATEGORIES}
T = UI["strings"]
SECTIONS = UI["sections"]

# --------------------------------------------------------------------------- helpers

def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def esc(s):
    return html.escape(s or "", quote=True)


def strip_tags(h):
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", h or "")
    h = re.sub(r"<[^>]+>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(h)).strip()


def write(path, content):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)


USED_MEDIA = set()


def local_media(url):
    """Map an uploads URL to a site-relative media path if we have the file."""
    url = canon(url)
    if not url or not url.startswith(UPLOADS):
        return None
    rel = url[len(UPLOADS):].split("?")[0]
    from urllib.parse import unquote
    rel = unquote(rel)
    if os.path.exists(os.path.join(DATA, "media", rel)):
        USED_MEDIA.add(rel)
        return "media/" + rel
    return None


# --------------------------------------------------------------------------- sanitizer
ALLOWED = {
    "p", "br", "h2", "h3", "h4", "h5", "h6", "em", "strong", "b", "i", "u", "sup", "sub",
    "a", "ul", "ol", "li", "blockquote", "table", "thead", "tbody", "tfoot", "tr", "th", "td",
    "figure", "figcaption", "img", "hr", "pre", "code", "cite", "small", "mark", "s",
}
RENAME = {"h1": "h2"}
DROP_WITH_CONTENT = {"script", "style", "form", "button", "input", "select", "textarea", "svg",
                     "noscript", "iframe", "object", "embed", "template", "nav"}
DROP_CLASSES = ("sharedaddy", "jp-relatedposts", "wp-block-buttons", "pfr-ad", "screen-reader-text")
ATTRS = {"a": ("href", "title"), "img": ("src", "alt"), "th": ("colspan", "rowspan", "scope"),
         "td": ("colspan", "rowspan"), "ol": ("start", "type", "reversed")}
VOID = {"br", "hr", "img"}
DIR_TAGS = {"p", "li", "ol", "ul", "blockquote", "h2", "h3", "h4", "h5", "h6", "td", "th", "figcaption"}


class Sanitizer(HTMLParser):
    def __init__(self, link_fn):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.link_fn = link_fn
        self.drop_tag = None
        self.drop_depth = 0
        self.open = []

    def handle_starttag(self, tag, attrs):
        if self.drop_tag:
            if tag == self.drop_tag:
                self.drop_depth += 1
            return
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag in DROP_WITH_CONTENT or any(c in cls for c in DROP_CLASSES) or a.get("hidden") is not None and tag != "img":
            if tag not in VOID:
                self.drop_tag, self.drop_depth = tag, 1
            return
        tag = RENAME.get(tag, tag)
        if tag not in ALLOWED:
            return
        keep = []
        for k in ATTRS.get(tag, ()):  # allowed attrs
            v = a.get(k)
            if v is None:
                continue
            if k == "href":
                v = self.link_fn(v)
                if not v or v.lower().startswith("javascript:"):
                    continue
            if k == "src":
                v = self.link_fn(v)
                if not v:
                    return
            keep.append(f' {k}="{esc(v)}"')
        if a.get("id") and tag in {"sup", "li", "a", "p", "h2", "h3", "h4", "h5", "h6"}:
            keep.append(f' id="{esc(a["id"])}"')
        if tag in DIR_TAGS:  # keep text direction / language (e.g. English notes inside Dhivehi articles)
            if a.get("dir") in ("ltr", "rtl", "auto"):
                keep.append(f' dir="{a["dir"]}"')
            if a.get("lang") and re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})?", a["lang"]):
                keep.append(f' lang="{a["lang"]}"')
        if tag == "a" and a.get("href", "").startswith("http") and not canon(a["href"]).startswith(ORIGIN):
            keep.append(' target="_blank" rel="noopener"')
        if tag == "img":
            keep.append(' loading="lazy" decoding="async"')
        if "has-text-align-center" in cls and tag in {"p", "h2", "h3", "h4", "h5", "h6"}:
            keep.append(' class="center"')
        if tag == "table":
            self.out.append('<div class="table-wrap">')
        self.out.append(f"<{tag}{''.join(keep)}>")
        if tag not in VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and not self.drop_tag:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.drop_tag:
            if tag == self.drop_tag:
                self.drop_depth -= 1
                if self.drop_depth == 0:
                    self.drop_tag = None
            return
        tag = RENAME.get(tag, tag)
        if tag in ALLOWED and tag not in VOID and tag in self.open:
            while self.open:
                t = self.open.pop()
                self.out.append(f"</{t}>")
                if t == "table":
                    self.out.append("</div>")
                if t == tag:
                    break

    def handle_data(self, data):
        if not self.drop_tag:
            self.out.append(esc(data).replace("&#x27;", "'").replace("&quot;", '"'))

    def result(self):
        while self.open:
            t = self.open.pop()
            self.out.append(f"</{t}>")
            if t == "table":
                self.out.append("</div>")
        h = "".join(self.out)
        h = re.sub(r"<(p|h[2-6]|li|strong|em|b|span)>(\s|&nbsp;|<br>)*</\1>", "", h)
        h = re.sub(r"(<br>\s*){3,}", "<br><br>", h)
        h = re.sub(r"<p>(\s|<br>)+", "<p>", h)
        h = re.sub(r"(\s|<br>)+</p>", "</p>", h)
        return h.strip()


def sanitize(raw, link_fn):
    s = Sanitizer(link_fn)
    s.feed(raw or "")
    s.close()
    return s.result()


# --------------------------------------------------------------------------- load data
posts_rest = load("posts.json")
emb = load("embedded_PFR_WORDPRESS.json")
wpcats = {c["id"]: c["slug"] for c in load("categories.json")}
emb_by_id = {p["id"]: p for lang in ("en", "dv") for p in emb["posts"][lang]}
# Posts deleted from WordPress stay on the site, with a note (sync.py keeps them in data/archived_posts.json).
removed_on = {}
_live_ids = {p["id"] for p in posts_rest}
if os.path.exists(os.path.join(DATA, "archived_posts.json")):
    for _a in load("archived_posts.json"):
        if _a["post"]["id"] in _live_ids:
            continue
        posts_rest.append(_a["post"])
        removed_on[_a["post"]["id"]] = _a["removed"]
        if _a.get("embedded"):
            emb_by_id.setdefault(_a["post"]["id"], _a["embedded"])

articles = []
for p in posts_rest:
    if p.get("status") != "publish":
        continue
    m = re.search(r"^https?://[^/]+/(en|dv)/", p["link"])
    lang = m.group(1) if m else "en"
    e = emb_by_id.get(p["id"], {})
    cat = e.get("category")
    if not cat:
        for cid in p.get("categories", []):
            if wpcats.get(cid) in WPSLUG_TO_CAT:
                cat = WPSLUG_TO_CAT[wpcats[cid]]
                break
    cat = cat or "updates"
    img = e.get("image") or p.get("jetpack_featured_media_url") or ""
    articles.append({
        "id": p["id"], "lang": lang, "slug": p["slug"], "cat": cat,
        "title": html.unescape(strip_tags(p["title"]["rendered"])),
        "date": datetime.fromisoformat(p["date"]), "modified": p["modified"],
        "orig": p["link"], "raw": p["content"]["rendered"],
        "excerpt_raw": p["excerpt"]["rendered"], "image_url": img,
        "author": e.get("author") or "Pen for Rights", "translation_url": e.get("translationUrl") or "",
        "removed": removed_on.get(p["id"]),
    })
articles.sort(key=lambda a: a["date"], reverse=True)

from urllib.parse import unquote


def norm_url(u):
    return unquote(u.split("#")[0].split("?")[0]).rstrip("/").lower()


by_url, by_slug = {}, {}
for a in articles:
    a["slug"] = re.sub(r"[‐-―]", "-", unquote(a["slug"]))
    a["path"] = f"{a['lang']}/{a['slug']}/"
    by_url[norm_url(canon(a["orig"]))] = a["path"]
    if a["lang"] == "en" or a["slug"].lower() not in by_slug:
        by_slug[a["slug"].lower()] = a["path"]
for lang in ("en", "dv"):
    for s in SECTIONS:
        by_url[norm_url(f"{ORIGIN}/{lang}/{s}")] = f"{lang}/{s}/"
    by_url[norm_url(f"{ORIGIN}/{lang}")] = f"{lang}/"
for c in CATEGORIES:  # old category URLs
    for key in (c[0], c[3], "category/" + c[3]):
        by_url[norm_url(f"{ORIGIN}/{key}")] = f"en/category/{c[0]}/"

clash = {a["path"] for a in articles} & {f"{l}/{s}/" for l in ("en", "dv") for s in SECTIONS + ["articles", "search", "category"]}
if clash:
    raise SystemExit(f"slug clash with section pages: {clash}")


def make_link_fn(depth=None):
    pre = "/"  # root-absolute links; the site is served from the root of its domain

    def fn(url):
        url = canon(html.unescape(url or "").strip())
        if not url:
            return None
        if url.startswith("#") or url.startswith("mailto:"):
            return url
        lm = local_media(url)
        if lm:
            return pre + lm
        if url.startswith(ORIGIN):
            base, _, frag = url.partition("#")
            key = norm_url(base)
            if key in by_url:
                keep = ("#" + frag) if frag and not frag.startswith("/") else ""
                return pre + by_url[key] + keep
            last = key.rsplit("/", 1)[-1]
            if last in by_slug:  # pre-migration URLs without /en/
                return pre + by_slug[last]
        if url.startswith("/") and not url.startswith("//"):
            return ORIGIN + url
        return url
    return fn


# --------------------------------------------------------------------------- responsive images
WIDTHS = (480, 960, 1600)
IMG_CACHE = os.path.join(ROOT, ".cache", "img")  # survives cleaning public/ and site/, makes rebuilds fast
IMAGES = {}  # "media/…" -> {"w","h","variants":[(w, "img/…webp")], "og": "img/…jpg"} or None


def image_info(rel_media):
    """Create WebP variants + an OG JPEG for a media image. Returns None when not convertible."""
    if not rel_media or Image is None:
        return None
    if rel_media in IMAGES:
        return IMAGES[rel_media]
    info = None
    src = os.path.join(DATA, rel_media)
    stem = os.path.splitext(rel_media[len("media/"):])[0]
    try:
        with Image.open(src) as im:
            if getattr(im, "is_animated", False):
                raise ValueError("animated")
            w, h = im.size
            rgb = None
            variants = []
            for tw in WIDTHS:
                if tw > w and variants:
                    break
                tw = min(tw, w)
                rel = f"img/{stem}-{tw}.webp"
                cached = os.path.join(IMG_CACHE, rel)
                if not os.path.exists(cached):
                    if rgb is None:
                        rgb = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
                    os.makedirs(os.path.dirname(cached), exist_ok=True)
                    rgb.resize((tw, round(h * tw / w)), Image.LANCZOS).save(cached, "WEBP", quality=80, method=5)
                variants.append((tw, rel))
                if tw == w:
                    break
            og = f"img/{stem}-og.jpg"
            cached = os.path.join(IMG_CACHE, og)
            if not os.path.exists(cached):
                ow = min(1200, w)
                im.convert("RGB").resize((ow, round(h * ow / w)), Image.LANCZOS).save(cached, "JPEG", quality=82, optimize=True, progressive=True)
            info = {"w": w, "h": h, "variants": variants, "og": og}
    except Exception:
        info = None
    IMAGES[rel_media] = info
    return info


def img_tag(rel_media, pre, sizes, alt="", eager=False, extra=""):
    """Responsive <img> for a media file; falls back to the original file."""
    info = image_info(rel_media)
    lazy = 'fetchpriority="high"' if eager else 'loading="lazy"'
    if not info:
        return f'<img src="{pre}{rel_media}" alt="{esc(alt)}" {lazy} decoding="async"{extra}>'
    vs = info["variants"]
    default = next((r for w, r in vs if w >= 960), vs[-1][1])
    srcset = ", ".join(f"{pre}{r} {w}w" for w, r in vs)
    return (f'<img src="{pre}{default}" srcset="{srcset}" sizes="{sizes}" width="{info["w"]}" height="{info["h"]}" '
            f'alt="{esc(alt)}" {lazy} decoding="async"{extra}>')


PROSE_SIZES = "(max-width: 800px) 100vw, 760px"


def responsive_body(body, pre):
    """Swap local media <img> tags inside article HTML for responsive versions."""
    def sub(m):
        alt = html.unescape(m.group(3) or "")
        return img_tag("media/" + m.group(2), pre, PROSE_SIZES, alt)
    return re.sub(r'<img src="((?:\.\./)*|/)media/([^"]+)"(?: alt="([^"]*)")?[^>]*>', sub, body)


# --------------------------------------------------------------------------- footnotes + contents
HEADING_RE = re.compile(r'<h([2-6])((?: [a-z]+="[^"]*")*)>(.*?)</h\1>', re.S)
NOTES_HEAD_RE = re.compile(r"(?i)\b(?:end|foot)?notes\b|ނޯޓ")


def _sub_text(html_part, pattern, repl):
    """Apply a regex substitution to text only (never inside tags)."""
    parts = re.split(r"(<[^>]+>)", html_part)
    return "".join(p if p.startswith("<") else pattern.sub(repl, p) for p in parts)


def link_footnotes(body, lang):
    """Link in-text note markers ([n] or <sup>n</sup>) to their notes and back.
    Returns (body, number_of_linked_notes)."""
    back_label = T[lang]["backToText"]
    defs, notes_start, style = {}, None, None

    # Style A: notes are paragraphs/items starting with "[n]".
    starts = list(re.finditer(r'<(p|li)((?: [a-z]+="[^"]*")*)>(\s*(?:<(?:strong|b|em)>)?\s*)\[(\d{1,3})\]', body))
    first = next((m for m in starts if m.group(4) == "1" and "[1]" in body[:m.start()]), None)
    if first:
        style, notes_start = "brackets", first.start()
        prev = [h for h in HEADING_RE.finditer(body[:first.start()])]
        if prev and first.start() - prev[-1].end() < 40:
            notes_start = prev[-1].start()
        for m in starts:
            if m.start() >= first.start() and m.group(4) not in defs:
                defs[m.group(4)] = m
    else:
        # Style B: a "Notes" heading followed by an ordered list.
        for h in HEADING_RE.finditer(body):
            if NOTES_HEAD_RE.search(strip_tags(h.group(3))):
                ol = re.compile(r'<ol((?: [a-z]+="[^"]*")*)>').search(body, h.end())
                nxt = HEADING_RE.search(body, h.end())
                if ol and (not nxt or ol.start() < nxt.start()) and re.search(r"<sup>\d+</sup>|\[\d{1,3}\]", body[:h.start()]):
                    style, notes_start, ol_match = "sup", h.start(), ol
                    break
    if not style:
        return body, 0

    main, notes = body[:notes_start], body[notes_start:]
    offset = notes_start
    ref_count = Counter()

    def ref(n):
        ref_count[n] += 1
        rid = f"fnref-{n}" if ref_count[n] == 1 else f"fnref-{n}-{ref_count[n]}"
        return f'<sup class="fn-ref"><a href="#fn-{n}" id="{rid}" aria-describedby="fn-{n}">{n}</a></sup>'

    if style == "brackets":
        ids = set(defs)
        main = _sub_text(main, re.compile(r"\[(\d{1,3})\]"), lambda m: ref(m.group(1)) if m.group(1) in ids else m.group(0))
        # Rewrite note openings, last first so offsets stay valid.
        for n, m in sorted(defs.items(), key=lambda kv: -kv[1].start()):
            s, e = m.start() - offset, m.end() - offset
            back = (f'<a class="fn-back" href="#fnref-{n}" aria-label="{esc(back_label)}">[{n}]</a>'
                    if ref_count[n] else f"[{n}]")
            notes = notes[:s] + f'<{m.group(1)} id="fn-{n}" class="fn"{m.group(2)}>{m.group(3)}{back}' + notes[e:]
    else:
        ol_start, ol_end = ol_match.start() - offset, ol_match.end() - offset
        close = notes.find("</ol>", ol_end)
        start_attr = re.search(r' start="(\d+)"', ol_match.group(1))
        num = [int(start_attr.group(1)) if start_attr else 1]
        ids = set()

        def li(m):
            n = str(num[0]); num[0] += 1; ids.add(n)
            return f'<li id="fn-{n}" class="fn"{m.group(1)}>'
        items = re.sub(r'<li((?: [a-z]+="[^"]*")*)>', li, notes[ol_end:close])
        main = re.sub(r"<sup>(\d{1,3})</sup>", lambda m: ref(m.group(1)) if m.group(1) in ids else m.group(0), main)
        main = _sub_text(main, re.compile(r"\s?\[(\d{1,3})\]"),
                         lambda m: ref(m.group(1)) if m.group(1) in ids else m.group(0))

        def add_back(m):
            n = m.group(1)
            if not ref_count[n]:
                return m.group(0)
            return m.group(0).replace("</li>", f' <a class="fn-back" href="#fnref-{n}" aria-label="{esc(back_label)}">↩</a></li>')
        items = re.sub(r'<li id="fn-(\d+)".*?</li>', add_back, items, flags=re.S)
        notes = notes[:ol_end] + items + notes[close:]

    linked = sum(1 for n in ref_count if ref_count[n])
    return main + f'<section class="footnotes">{notes}</section>', linked


def build_toc(body, lang):
    """Give section headings ids and return (body, toc_html). Empty toc for short/flat articles."""
    found = [(int(m.group(1)), strip_tags(m.group(3)), m) for m in HEADING_RE.finditer(body)]
    found = [f for f in found if 0 < len(f[1]) <= 120]
    levels = sorted({f[0] for f in found})
    sel = [f for f in found if f[0] in levels[:2]]
    if len(sel) > 30:
        sel = [f for f in found if f[0] == levels[0]]
    if not 3 <= len(sel) <= 30:
        return body, ""
    top = min(f[0] for f in sel)
    if sum(1 for f in sel if f[0] == top) < 2:  # e.g. only "Notes" is an h2: show a flat list
        top = max(f[0] for f in sel)
    out, last, items, used = [], 0, [], set()
    for k, (lvl, text, m) in enumerate(sel, 1):
        idm = re.search(r' id="([^"]*)"', m.group(2))
        hid = idm.group(1) if idm and idm.group(1) not in used else f"sec-{k}"
        used.add(hid)
        attrs = m.group(2) if idm and idm.group(1) == hid else re.sub(r' id="[^"]*"', "", m.group(2)) + f' id="{hid}"'
        out += [body[last:m.start()], f"<h{lvl}{attrs}>{m.group(3)}</h{lvl}>"]
        last = m.end()
        items.append(f'<li{" class=sub" if lvl > top else ""}><a href="#{hid}">{esc(text)}</a></li>')
    out.append(body[last:])
    label = esc(T[lang]["contents"])
    toc = (f'<nav class="toc" aria-label="{label}" data-pagefind-ignore="all"><details><summary>{label}</summary>'
           f'<ol>{"".join(items)}</ol></details></nav>')
    return "".join(out), toc


# --------------------------------------------------------------------------- excerpts
# Lines that are page furniture rather than content: paper headers, bylines, letterheads,
# contact details, "PDF version" notices, publication/status disclaimers.
_BOILER = re.compile(r"""(?ix)^(
    research\ papers?\s*\| | published\ (at|by)\b | (a\ )?pdf\ version | errata\b
  | (authored\ )?by\b(?!\ the\ time) | authors?\s*: | author\b(?=\s*research|\s*$) | affiliation\b | editorial\ review
  | issued\ (by|on)\b | prepared\ (by|for)\b | website\s*: | e-?mail\s*: | ref\s*: | date\s*: | location\s*:
  | subject\s*: | download\b | 📌 | for\ immediate\ release | press\ statement\s*$
  | (legal|historical|research|outreach|strategic)\b[^.]{0,80}(desk|team|division|circle)\b(?![^.]*\.\s)
  | pen\ for\ rights\s*(,|–|-|$|maldivians) | maldivians\ ?(for|4)\ ?chagos\s*(\(|–|-|$|maldives|a\ civic)
  | (an\ )?indian\ ocean\ decolonisation\ initiative | republic\ of\ maldives?\s*$
  | the\ rt\ hon | dr\ the\ hon | prime\ minister\ of | 10\ downing | london\s | (dear|your\ (excellency|holiness))\b[^.]{0,40}$
  | this\ article\ (is\ published\ as|reflects\ .{0,80}\ as\ of) | advocacy\ publications
  | articles\ published\ under\ the
  | mc-update\s*:?\s*\d+\s*:?\s*$
)""")
# Labels that sometimes start a paragraph: "Editorial Note:", "Abstract", "Synopsis", "1. Introduction" …
_LABEL = re.compile(r"(?i)^(\d+\.\s*)?(editorial|editor['’]s|author['’]s|publication|status)\s+note\s*:?\s*|"
                    r"^(abstract|synopsis|introduction|protest|summary)\s*:?\s+(?=[A-Z“\"‘'])|"
                    r"^mc-update\s*:?\s*\d+\s*:\s*")
# Dhivehi bylines and labels: "ޕެން ފޯ ރައިޓްސް – ދިވެހިރާއްޖެ", "… / އައުޓްރީޗް ކޯޑިނޭޝަން ޑެސްކް:",
# "މުސައްނިފުގެ ނޯޓް:" (author's note), "އިދާރީ ނޯޓު" (editorial note), "ތަޢާރަފު:" (introduction)
_DV_PREFIX = re.compile(r"^(?:\s*(?:"
                        r"[ޕފ]ެން ?ފޯ ?ރައިޓްސް\s*(?:[–/-]\s*ދިވެހިރާއްޖެ|[/–-][^.:]{0,60}?(?::|ޑެސްކ[ްު]|ދިވެހިރާއްޖެ)|:)"
                        r"|[^:]{3,40}?ލިނެޓް\s*:"
                        r"|(?:\S+\s+){0,2}ނޯޓ[ްު]\s*:?|ތަޢާރަފު\s*:?|ފެށުން\s*:?|މާލެ،\s*ދިވެހިރާއްޖެ"
                        r")\s*[:\-–|]?)+")
_DATELINE = re.compile(r"^(\d{1,2}\s+\w+\s+\d{4}|\w+\s+\d{4}|\(.*\))$")
_SUMMARIES = load("summaries.json") if os.path.exists(os.path.join(DATA, "summaries.json")) else {}


def _trim(text, limit=240):
    if len(text) <= limit:
        return text
    cut = text[:limit]
    m = re.search(r"^(.{120,})[.!?؟][”’\"']?\s", cut + " ")  # end on a sentence if one fits
    if m:
        return cut[:m.end()].strip()
    return cut.rsplit(" ", 1)[0].rstrip(",;:–-— ") + "…"


def make_excerpt(a, body):
    """A clean summary for cards, meta descriptions and feeds."""
    over = _SUMMARIES.get(f"{a['lang']}/{a['slug']}") or _SUMMARIES.get(a["slug"])
    if over:
        return over.strip()
    raw = re.sub(r"\s*\[?(…|&hellip;|&#8230;)\]?\s*$", "", strip_tags(a["excerpt_raw"] or ""))
    flat = re.sub(r"\W+", "", a["text"])
    head, tail = re.sub(r"\W+", "", raw[:120]), re.sub(r"\W+", "", raw[-90:-10])
    if head and head not in flat and tail not in flat and not _BOILER.match(raw):
        return _trim(raw)  # hand-written excerpt from WordPress (not just the opening of the body)
    title = strip_tags(a["title"]).casefold()
    h = re.sub(r"(?is)<(h[1-6]|figure|figcaption|table|nav|section class=\"footnotes\").*?</\1>", "\n", body)
    h = re.sub(r"(?is)<br\s*/?>|</?(p|li|blockquote|div|ul|ol|u|tr|td|th)\b[^>]*>", "\n", h)
    # a bold run that opens a line is a label or a dateline ("Author's note:", "Malé, 21 July 2025")
    h = re.sub(r"(?is)(\n\s*)<(b|strong)>(.*?)</\2>", r"\1\3\n", "\n" + h)
    out = []
    for line in h.split("\n"):
        t = strip_tags(line).lstrip("–—-|:· ")
        if not t or t.casefold() == title or t.casefold().startswith(title) and len(t) < len(title) + 40:
            continue
        if _BOILER.match(t) or _DATELINE.match(t):
            continue
        t = _DV_PREFIX.sub("", _LABEL.sub("", t)).strip()
        if not t or _BOILER.match(t):
            continue
        if len(t) < 120 and not re.search(r"[.!?؟][”’\"'»)]?$", t):  # headings, labels, address lines
            continue
        out.append(t)
        if sum(len(x) for x in out) >= 200:
            break
    text = " ".join(out) or a["text"][:260]
    text = re.sub(r"\s+([,.;:!?)\]”،])", r"\1", text)  # spaces left where inline tags were
    text = re.sub(r"([(\[“])\s+", r"\1", text)
    return _trim(text)


# Links to a PDF copy of the article itself ("PDF version (for citation…)", "Download PDF", "Full … Report
# (PDF)") on Google Drive or in the uploads are dropped. Source documents such as "Download the complete
# letter (PDF)" and PDFs cited as references are kept.
_PDF_VERSION_TEXT = re.compile(r"\bPDF\s+version\b|\bDownload\s+PDF\b|\b(?:Report|Edition)\b.*\bPDF\b", re.I | re.S)
_PDF_VERSION_LINK = re.compile(r'<a href="(?:https://drive\.google\.com/[^"]*|/media/[^"]*\.pdf)"[^>]*>(.*?)</a>', re.S)
_PDF_CAPTION = re.compile(r"<em>\s*(?:For citation and formal submission purposes|Prepared for legal, scholarly and "
                          r"diplomatic reference|This structured edition is intended for)[^<]*</em>")


_DROPPED_MEDIA = set()  # uploads only linked by a removed link aren't copied to the site


def drop_pdf_version_links(body):
    def drop(link):
        if not _PDF_VERSION_TEXT.search(strip_tags(link.group(1))):
            return link.group(0)
        href = re.search(r'href="/media/([^"]+)"', link.group(0))
        if href:
            _DROPPED_MEDIA.add(unquote(href.group(1)))
        return ""

    def fix_paragraph(m):
        p = m.group(0)
        new = _PDF_VERSION_LINK.sub(drop, p)
        if new == p:
            return p
        new = _PDF_CAPTION.sub("", new)
        new = re.sub(r"<em>\s*(?:A\s*)?\.?\s*</em>", "", new)          # "<em>A <link>.</em>" leftovers
        new = re.sub(r"[📌📄]\s*(?=<br\s*/?>|</p>)", "", new)            # icon that introduced the link
        new = re.sub(r"(<(?:strong|em)>)(?:\s*<br\s*/?>)+", r"\1", new)  # line breaks left at the start…
        new = re.sub(r"(?:<br\s*/?>\s*)+(</(?:strong|em)>)(?=\s*</p>)", r"\1", new)  # …or at its end
        new = re.sub(r"<(strong|em)>\s*</\1>", "", new)
        new = re.sub(r"(?:\s|<br\s*/?>)+(</p>)$", r"\1", new)
        new = re.sub(r"^(<p[^>]*>)(?:\s|<br\s*/?>)+", r"\1", new)
        return "" if not strip_tags(new) else new
    return re.sub(r"<p\b[^>]*>.*?</p>", fix_paragraph, body, flags=re.S)


# --------------------------------------------------------------------------- process articles
for a in articles:
    body = drop_pdf_version_links(sanitize(a["raw"], make_link_fn()))
    a["body"] = body
    text = strip_tags(body)
    a["text"] = text
    words = len(text.split())
    a["minutes"] = max(1, math.ceil(words / 220))
    a["excerpt"] = make_excerpt(a, body)
    a["img"] = local_media(a["image_url"])
    if not a["img"]:  # fall back to first image in body
        m = re.search(r'<img src="(?:\.\./|/)*(media/[^"]+)"', body)
        a["img"] = m.group(1) if m else None
    a["card_img"] = a["img"]
    a["og"] = (image_info(a["img"]) or {}).get("og") or a["img"]

_known = {f"{a['lang']}/{a['slug']}" for a in articles} | {a["slug"] for a in articles}
for k in _SUMMARIES:
    if not k.startswith("_") and "example-slug" not in k and k not in _known:
        print(f"  summaries.json: no article for {k} - ignored")

for a in articles:  # translation pairs: the original site's links first…
    t = a["translation_url"]
    a["translation"] = by_url.get(norm_url(t)) if t else None
# …then the pairs in data/translations.json (edit that file to add or remove links).
_by_slug = {(a["lang"], a["slug"]): a for a in articles}
_tr_file = os.path.join(DATA, "translations.json")
_tr = load("translations.json") if os.path.exists(_tr_file) else {"pairs": []}
_rejected = {(p["en"], p["dv"]) for p in _tr["pairs"] if p.get("status") == "rejected"}
for pair in _tr["pairs"]:
    if pair.get("status") == "rejected":
        continue
    e, d = _by_slug.get(("en", pair["en"])), _by_slug.get(("dv", pair["dv"]))
    if not (e and d):
        print(f"  translations.json: no article for {pair.get('en')} / {pair.get('dv')} - skipped")
        continue
    e["translation"], d["translation"] = d["path"], e["path"]
# …then new articles: confident matches are linked and saved as "auto", weaker ones suggested.
_unpaired = {lang: {a["slug"]: pairing.features(a["date"], a["body"])
                    for a in articles if a["lang"] == lang and not a["translation"]}
             for lang in ("en", "dv")}
_auto, _suggested = pairing.find_pairs(_unpaired["en"], _unpaired["dv"], _rejected)
for en_slug, dv_slug, s in _auto:
    e, d = _by_slug["en", en_slug], _by_slug["dv", dv_slug]
    e["translation"], d["translation"] = d["path"], e["path"]
    _tr["pairs"].append({"en": en_slug, "dv": dv_slug, "status": "auto", "score": s,
                         "en_title": e["title"], "dv_title": d["title"]})
    print(f"  translations: linked automatically (score {s}): {en_slug} <-> {dv_slug}")
# Older articles were all checked by hand: only suggest pairs involving something newer.
_tr.setdefault("reviewed_until", max(a["date"] for a in articles).isoformat())
_cutoff = datetime.fromisoformat(_tr["reviewed_until"])
_suggested = [(e, d, s) for e, d, s in _suggested
              if max(_by_slug["en", e]["date"], _by_slug["dv", d]["date"]) > _cutoff]
_tr["suggested"] = [{"en": e, "dv": d, "score": s, "en_title": _by_slug["en", e]["title"],
                     "dv_title": _by_slug["dv", d]["title"]} for e, d, s in _suggested]
_new_tr = json.dumps(_tr, ensure_ascii=False, indent=2) + "\n"
with open(_tr_file, encoding="utf-8") as f:
    _tr_changed = f.read() != _new_tr
if _tr_changed:
    with open(_tr_file, "w", encoding="utf-8", newline="\n") as f:
        f.write(_new_tr)
if _suggested:
    print(f"  translations: {len(_suggested)} possible pair(s) to check, under \"suggested\" in data/translations.json")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("### Possible translation pairs to check\n\nMove a correct one into `pairs` in "
                    "`data/translations.json` (status `checked`), or add it with status `rejected`.\n\n"
                    + "".join(f"- {x['en_title']} ↔ {x['dv_title']} (score {x['score']})\n"
                              for x in _tr["suggested"]))

for a in articles:  # final article HTML: linked footnotes, contents list, responsive images
    body, a["notes_linked"] = link_footnotes(a["body"], a["lang"])
    body, a["toc"] = build_toc(body, a["lang"]) if a["minutes"] >= 6 else (body, "")
    opens_with_image = "<img" in a["body"][:600]
    a["hero"] = bool(a["img"] and a["img"] not in a["body"] and not opens_with_image)
    a["html"] = responsive_body(body, "/")

by_lang = {l: [a for a in articles if a["lang"] == l] for l in ("en", "dv")}

ICONS = {"file": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4M9 13h6M9 17h6"/></svg>'}

# --------------------------------------------------------------------------- KEPT
def downloads_html(raw, pre, lang):
    items = re.findall(r'pfr-download-title">(.*?)</h3>.*?pfr-download-date[^>]*>(.*?)</p>.*?<a href="([^"]+)"', raw, re.S)
    lead = re.search(r'<p class="lead[^"]*">(.*?)</p>', raw, re.S)
    link = make_link_fn()
    out = f'<p class="lead">{lead.group(1)}</p>' if lead else ""
    out += '<div class="downloads">' + "".join(
        f'<a class="download" href="{esc(link(u))}" target="_blank" rel="noopener"><span class="dl-icon">{ICONS["file"]}</span>'
        f'<span class="dl-body"><strong>{title}</strong><small>{date}</small></span><span class="dl-go">{esc(T[lang]["openFile"])} ↗</span></a>'
        for title, date, u in items) + "</div>"
    return out


def orig_segment(a):
    """Last path segment of the article's original WordPress URL, as published (percent-encoded)."""
    return a["orig"].rstrip("/").rsplit("/", 1)[-1]


def build_legacy_js():
    emb_path = {a["id"]: a["path"] for a in articles}
    m = {
        "article": {p["slug"]: emb_path[p["id"]] for p in emb["posts"]["en"] if p["id"] in emb_path},
        "dv": [emb_path.get(p["id"], "dv/") for p in emb["posts"]["dv"]],
        "sections": SECTIONS,
        "cats": [c[0] for c in CATEGORIES],
    }
    js = """/* Redirects links from the old single-page site (…/#/route) to the new static pages. */
(function(){var h=location.hash;if(h.indexOf('#/')!==0)return;
var M=%s;
var me=document.currentScript&&document.currentScript.src,base=me?me.replace(/assets\\/legacy\\.js.*$/,''):'/';
var r=decodeURIComponent(h.slice(1)).split('?')[0].replace(/\\/+$/,''),p=r.split('/').filter(Boolean);
var lang=document.documentElement.lang==='dv'||new URLSearchParams(location.search).get('pfr_edition')==='dv'||
(document.documentElement.lang!=='en'&&localStorage.getItem('pfr-language')==='dv')?'dv':'en',t=lang+'/';
if(p[0]==='article'&&p[1])t=M.article[p[1]]||'en/'+p[1]+'/';
else if(p[0]==='dv-post'&&p[1])t=M.dv[+p[1]]||'dv/';
else if(p[0]==='category'&&M.cats.indexOf(p[1])>=0)t=lang+'/category/'+p[1]+'/';
else if(p[0]==='categories'||p[0]==='publications')t=lang+'/articles/';
else if(M.sections.indexOf(p[0])>=0)t=lang+'/'+p[0]+'/';
location.replace(base+t);})();
""" % json.dumps(m, ensure_ascii=False, separators=(",", ":"))
    write("assets/legacy.js", js)


def build_redirects():
    """_redirects (Netlify / Cloudflare Pages) mapping old WordPress URLs to the new site."""
    rules = {}

    def add(old, new):
        old = "/" + old.strip("/")
        if old == "/" or old.rstrip("/") == "/" + new.strip("/"):
            return
        for o in (old, old + "/"):
            rules.setdefault(o, "/" + new)

    for a in [x for x in articles if x["lang"] == "en"] + [x for x in articles if x["lang"] == "dv"]:
        seg = orig_segment(a)
        add(seg, a["path"])                        # pre-migration URLs without /en/
        if seg != a["slug"]:
            add(f"{a['lang']}/{seg}", a["path"])   # slugs normalised by this build
    pages = {"about-pen-for-rights": "about", "maldivians-for-chagos": "advocacy",
             "indian-ocean-decolonisation-initiative": "research", "research-publication-standards": "standards",
             "membership": "membership", "downloads": "downloads"}
    for old, new in pages.items():
        add(old, f"en/{new}/")
        add("dv-" + old, f"dv/{new}/")
    add("advertising", "en/")
    add("dv-advertising", "dv/")
    for old in ("contact", "subscribe", "host-a-talk", "volunteer-form", "citizens-corner", "sign-the-petition"):
        add(old, "en/about/")
    for old in ("news-coverage",):
        add(old, "en/category/campaign/")
    for old in ("shop", "cart", "checkout", "my-account", "donor-dashboard"):
        add(old, "en/membership/")
    for c in CATEGORIES:
        for lang in ("en", "dv"):
            add(f"{lang}/category/{c[3]}", f"{lang}/category/{c[0]}/")
        add(f"category/{c[3]}", f"en/category/{c[0]}/")
        add(c[3], f"en/category/{c[0]}/")
        add(c[0], f"en/category/{c[0]}/")
    add("category/dhivehi-edition", "dv/articles/")
    for f in ("feed", "en/feed", "rss"):
        add(f, "en/feed.xml")
    add("dv/feed", "dv/feed.xml")
    lines = [f"{o} {n} 301" for o, n in rules.items()]
    lines.append("/wp-content/uploads/* /media/:splat 301")
    write("_redirects", "# Old maldivians4chagos.com (WordPress) URLs -> new static site\n" + "\n".join(lines) + "\n")
    write("_headers", "/img/*\n  Cache-Control: public, max-age=31536000, immutable\n"
                      "/assets/fonts/*\n  Cache-Control: public, max-age=31536000, immutable\n"
                      "/media/*\n  Cache-Control: public, max-age=2592000\n")
    build_htaccess(rules)
    return len(lines)


def build_htaccess(rules):
    """The same redirects and cache rules for Apache / LiteSpeed hosting (cPanel), as .htaccess files."""
    from urllib.parse import unquote
    seen, redirects = set(), []
    for old, new in rules.items():
        path = unquote(old).rstrip("/") or "/"
        if path in seen:
            continue
        seen.add(path)
        # anchored, optional trailing slash: "/feed" must not catch "/feedback"
        redirects.append(f'RedirectMatch 301 "^{re.escape(path)}/?$" "{new}"')
    write(".htaccess", f"""# Generated by prepare.py - edit there, not here.
Options -Indexes
DirectoryIndex index.html
ErrorDocument 404 /404.html
AddDefaultCharset utf-8
AddCharset utf-8 .js .css .xml .txt .json
AddType application/wasm .wasm
AddType image/webp .webp

<IfModule mod_rewrite.c>
RewriteEngine On
# Always HTTPS (except certificate checks).
RewriteCond %{{HTTPS}} !=on
RewriteCond %{{REQUEST_URI}} !^/\\.well-known/
RewriteRule ^ https://%{{HTTP_HOST}}%{{REQUEST_URI}} [R=301,L]
# Old WordPress uploads.
RewriteRule ^wp-content/uploads/(.*)$ /media/$1 [R=301,L]
</IfModule>

# Old WordPress addresses -> new pages ({len(redirects)} rules)
{chr(10).join(redirects)}
""")
    cache = {"img": "public, max-age=31536000, immutable", "assets/fonts": "public, max-age=31536000, immutable",
             "media": "public, max-age=2592000"}
    for d, value in cache.items():
        write(f"{d}/.htaccess", f'<IfModule mod_headers.c>\nHeader set Cache-Control "{value}"\n</IfModule>\n')


def build_sections():
    """About, Advocacy, Research, … pages from WordPress (the theme's embedded page data)."""
    out = []
    for lang in ("en", "dv"):
        for s in SECTIONS:
            p = emb["pages"][lang].get("/" + s)
            if not p:
                continue
            raw = p["content"]
            content = downloads_html(raw, "/", lang) if s == "downloads" else responsive_body(sanitize(raw, make_link_fn()), "/")
            out.append({"id": f"{lang}/{s}", "lang": lang, "slug": s, "title": html.unescape(p["title"]),
                        "html": content, "description": strip_tags(content)[:200].rsplit(" ", 1)[0] + "…"})
    return out


def write_json(name, obj):
    os.makedirs(SRC_DATA, exist_ok=True)
    path = os.path.join(SRC_DATA, name)
    new = json.dumps(obj, ensure_ascii=False, indent=1)
    if os.path.exists(path):  # don't touch unchanged files, so `astro dev` doesn't reload needlessly
        with open(path, encoding="utf-8") as f:
            if f.read() == new:
                return
    with open(path, "w", encoding="utf-8") as f:
        f.write(new)


def export_articles():
    keys = ("lang", "slug", "path", "cat", "title", "modified", "orig", "author", "excerpt", "minutes",
            "img", "og", "translation", "hero", "toc", "html", "removed")
    return [{"id": a["path"].rstrip("/"), "order": i, "date": a["date"].isoformat(),
             "searchText": a["text"][:20000], **{k: a[k] for k in keys}} for i, a in enumerate(articles)]


def copy_media():
    """Originals in use (full-resolution downloads, old /wp-content/uploads/ links) and optimised variants."""
    pairs = [(os.path.join(DATA, "media", rel), os.path.join(OUT, "media", rel)) for rel in sorted(USED_MEDIA)]
    for info in IMAGES.values():
        if info:
            pairs += [(os.path.join(IMG_CACHE, rel), os.path.join(OUT, rel))
                      for rel in [r for _, r in info["variants"]] + [info["og"]]]
    copied = 0
    for src, dst in pairs:
        if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(src):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            copied += 1
    # Remove files that are no longer used (public/media and public/img are generated, not in Git).
    keep = {os.path.normcase(os.path.abspath(dst)) for _, dst in pairs}
    for top in ("media", "img"):
        for root, _, files in os.walk(os.path.join(OUT, top)):
            for f in files:
                p = os.path.join(root, f)
                if f != ".htaccess" and os.path.normcase(os.path.abspath(p)) not in keep:
                    os.remove(p)
                    print(f"  removed unused {os.path.relpath(p, OUT)}")
    return copied


def main():
    sections = build_sections()
    write_json("articles.json", export_articles())
    write_json("sections.json", sections)
    write_json("images.json", {k: v for k, v in sorted(IMAGES.items()) if v})
    build_legacy_js()
    n_redirects = build_redirects()
    everything = unquote(json.dumps(sections, ensure_ascii=False) + "".join(a["html"] for a in articles))
    USED_MEDIA.difference_update({rel for rel in _DROPPED_MEDIA if f"/media/{rel}" not in everything})
    copied = copy_media()
    print(f"Prepared {len(articles)} articles ({len(by_lang['en'])} en, {len(by_lang['dv'])} dv), "
          f"{len(sections)} section pages -> src/data/\n"
          f"  images: {sum(1 for v in IMAGES.values() if v)} optimised"
          f"{'' if Image else ' (Pillow not installed: originals used)'}, {len(USED_MEDIA)} originals in use, "
          f"{copied} files copied to public/\n"
          f"  footnotes linked in {sum(1 for a in articles if a['notes_linked'])} articles "
          f"({sum(a['notes_linked'] for a in articles)} notes), "
          f"contents list on {sum(1 for a in articles if a['toc'])} articles\n"
          f"  translations linked: {sum(1 for a in articles if a['lang'] == 'en' and a['translation'])} pairs; "
          f"redirects: {n_redirects} rules")


if __name__ == "__main__":
    main()

