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
  x: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4l16 16M20 4 4 20" stroke-width="2"/></svg>',
  facebook: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 3h-2.5A3.5 3.5 0 0 0 9 6.5V10H6.5v3.5H9V21h3.5v-7.5H15l.5-3.5h-3V7a1 1 0 0 1 1-1H15z"/></svg>',
  whatsapp: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20l1.3-3.9A8 8 0 1 1 8 19z"/><path d="M9 9.5c0 3 2.5 5.5 5.5 5.5l1-1.5-2-1-1 1a4 4 0 0 1-2-2l1-1-1-2z"/></svg>',
  external: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>',
  archive: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v10a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9M10 13h4"/></svg>',
  // categories
  legal: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v16M7 20h10M5 7h14M5 7l-3 6a3 3 0 0 0 6 0zM19 7l-3 6a3 3 0 0 0 6 0z"/></svg>',
  history: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h12M6 21h12M7 3c0 5 5 6 5 9s-5 4-5 9M17 3c0 5-5 6-5 9s5 4 5 9"/></svg>',
  research: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5a2 2 0 0 1 2-2h12v15H6a2 2 0 0 0-2 2z"/><path d="M4 20a2 2 0 0 0 2 1h12v-3M9 7h5M9 10h5"/></svg>',
  advocacy: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 10v4a1 1 0 0 0 1 1h3l6 4V5L7 9H4a1 1 0 0 0-1 1zM17 8a5 5 0 0 1 0 8M8 15l1 5h2"/></svg>',
  statements: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12h5"/></svg>',
  opinion: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M16 3l5 5L9 20H4v-5z"/><path d="M13 6l5 5"/></svg>',
  updates: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9a6 6 0 0 1 12 0c0 6 2 8 2 8H4s2-2 2-8M10 20a2 2 0 0 0 4 0"/></svg>',
  campaign: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 21V4M5 4h11l-2 4 2 4H5"/></svg>',
};
