// sitemap.xml with English/Dhivehi alternates (only where a real translation exists for articles).
import type { APIRoute } from 'astro';
import { getCollection } from 'astro:content';
import { abs, allArticles, BUILD_DATE, CATEGORIES, LANGS, other } from '../lib/site';

export const GET: APIRoute = async () => {
  const pages: { path: string; lastmod: string; alts: Record<string, string> | null }[] = [];
  const both = (p: (l: string) => string, l: string) => ({ [l]: p(l), [other(l as 'en')]: p(other(l as 'en')) });
  for (const l of LANGS) {
    for (const p of [(x: string) => `${x}/`, (x: string) => `${x}/articles/`, ...CATEGORIES.map((c) => (x: string) => `${x}/category/${c.id}/`)]) {
      pages.push({ path: p(l), lastmod: BUILD_DATE, alts: both(p, l) });
    }
  }
  for (const { data: s } of await getCollection('sections')) {
    const p = (x: string) => `${x}/${s.slug}/`;
    pages.push({ path: p(s.lang), lastmod: BUILD_DATE, alts: both(p, s.lang) });
  }
  for (const a of await allArticles()) {
    pages.push({ path: a.path, lastmod: a.modified.slice(0, 10), alts: a.translation ? { [a.lang]: a.path, [other(a.lang)]: a.translation } : null });
  }
  pages.sort((x, y) => (x.path < y.path ? -1 : x.path > y.path ? 1 : 0));
  const urls = pages.map(({ path, lastmod, alts }) => {
    const links = alts ? Object.entries(alts).sort().map(([l, p]) => `<xhtml:link rel="alternate" hreflang="${l}" href="${abs(p)}"/>`).join('') : '';
    return `<url><loc>${abs(path)}</loc><lastmod>${lastmod}</lastmod>${links}</url>`;
  });
  return new Response(
    `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n${urls.join('\n')}\n</urlset>\n`,
    { headers: { 'Content-Type': 'application/xml; charset=utf-8' } },
  );
};
