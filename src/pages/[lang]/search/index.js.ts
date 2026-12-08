// Fallback search index (window.SEARCH_INDEX), used by app.js only when Pagefind isn't available.
import type { APIRoute } from 'astro';
import { articlesIn, catLabel, fmtDate, LANGS, type Lang } from '../../../lib/site';

export const getStaticPaths = () => LANGS.map((lang) => ({ params: { lang } }));

export const GET: APIRoute = async ({ params }) => {
  const lang = params.lang as Lang;
  const idx = (await articlesIn(lang)).map((a) => ({
    t: a.title, u: a.path, c: catLabel(a.cat, lang), k: a.cat, d: fmtDate(a.date, lang), e: a.excerpt, x: a.searchText,
  }));
  return new Response(`window.SEARCH_INDEX=${JSON.stringify(idx)};`, {
    headers: { 'Content-Type': 'text/javascript; charset=utf-8' },
  });
};
