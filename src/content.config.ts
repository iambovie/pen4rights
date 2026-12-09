// Content collections. The JSON files are written by prepare.py from the WordPress data in data/.
import { defineCollection } from 'astro:content';
import { file } from 'astro/loaders';
import { z } from 'astro/zod';

const lang = z.enum(['en', 'dv']);

const articles = defineCollection({
  loader: file('src/data/articles.json'),
  schema: z.object({
    order: z.number(), // newest first
    lang,
    slug: z.string(),
    path: z.string(), // "en/<slug>/"
    cat: z.string(),
    title: z.string(),
    date: z.string(), // local Maldives time, ISO without offset
    modified: z.string(),
    orig: z.string(), // original WordPress URL
    author: z.string(),
    excerpt: z.string(),
    minutes: z.number(),
    img: z.string().nullable(), // "media/…" original; variants in images.json
    og: z.string().nullable(),
    translation: z.string().nullable(), // path of the other-language version
    hero: z.boolean(),
    toc: z.string(), // contents list HTML ("" when none)
    html: z.string(), // cleaned body: linked footnotes, heading ids, responsive images
    searchText: z.string(),
    removed: z.string().nullable(), // "YYYY-MM-DD" when deleted from WordPress (kept here as an archived copy)
  }),
});

const sections = defineCollection({
  loader: file('src/data/sections.json'),
  schema: z.object({
    lang,
    slug: z.string(),
    title: z.string(),
    html: z.string(),
    description: z.string(),
  }),
});

export const collections = { articles, sections };
