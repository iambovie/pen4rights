// RSS feed of the 30 newest articles per language: /en/feed.xml, /dv/feed.xml
import type { APIRoute } from 'astro';
import { abs, articlesIn, catLabel, LANGS, T, type Lang } from '../../lib/site';

export const getStaticPaths = () => LANGS.map((lang) => ({ params: { lang } }));

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#x27;');
const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** RFC 822 date in Maldives time (+0500) from a local ISO date-time ("2026-12-01T10:00:00"). */
function rfc822(local: string) {
  const [y, mo, d, h = 0, mi = 0, s = 0] = local.split(/[-T:]/).map(Number);
  const wd = new Date(Date.UTC(y, mo - 1, d)).getUTCDay();
  const p = (n: number) => String(n).padStart(2, '0');
  return `${DAYS[wd]}, ${p(d)} ${MONTHS[mo - 1]} ${y} ${p(h)}:${p(mi)}:${p(s)} +0500`;
}
const nowLocal = () => new Date(Date.now() + 5 * 3600e3).toISOString().slice(0, 19);

export const GET: APIRoute = async ({ params }) => {
  const lang = params.lang as Lang;
  const t = T[lang];
  const items = (await articlesIn(lang)).slice(0, 30).map((a) => {
    const img = a.og ? `<enclosure url="${esc(abs(a.og))}" type="${a.og.endsWith('.jpg') ? 'image/jpeg' : 'image/png'}" length="0"/>` : '';
    return `<item><title>${esc(a.title)}</title><link>${abs(a.path)}</link>
<guid isPermaLink="true">${abs(a.path)}</guid><pubDate>${rfc822(a.date)}</pubDate>
<category>${esc(catLabel(a.cat, lang))}</category><description>${esc(a.excerpt)}</description>${img}</item>`;
  });
  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>
<title>${esc(t.site)}</title><link>${abs(lang + '/')}</link><description>${esc(t.tag)}</description>
<language>${lang}</language><lastBuildDate>${rfc822(nowLocal())}</lastBuildDate>
<atom:link href="${abs(lang + '/feed.xml')}" rel="self" type="application/rss+xml"/>
${items.join('')}
</channel></rss>`;
  return new Response(xml, { headers: { 'Content-Type': 'application/rss+xml; charset=utf-8' } });
};
