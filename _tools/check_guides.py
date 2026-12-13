#!/usr/bin/env python3
"""QA for the built guides.   python3 _tools/check_guides.py   (run after build_pages.py)

Checks every guide page and the guides block of each home page for: em or en dashes in the
copy, the words Pro or Premium and any price in a guide article, competitor app names, JSON-LD
that parses and carries Article, HowTo, FAQPage and BreadcrumbList on a guide (CollectionPage
on an index) with the plain App Store URL only, title and description lengths, campaign codes
(unique per page, at most 40 characters), internal links that resolve, reciprocal hreflang, and
no <header> or <footer> inside the article. validate.py covers the rest of the site rules."""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
pages = sorted(p for p in ROOT.rglob("index.html") if "guides" in p.relative_to(ROOT).parts and "_tools" not in p.parts)
homes = [ROOT / "index.html", ROOT / "ro" / "index.html"]
COMPETITORS = r"\b(Strava|Nike Run Club|Runkeeper|MapMyRun|Map My Run|Pacer|StepsApp|Stepz|Google Fit|Samsung Health|Fitbit|Garmin|Komoot|Adidas Running|Runtastic|Pedometer\+\+|Zepp|Huawei Health|Xiaomi)\b"
errors = []
cts = {}
hreflang = {}


def err(p, msg):
    errors.append(f"{p.relative_to(ROOT)}: {msg}")


def text_of(markup):
    markup = re.sub(r"<script.*?</script>", " ", markup, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def resolve(href):
    path = href.split("#")[0].split("?")[0]
    if not path:
        return True
    f = ROOT / path.lstrip("/")
    return (f / "index.html").exists() if path.endswith("/") else f.exists()


for p in pages + homes:
    doc = p.read_text()
    is_guide = p in pages
    if is_guide:
        copy = text_of(doc[doc.index("<body"):])
    else:
        m = re.search(r"<!-- build:guides-teaser -->(.*?)<!-- /build:guides-teaser -->", doc, re.S)
        if not m or "guide-card" not in m.group(1):
            err(p, "no guides block")
            continue
        copy = text_of(m.group(1))
    for ch, name in (("—", "em dash"), ("–", "en dash")):
        if ch in doc:
            err(p, f"{name} in the page")
    if re.search(COMPETITORS, copy, re.I):
        err(p, f"competitor name {re.search(COMPETITORS, copy, re.I).group(0)!r}")
    if is_guide:
        art = doc[doc.index("<article"):doc.index("</article>")]
        art_text = text_of(art)
        for w in re.findall(r"\b(Pro|Premium|PRO|Prémium)\b", art_text):
            err(p, f"word {w!r} in guide copy")
        if re.search(r"[$€£¥]\s?\d|\d\s?(lei|RON|EUR|USD)\b|\d+[.,]\d\d\s?[$€£]", art_text):
            err(p, "price in guide copy")
        if re.search(r"<(header|footer)\b", art):
            err(p, "<header>/<footer> inside the article")
        kind = "index" if p.parent.name == "guides" else "guide"
        for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', doc, re.S):
            try:
                g = json.loads(m.group(1))
                types = [n["@type"] for n in g["@graph"]]
                need = {"BreadcrumbList"} | ({"CollectionPage"} if kind == "index" else {"Article", "HowTo", "FAQPage"})
                if not need <= set(types):
                    err(p, f"JSON-LD missing {need - set(types)}")
                if "ct=" in m.group(1):
                    err(p, "campaign code in JSON-LD")
                faq = [n for n in g["@graph"] if n["@type"] == "FAQPage"]
                if faq and len(faq[0]["mainEntity"]) != art.count('<details class="qa-item">'):
                    err(p, "FAQPage and visible FAQ differ")
            except Exception as e:
                err(p, f"JSON-LD does not parse: {e}")
        t = html.unescape(re.search(r"<title>(.*?)</title>", doc).group(1))
        d = html.unescape(re.search(r'<meta name="description" content="([^"]*)"', doc).group(1))
        lang = re.search(r'<html lang="([^"]+)"', doc).group(1)
        if len(t) > 60:
            err(p, f"title {len(t)} chars")
        if not 100 <= len(d) <= 154:
            err(p, f"description {len(d)} chars")
        canon = re.search(r'<link rel="canonical" href="([^"]+)"', doc).group(1)
        hreflang[canon] = dict(re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"', doc))
        if hreflang[canon] and hreflang[canon].get(lang) != canon:
            err(p, "hreflang does not list itself")
    page_cts = set(re.findall(r"[?&](?:amp;)?ct=([^&\"]+)", doc))
    for ct in page_cts:
        if len(ct) > 40:
            err(p, f"ct too long: {ct}")
        if ct in cts:
            err(p, f"ct {ct} also on {cts[ct].relative_to(ROOT)}")
        cts[ct] = p
    for href in re.findall(r'href="(/[^"]*)"', doc):
        if not resolve(href):
            err(p, f"broken link {href}")

for canon, alts in hreflang.items():
    for lang, url in alts.items():
        if lang == "x-default":
            continue
        back = hreflang.get(url)
        if back is None:
            err(ROOT / "guides", f"{canon}: alternate {url} not built")
        elif back != alts:
            err(ROOT / "guides", f"{canon}: hreflang set differs on {url}")

print(f"pages: {len(pages)} guide pages + {len(homes)} homes, ct tokens: {len(cts)}")
print("\n".join(errors) if errors else "errors: 0")
sys.exit(1 if errors else 0)
