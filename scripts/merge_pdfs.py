"""Combine the per-article PDFs (from scripts/pdfs.mjs) into one book per language.

    python scripts/merge_pdfs.py      # -> pdf/Pen-for-Rights-articles-en.pdf, …-dv.pdf

Articles are in date order (oldest first), each with a bookmark "date - title", so the PDF
reader's sidebar works as the table of contents. Needs pypdf (pip install pypdf).
"""
import json
import os
import sys

from pypdf import PdfReader, PdfWriter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF = os.path.join(ROOT, "pdf")
NAMES = {"en": "Pen for Rights - Articles (English)", "dv": "Pen for Rights - Articles (Dhivehi)"}


def file_name(a):
    return f"{a['date'][:10]}-{a['slug'][:80].rstrip('-')}.pdf"  # same as scripts/pdfs.mjs


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    with open(os.path.join(ROOT, "src", "data", "articles.json"), encoding="utf-8") as f:
        articles = json.load(f)
    for lang in ("en", "dv"):
        items = sorted((a for a in articles if a["lang"] == lang), key=lambda a: a["date"])
        w, missing, pages = PdfWriter(), [], 0
        for a in items:
            path = os.path.join(PDF, lang, file_name(a))
            if not os.path.exists(path):
                missing.append(a["path"])
                continue
            w.append(PdfReader(path), outline_item=f"{a['date'][:10]} - {a['title']}")
            pages = len(w.pages)
        if not pages:
            print(f"{lang}: no PDFs found - run `node scripts/pdfs.mjs` first")
            continue
        w.add_metadata({"/Title": NAMES[lang], "/Author": "Pen for Rights"})
        w.page_mode = "/UseOutlines"  # open with the bookmarks panel showing
        try:  # share identical fonts/images across articles (option renamed in pypdf 7)
            w.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
        except TypeError:
            w.compress_identical_objects(remove_identicals=True, remove_orphans=True)
        out = os.path.join(PDF, f"Pen-for-Rights-articles-{lang}.pdf")
        with open(out, "wb") as f:
            w.write(f)
        print(f"{lang}: {len(items) - len(missing)} articles, {pages} pages, "
              f"{os.path.getsize(out) / 1e6:.0f} MB -> {os.path.relpath(out, ROOT)}")
        for m in missing:
            print(f"  missing PDF for {m}")


if __name__ == "__main__":
    main()
