// Print every article of the built site (./site) to PDF with headless Edge/Chrome.
//
//   npm run pdfs                 # build first (npm run build), then: PDFs + combined books
//   node scripts/pdfs.mjs        # PDFs only, skipping ones that already exist
//   node scripts/pdfs.mjs --force            # redo all
//   node scripts/pdfs.mjs --only=en/some-slug # just one (repeatable)
//
// Output: pdf/en/<date>-<slug>.pdf, pdf/dv/<date>-<slug>.pdf (then scripts/merge_pdfs.py makes the books).
// Each PDF holds just the headline, lead image and article text (no header/footer, byline or page numbers).
// Links point to the public site (SITE_URL), not localhost.
// Browser: Edge or Chrome is found automatically; set BROWSER=/path/to/chrome to choose.
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync, mkdtempSync, rmSync } from 'node:fs';
import { extname, join, resolve } from 'node:path';
import { tmpdir } from 'node:os';

const ROOT = resolve(import.meta.dirname, '..');
const SITE_DIR = join(ROOT, 'site');
const OUT = join(ROOT, 'pdf');
const SITE_URL = (process.env.SITE_URL || 'https://pen4rights.bovie.live').replace(/\/+$/, '');
const args = process.argv.slice(2);
const force = args.includes('--force');
const only = args.filter((a) => a.startsWith('--only=')).map((a) => a.slice(7).replace(/^\/|\/$/g, ''));

if (!existsSync(join(SITE_DIR, 'index.html'))) {
  console.error('No built site in ./site - run `npm run build` first.');
  process.exit(1);
}
const articles = JSON.parse(readFileSync(join(ROOT, 'src', 'data', 'articles.json'), 'utf8'))
  .filter((a) => !only.length || only.includes(a.path.replace(/\/$/, '')));

// ---------------------------------------------------------------- tiny static server for ./site
const TYPES = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.png': 'image/png',
  '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.gif': 'image/gif', '.svg': 'image/svg+xml',
  '.ttf': 'font/ttf', '.woff2': 'font/woff2', '.json': 'application/json', '.pdf': 'application/pdf' };
const server = createServer((req, res) => {
  let p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  let f = join(SITE_DIR, p);
  if (!f.startsWith(SITE_DIR)) return res.writeHead(403).end();
  if (existsSync(f) && statSync(f).isDirectory()) f = join(f, 'index.html');
  if (!existsSync(f)) return res.writeHead(404).end();
  res.writeHead(200, { 'Content-Type': TYPES[extname(f).toLowerCase()] || 'application/octet-stream' });
  res.end(readFileSync(f));
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const BASE = `http://127.0.0.1:${server.address().port}`;

// ---------------------------------------------------------------- browser over the DevTools protocol
const candidates = [process.env.BROWSER,
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Google/Chrome/Application/chrome.exe', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge', '/usr/bin/google-chrome', '/usr/bin/chromium',
  '/usr/bin/chromium-browser', '/usr/bin/microsoft-edge'].filter(Boolean);
const browserPath = candidates.find((p) => existsSync(p));
if (!browserPath) {
  console.error('No Edge/Chrome found. Set BROWSER=/path/to/chrome');
  process.exit(1);
}
const profile = mkdtempSync(join(tmpdir(), 'pfr-pdf-'));
const port = 9300 + Math.floor(Math.random() * 500);
const proc = spawn(browserPath, ['--headless=new', '--disable-gpu', '--hide-scrollbars', `--remote-debugging-port=${port}`,
  `--user-data-dir=${profile}`, 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let targets;
for (let i = 0; i < 100 && !targets; i++) {
  try { targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); } catch { await sleep(200); }
}
const ws = new WebSocket(targets.find((t) => t.type === 'page').webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let seq = 0;
const pending = new Map();
ws.addEventListener('message', (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
});
const send = (method, params = {}) => new Promise((r) => { const i = ++seq; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const evalJs = async (expression) => (await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })).result?.result?.value;
await send('Page.enable');
await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'light' }] });

const fileName = (a) => `${a.date.slice(0, 10)}-${a.slug.slice(0, 80).replace(/-+$/, '')}.pdf`;

// Only the headline, the lead image and the article text: no category chip, byline (author, date, reading
// time, translation button), share bar, navigation or related articles. The site's own print stylesheet
// (used when a reader prints a page) is left as it is.
const PDF_CSS = `@media print{.article-head .chip,.article-head .byline{display:none!important}
.article-head h1{margin-bottom:1rem}}`;

// Make the page print-ready: light theme, all images loaded, fonts ready, links pointing at the live site.
const PREP = `(async () => {
  document.documentElement.dataset.theme = 'light';
  document.head.append(Object.assign(document.createElement('style'), { textContent: ${JSON.stringify(PDF_CSS)} }));
  for (const a of document.querySelectorAll('a[href]')) {
    const h = a.getAttribute('href');
    if (!h.startsWith('#') && a.href.startsWith(location.origin)) a.href = ${JSON.stringify(SITE_URL)} + a.href.slice(location.origin.length);
  }
  const imgs = [...document.images];
  imgs.forEach((i) => { i.loading = 'eager'; });
  await Promise.all(imgs.map((i) => i.complete ? 0 : new Promise((r) => { i.onload = i.onerror = r; setTimeout(r, 20000); })));
  await document.fonts.ready;
  return imgs.filter((i) => !i.naturalWidth).length;
})()`;

let done = 0, skipped = 0;
const failed = [];
const t0 = Date.now();
for (const a of articles) {
  const dir = join(OUT, a.lang);
  const out = join(dir, fileName(a));
  if (!force && existsSync(out)) { skipped++; continue; }
  mkdirSync(dir, { recursive: true });
  try {
    await send('Page.navigate', { url: `${BASE}/${a.path}` });
    for (let i = 0; i < 300; i++) {
      await sleep(100);
      if ((await evalJs('document.readyState')) === 'complete' && (await evalJs('!!document.querySelector(".article")'))) break;
    }
    const broken = await evalJs(PREP);
    const res = await send('Page.printToPDF', {
      printBackground: true, paperWidth: 8.27, paperHeight: 11.69, // A4
      marginTop: 0.6, marginBottom: 0.6, marginLeft: 0.6, marginRight: 0.6,
      displayHeaderFooter: false, // no URL or page numbers
    });
    if (!res.result?.data) throw new Error(res.error?.message || 'no PDF data');
    writeFileSync(out, Buffer.from(res.result.data, 'base64'));
    done++;
    if (broken) console.log(`  note: ${broken} image(s) failed to load in ${a.path}`);
    if (done % 10 === 0) console.log(`  ${done + skipped}/${articles.length} (${Math.round((Date.now() - t0) / 1000)}s)`);
  } catch (e) {
    failed.push(`${a.path}: ${e.message}`);
  }
}
ws.close();
proc.kill();
server.close();
try { rmSync(profile, { recursive: true, force: true }); } catch {}
console.log(`PDFs: ${done} written, ${skipped} already there${failed.length ? `, ${failed.length} FAILED` : ''} -> pdf/ (${Math.round((Date.now() - t0) / 1000)}s)`);
failed.forEach((f) => console.log('  FAILED ' + f));
process.exit(failed.length ? 1 : 0);
