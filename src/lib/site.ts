import { getCollection, type CollectionEntry } from 'astro:content';
import ui from '../i18n/ui.json';
import images from '../data/images.json';

export type Lang = 'en' | 'dv';
export const LANGS: Lang[] = ['en', 'dv'];
export const T = ui.strings as Record<Lang, Record<string, string>>;
export const CATEGORIES = ui.categories;
export const SECTIONS: string[] = ui.sections;
export const NAV: string[] = ui.nav;
export const LOCALES: Record<Lang, string> = { en: 'en_GB', dv: 'dv_MV' };

export const other = (lang: Lang): Lang => (lang === 'en' ? 'dv' : 'en');
export const catLabel = (id: string, lang: Lang) => {
  const c = CATEGORIES.find((c) => c.id === id)!;
  return lang === 'dv' ? c.dv : c.en;
};

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
  'October', 'November', 'December'];
/** "1 December 2026" (en) or "2026-12-01" (dv). Dates are Maldives local time. */
export function fmtDate(iso: string, lang: Lang) {
  const [y, m, d] = iso.slice(0, 10).split('-');
  return lang === 'dv' ? iso.slice(0, 10) : `${+d} ${MONTHS[+m - 1]} ${y}`;
}

const SITE = String(import.meta.env.SITE).replace(/\/+$/, '');
export const abs = (path: string) => `${SITE}/${path.replace(/^\//, '')}`;

const now = new Date();
const pad = (n: number) => String(n).padStart(2, '0');
export const BUILD_DATE = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
export const VERSION = BUILD_DATE.replaceAll('-', '') + pad(now.getHours()) + pad(now.getMinutes()); // cache-busting
export const YEAR = now.getFullYear();

export type ImageInfo = { w: number; h: number; variants: [number, string][]; og: string };
export const IMAGES = images as unknown as Record<string, ImageInfo>;

export type Article = CollectionEntry<'articles'>['data'];
let _all: Promise<Article[]> | undefined;
/** All articles, newest first. */
export function allArticles() {
  _all ??= getCollection('articles').then((es) => es.map((e) => e.data).sort((a, b) => a.order - b.order));
  return _all;
}
export const articlesIn = async (lang: Lang) => (await allArticles()).filter((a) => a.lang === lang);

export const ICONS: Record<string, string> = {
  search: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
  moon: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>',
  menu: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>',
  arrow: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
  clock: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
  link: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/></svg>',
};
