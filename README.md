# Pen for Rights — static website

A modern, bilingual (English / Dhivehi) static rebuild of maldivians4chagos.com, built with
[Astro](https://astro.build) from WordPress content saved in `data/`.

## Build and preview

Needs Python 3.10+ and Node.js 20+.

```sh
pip install -r requirements.txt   # once: Pillow, for image optimisation
npm install                       # once: Astro, Pagefind
python sync.py                    # pull new/changed posts and uploads from WordPress
npm run dev                       # live preview at http://localhost:4321 (reloads on edits)
npm run build                     # production build into ./site
npm run preview                   # serve ./site locally
```

A fresh clone has no `data/media/` (uploads aren't kept in Git), so run `python sync.py` once
before building; it downloads all of them (~300 MB).

Set the public address before a production build (used for canonical URLs, social cards,
sitemap and feeds; defaults to https://maldivians4chagos.com):

```sh
SITE_URL=https://example.org npm run build
```

## How it fits together

```
WordPress ──sync.py──▶ data/*.json, data/media/
                          │
                    prepare.py   cleans HTML, links footnotes, builds contents lists, excerpts,
                          │      translation pairs, image variants, redirects
                          ▼
     src/data/*.json (content collections)  +  public/ (media, img, _redirects, legacy.js)
                          │
                    astro build  layouts, components, pages, feeds, sitemap
                          ▼
                       site/ ──pagefind──▶ site/pagefind/ (search index)
```

`npm run build` runs all three steps (`prepare.py` → `astro build` → `pagefind`); `npm run dev` runs
`prepare.py` and then the Astro dev server. Run `npm run content` to re-prepare content while the dev
server is running; it picks up the change.

Content processing stays in Python because it is tied to this archive's quirks (WordPress HTML,
footnote layouts, Dhivehi bylines) and already works. Astro owns everything a visitor sees, which
is where new features go:

- **A new page:** add a file under `src/pages/` (e.g. `src/pages/[lang]/contact/index.astro` with
  `getStaticPaths` returning `en` and `dv`) and wrap it in `Base.astro`.
- **Interactive parts** (forms, a membership sign-up, a timeline): add a component. A `<script>`
  in an `.astro` component is bundled automatically. A form needs somewhere to send its data, such
  as Cloudflare Pages Functions, a form service, or WordPress itself.
- **Interface text and categories:** `src/i18n/ui.json`, shared by both sides.
- **Look and behaviour:** `public/assets/style.css` and `public/assets/app.js`.

## Editing content

WordPress stays the editor. Write, edit and publish posts in wp-admin as before: categories, the
featured image, and the Dhivehi/English translation link all carry over. The static site picks
up changes the next time `sync.py` runs, which the GitHub workflow does daily (see Deploying).
To publish straight away, use **Actions → Build and deploy → Run workflow**.

- `sync.py` refreshes `data/posts.json`, `pages.json`, `media.json`, `categories.json`, `tags.json`
  and `embedded_PFR_WORDPRESS.json` (the theme's post metadata, read from the home page), and
  downloads new uploads into `data/media/`. It prints new, updated and removed posts.
  `--dry-run` shows the changes without writing anything.
- It saves nothing unless every request succeeds and WordPress returns at least 80% of the posts
  we already have, so a WordPress outage or error can't empty the site.
- **Deleted posts stay on this site.** When a post disappears from WordPress (deleted, trashed or
  unpublished), `sync.py` moves its last copy, with its category, image, author and translation
  link, into `data/archived_posts.json`. The article keeps its address and gets a note: "This
  article was removed from the original website … on <date>". Its cards are labelled "Archived",
  and "View original" points to the Internet Archive's copy. If the post comes back on WordPress,
  it is taken out of the archive automatically. To take an archived article off this site too,
  delete its entry from `data/archived_posts.json`.
- Section pages (About, Advocacy, Research, …) also come from WordPress.
- Things kept in this repository, not WordPress: translation pairs for articles WordPress doesn't
  link (`data/translations.json`), hand-written summaries (`data/summaries.json`), interface text
  (`src/i18n/ui.json`), and the design (`src/`, `public/assets/`).
- `data/readable/`, `data/index.csv` and the other JSON files are a snapshot from the original
  scrape, kept for reference. The build doesn't use them, and `sync.py` doesn't update them.

**Moving WordPress off the main domain.** To serve the static site at maldivians4chagos.com,
move WordPress to a subdomain (e.g. `cms.maldivians4chagos.com`). Then set `WP_URL` to that address
when running `sync.py` / `npm run build`; in the workflow, set it as a repository variable. Links in
posts to either address are still recognised and mapped to the new pages. Hide the WordPress front
end from search engines (Settings → Reading) so it doesn't compete with the static site.

### Images
Every image gets WebP versions at 480 / 960 / 1600 px (`/img/`), served with `srcset` so
phones download the small one, plus a 1200 px JPEG for social previews. This cuts image weight
on a typical page by ~90%. Conversions are cached in `.cache/img/`, so rebuilds take seconds.
Originals stay in `/media/` for full-resolution downloads and old links. In templates, use
`<Img src="media/…" sizes="…" />` (`src/components/Img.astro`).

### Search (Pagefind)
The build ends by running [Pagefind](https://pagefind.app), which writes a search index to
`site/pagefind/` with a separate index per language. The search page downloads only the fragments
a query needs (a few KB per search), supports category filters (`/en/search/?q=itlos&cat=legal`),
and highlights matches. If the index is missing (e.g. under `npm run dev`), the search page falls
back to the bundled `/en/search/index.js` automatically. Indexed: article text (not menus, share
buttons or the contents list) and the section pages.

### English ↔ Dhivehi translations
`data/translations.json` lists which articles are translations of each other. It drives the
"Read in Dhivehi / English" button, the language switch, and `hreflang` tags. It holds 39 pairs:
4 linked on the original site and 35 confirmed by comparing titles. Three earlier "likely" pairs
were checked against the full text and turned out to be related articles, not translations, so they are marked `"rejected"`. The other 25 Dhivehi articles are Dhivehi-only.

New articles are paired automatically by `prepare.py` (the logic is in `pairing.py`). The English
and Dhivehi versions share almost no words, so it compares what survives translation: publication
date (within 30 days), the numbers in the text, the article's shape (headings, notes, paragraphs,
images) and the links it cites.
- **Clear match** → linked and saved with `"status": "auto"` (and its score). On the existing
  pairs, this found 23 of 39 with no wrong links.
- **Possible match** → listed under `"suggested"`, and in the GitHub workflow run's summary. Only
  articles published after `reviewed_until` are suggested; older ones were all checked by hand.
- To link a pair yourself, add `{"en": "<slug>", "dv": "<slug>", "status": "checked"}` to `pairs`.
- To unlink a wrong pair, set its status to `"rejected"`. Don't delete it, or it may be matched again.

### Excerpts & summaries
The short summary shown on cards, in search results, in RSS, and in the meta/OG description is
built from the article's opening paragraphs. The build skips headings and page furniture:
"Research Paper |" headers, "PDF version…" notices, author, affiliation and "Issued by" lines,
letterheads and addresses, contact details, datelines, editorial/status notes, and the Dhivehi
"ޕެން ފޯ ރައިޓްސް – …" bylines and "ނޯޓު:" labels. It then cuts the text at a sentence end
(max ~240 characters). Excerpts hand-written in WordPress are kept as they are.

To write a summary yourself, add it to `data/summaries.json` as `"en/<slug>": "…"` (or `"dv/<slug>"`).
That summary wins over the automatic one. The build warns about keys that don't match an article.
The rules live in `make_excerpt()` in `prepare.py`.

### Footnotes & contents
- Note markers in the text (`[n]` or superscript numbers) are linked to their notes, which link
  back. Hovering or focusing a marker previews the note; on touch screens the first tap previews
  and the second jumps. Two note layouts are recognised: paragraphs starting with `[n]`, or a
  numbered list under a "Notes" / "Endnotes" heading. Articles using another layout are left as-is.
- Articles of 6+ minutes with at least 3 section headings get a contents list: a sticky sidebar on
  wide screens (current section highlighted) and a collapsible box above the text on smaller ones.

### Article PDFs
`npm run pdfs` (after `npm run build`) prints every article to an A4 PDF with headless Edge or Chrome,
using the site's print styles. Fonts, Dhivehi right-to-left text, images and footnotes come out as
on the site. Each page's footer shows the article's web address and the page number, and links point
to the public site. The PDFs go to `pdf/en/` and `pdf/dv/`, named `<date>-<slug>.pdf`. The script
then combines them into `pdf/Pen-for-Rights-articles-en.pdf` and `…-dv.pdf`, oldest first, with a
bookmark for each article.

Existing PDFs are skipped, so after new posts only the new ones are printed. Use
`node scripts/pdfs.mjs --force` to redo all (e.g. after a design change), or
`--only=en/<slug>` for one. Needs `pypdf` (in `requirements.txt`) to combine them. Set
`BROWSER=/path/to/chrome` if Edge/Chrome isn't found. `pdf/` isn't kept in Git.

### SEO & sharing
Each page has a canonical URL, Open Graph / Twitter card tags, `hreflang` links to its other-language
version (where one exists) and, for articles, `Article` JSON-LD. Also generated: `sitemap.xml`
(with language alternates), `robots.txt`, and RSS feeds at `/en/feed.xml` and `/dv/feed.xml`.

### Old links
- `_redirects` (Netlify / Cloudflare Pages) sends old WordPress URLs to their new pages with
  301s: articles without `/en/`, old page and category addresses, `/feed/`, and
  `/wp-content/uploads/*` → `/media/*`. Other hosts need equivalent rules.
- Old single-page-app links (`/#/article/…`, `/#/dv-post/3`, `/en/#/category/legal`,
  `?pfr_edition=dv`) are handled in the browser by `/assets/legacy.js`, since `#…` never
  reaches the server.
- `_headers` sets long cache lifetimes for images and fonts (Netlify / Cloudflare Pages).

## Layout

| Path | What |
| --- | --- |
| `sync.py` | Pulls posts, pages, metadata and new uploads from WordPress into `data/` |
| `prepare.py` | Content preparation: cleans WordPress HTML, footnotes, contents, excerpts, images, redirects |
| `pairing.py` | Matches new English ↔ Dhivehi translations |
| `src/pages/` | Routes: `[lang]/` home, `articles/`, `category/[cat]/`, `[page]/` (articles and section pages), `search/`, feeds, sitemap, 404 |
| `src/layouts/Base.astro` | Page shell: head/SEO, header, footer |
| `src/components/` | `Card`, `Img`, `ArticleView`, `SectionView`, `FilterBar`, `SectionHead` |
| `src/lib/site.ts` | Shared helpers: strings, categories, dates, article queries |
| `src/i18n/ui.json` | Interface text (English / Dhivehi) and categories |
| `src/content.config.ts` | Content collections (`articles`, `sections`) read from `src/data/` |
| `public/assets/` | `style.css` (light/dark, RTL), `app.js` (filters, search, footnotes, share), logo, fonts |
| `data/` | Source data: WordPress JSON, translation pairs, summaries, `media/` (uploads, not in Git) |
| `.github/workflows/deploy.yml` | Daily sync → build → deploy to the hosting over SSH |
| `scripts/deploy.py` | Uploads changed files of `site/` over SSH |
| `site/` | Build output (not in Git); generated files in `src/data/` and `public/` aren't either |

## Pages (per language: `en/`, `dv/`)

Home · All articles (with category filters) · 8 category pages · each article · About · Advocacy ·
Research · Editorial Standards · Support us · Downloads · Search (client-side, full text).

## Deploying

### To cPanel hosting over SSH (current: https://pen4rights.bovie.live)

```sh
npm run deploy                      # build for the deploy address, then upload changed files
python scripts/deploy.py --dry-run  # show what would be uploaded / deleted
python scripts/deploy.py --full     # re-upload everything
```

Settings are in `deploy.json`, which isn't in Git: host, port (21098 on Namecheap), user, the domain's
document root, the SSH key (`~/.ssh/maldivians4chagos_namecheap`) and `site_url`. The same can be
given as `DEPLOY_HOST`, `DEPLOY_PORT`, `DEPLOY_USER`, `DEPLOY_PATH`, `DEPLOY_KEY` environment variables.

- Only new and changed files are sent: one tar stream over SSH, with no rsync needed. The first
  upload is ~260 MB; after that it's usually a few MB.
- The server keeps `.deploy-manifest.json` (the files this script uploaded, with checksums).
  Deletes only ever remove files listed there, so `.well-known`, `cgi-bin` and anything else in the
  folder are left alone.
- `.htaccess` (written by `prepare.py`) does for Apache/LiteSpeed what `_redirects`/`_headers` do on
  Cloudflare/Netlify: HTTPS redirect, the old WordPress URL redirects, the 404 page, UTF-8, and cache
  lifetimes (in `img/`, `media/` and `assets/fonts/`).
- HTTPS: a Let's Encrypt certificate issued with the account's `acme.sh` and installed via
  cPanel (`--deploy-hook cpanel_uapi`). The existing acme.sh cron job renews it automatically.

### Automatic deploys (GitHub workflow)

`.github/workflows/deploy.yml` runs on every push to `main`, daily at 06:00 Maldives time, and from
the "Run workflow" button. Each run does the following:

1. Restores `data/media/` and the image cache from the Actions cache.
2. Runs `sync.py`. A scheduled run stops here if nothing changed in WordPress.
3. Runs `npm run build` and `astro check` (type-checks the templates).
4. Uploads the changed files to the hosting with `scripts/deploy.py`, the same script as above.
5. Commits the refreshed `data/*.json`, so the repository keeps a history of every content change.

If a step fails (WordPress down, build or type error, SSH refused), nothing is deployed, the live
site stays as it was, and GitHub emails the repository owner.

**One-time setup.** In the GitHub repo, go to **Settings → Secrets and variables → Actions** and add
these repository secrets:

| Secret | Value |
|---|---|
| `DEPLOY_SSH_KEY` | The whole private key file `~/.ssh/pen4rights_github_actions` (a key used only by GitHub, authorized on the server) |
| `DEPLOY_HOST` | `63.250.38.158` |
| `DEPLOY_USER` | the cPanel user |
| `DEPLOY_PATH` | the domain's document root, e.g. `/home/<user>/pen4rights.bovie.live` |

Optional variables: `DEPLOY_PORT` (default `21098`), `SITE_URL` (default
`https://pen4rights.bovie.live`) and `WP_URL`. Without the secrets, the workflow still syncs and
builds (useful as a check) but skips the upload.

- The server's SSH host key is pinned in the workflow, so the upload refuses to run if the server
  answering isn't the expected one. If the host ever changes its key, update the line in the
  "Set up SSH key" step (`ssh-keyscan -p 21098 -t ed25519 <host>`).
- To revoke GitHub's access, delete the `pen4rights-github-actions` key in cPanel (**SSH Access →
  Manage SSH Keys**) or from `~/.ssh/authorized_keys`. Your own key is separate.
- The first run downloads all uploads and converts every image (about 10 minutes); later runs
  take 2–3 minutes.

**Cloudflare Pages / Netlify instead:** `site/` already contains `_redirects` and `_headers` in their
formats, so it can be deployed as is (`npx wrangler pages deploy site` or
`npx netlify-cli deploy --dir=site --prod`).

**Any other host:** upload `site/` and recreate the redirect rules. Links are root-absolute
(`/en/…`), so the site must be served at the root of its domain.

## Notes

- Dhivehi interface strings come from the original site where they existed; the ones added for
  this rebuild are listed under `_review` in `src/i18n/ui.json` and should be checked by a
  Dhivehi editor.
- The Advertising page and the membership payment controls were left out: they were
  non-functional drafts on the original site.
- Each article links to its original URL ("View original").
- Dhivehi font: **MV Utheemu** (Regular + Bold) from thaanafontgallery.com/font/mv-utheemu/,
  listed there as free for personal & commercial use. Files are in `public/assets/fonts/`; it is
  applied only to Thaana characters, so Latin text and digits on Dhivehi pages stay in Inter.
