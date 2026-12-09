"""Pull the latest content from WordPress into ./data, then `npm run build` publishes it.

WordPress stays the editor: write and publish posts there as usual. This script refreshes the
JSON that prepare.py reads and downloads any new uploads (images, PDFs) into data/media.

    python sync.py              # refresh data/ from WordPress
    python sync.py --dry-run    # show what changed, write nothing

    WP_URL=https://cms.example.org python sync.py   # if WordPress moves to another address

Safe to run on a schedule: nothing in data/ is replaced unless every request succeeds and the
post count looks sane, so a WordPress outage can't wipe the site. Standard library only.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
MEDIA = os.path.join(DATA, "media")
WP_URL = os.environ.get("WP_URL", "https://maldivians4chagos.com").rstrip("/")
API = WP_URL + "/wp-json/wp/v2/"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; static-site-sync)", "Accept": "application/json"}
COLLECTIONS = ["posts", "pages", "media", "categories", "tags"]  # -> data/<name>.json
UPLOADS_RE = re.compile(r"https?://(?:www\.)?[^\s\"'<>()]+?/wp-content/uploads/[^\s\"'<>()?#\\]+", re.I)
KNOWN_HOSTS = {"maldivians4chagos.com", "www.maldivians4chagos.com",
               urllib.parse.urlparse(WP_URL).netloc.lower()}
MIN_RATIO = 0.8  # refuse to save if WordPress suddenly returns far fewer posts than we have
ARCHIVE = "archived_posts.json"  # posts deleted (or unpublished) on WordPress, kept on the site with a note


def fetch(url, raw=False, tries=4):
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=HEADERS if not raw else {"User-Agent": HEADERS["User-Agent"]})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read(), r.headers
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt < tries - 1:
                time.sleep(3 * (attempt + 1))
                continue
            raise


def collection(name):
    items, page = [], 1
    while True:
        body, h = fetch(f"{API}{name}?per_page=100&page={page}&context=view")
        batch = json.loads(body)
        if not isinstance(batch, list):
            raise RuntimeError(f"{name}: unexpected response")
        for it in batch:
            it.pop("jetpack-related-posts", None)  # random on every request; not used by the build
        items += batch
        if page >= int(h.get("X-WP-TotalPages") or 1):
            return items
        page += 1


def embedded():
    """The theme embeds post metadata (category, image, author, translation link) in the home page."""
    body, _ = fetch(WP_URL + "/", raw=True)
    s = body.decode("utf-8", "replace")
    i = s.find("window.PFR_WORDPRESS=")
    if i < 0:
        raise RuntimeError("home page no longer contains window.PFR_WORDPRESS")
    obj, _ = json.JSONDecoder().raw_decode(s[i + len("window.PFR_WORDPRESS="):])
    if not all(k in obj for k in ("posts", "pages")):
        raise RuntimeError("window.PFR_WORDPRESS is missing posts/pages")
    return obj


def media_dest(url):
    path = urllib.parse.unquote(urllib.parse.urlparse(url).path)
    rel = path.split("/wp-content/uploads/", 1)[-1].lstrip("/")
    dest = os.path.normpath(os.path.join(MEDIA, rel))
    return dest if dest.startswith(os.path.normpath(MEDIA) + os.sep) else None


def upload_urls(new, archived=()):
    urls = {m["source_url"] for m in new["media"] if m.get("source_url")}
    blob = json.dumps([new["posts"], new["pages"], new["embedded"], list(archived)], ensure_ascii=False).replace("\\/", "/")
    urls |= set(UPLOADS_RE.findall(blob))
    return sorted(u for u in urls if urllib.parse.urlparse(u).netloc.lower() in KNOWN_HOSTS)


def old(name):
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save(name, obj):
    p = os.path.join(DATA, name)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    dry = "--dry-run" in sys.argv
    print(f"Syncing from {WP_URL}")
    new = {}
    for name in COLLECTIONS:
        new[name] = collection(name)
        print(f"  {name}: {len(new[name])}")
    new["embedded"] = embedded()

    # --- sanity checks before touching anything
    before = old("posts.json") or []
    published = [p for p in new["posts"] if p.get("status") == "publish"]
    if before and len(published) < MIN_RATIO * len(before):
        sys.exit(f"Refusing to save: WordPress returned {len(published)} posts, we have {len(before)}. "
                 "Check the site, then run again (or delete data/posts.json to force).")
    if not published:
        sys.exit("Refusing to save: no published posts returned.")

    # --- report what changed
    prev = {p["id"]: p for p in before}
    cur = {p["id"]: p for p in published}
    added = [cur[i] for i in cur if i not in prev]
    updated = [cur[i] for i in cur if i in prev and cur[i]["modified"] != prev[i]["modified"]]
    removed = [prev[i] for i in prev if i not in cur]
    title = lambda p: re.sub(r"<[^>]+>", "", p["title"]["rendered"])[:90]
    for label, group in (("new", added), ("updated", updated), ("removed", removed)):
        for p in group:
            print(f"  {label:8} {p['date'][:10]}  {title(p)}")

    # --- posts removed from WordPress stay on the site as archived copies (data/archived_posts.json),
    # with the theme data (category, image, author, translation link) they had when last seen.
    archive = old(ARCHIVE) or []
    restored = [a for a in archive if a["post"]["id"] in cur]
    archive = [a for a in archive if a["post"]["id"] not in cur]
    old_emb = old("embedded_PFR_WORDPRESS.json") or {"posts": {}}
    emb_by_id = {e["id"]: e for lang in ("en", "dv") for e in old_emb.get("posts", {}).get(lang, [])}
    today = time.strftime("%Y-%m-%d")
    for p in removed:
        archive.append({"removed": today, "post": p, "embedded": emb_by_id.get(p["id"])})
    for a in restored:
        print(f"  restored {a['post']['date'][:10]}  {title(a['post'])} (back on WordPress)")
    if removed:
        print(f"  {len(removed)} removed post(s) kept on the site as archived copies ({ARCHIVE})")

    # --- new uploads
    todo = []
    for u in upload_urls(new, archive):
        d = media_dest(u)
        if d and not (os.path.exists(d) and os.path.getsize(d) > 0):
            todo.append((u, d))
    print(f"  uploads: {len(todo)} to download")

    def stable(obj):  # ignore per-request noise (share-button nonces, related posts) when comparing
        if isinstance(obj, list):
            obj = [{k: v for k, v in it.items() if k != "jetpack-related-posts"} if isinstance(it, dict) else it
                   for it in obj]
        return re.sub(r'nonce=\\"[0-9a-f]+\\"', "", json.dumps(obj, ensure_ascii=False, sort_keys=True))
    changed = bool(added or updated or removed or restored or todo)
    # pages.json is saved for reference but not compared: prepare.py doesn't read it, and a news-feed
    # widget on one page changes it constantly. (Section pages come from the embedded data.)
    for name, file in [(n, f"{n}.json") for n in COLLECTIONS if n != "pages"] + [("embedded", "embedded_PFR_WORDPRESS.json")]:
        if stable(new[name]) != stable(old(file)):
            print(f"  changed: {file}")
            changed = True

    if dry:
        print("Dry run: nothing written." + (" Changes found." if changed else " No changes."))
        return

    failed = []
    for u, d in todo:
        try:
            body, _ = fetch(u, raw=True)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            with open(d + ".part", "wb") as f:
                f.write(body)
            os.replace(d + ".part", d)
        except Exception as e:  # a missing upload shouldn't block new posts; the build links it remotely
            failed.append((u, e))
        time.sleep(0.3)

    for name in COLLECTIONS:
        save(f"{name}.json", new[name])
    save("embedded_PFR_WORDPRESS.json", new["embedded"])
    if removed or restored:
        save(ARCHIVE, archive)

    print(f"Done: {len(added)} new, {len(updated)} updated, {len(removed)} removed (archived), "
          f"{len(restored)} restored posts; "
          f"{len(todo) - len(failed)} uploads downloaded" + (f", {len(failed)} failed" if failed else ""))
    for u, e in failed:
        print(f"  FAILED {u}: {e}")
    if added:
        print("  New articles that may be translations of each other can be paired in data/translations.json.")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"changed={'true' if changed else 'false'}\n")


if __name__ == "__main__":
    main()
