// Astro renders the pages; prepare.py (run first by `npm run dev` / `npm run build`) supplies the
// content in src/data/ and the static files in public/. See README.md.
import { defineConfig } from 'astro/config';

export default defineConfig({
  // Public address of the site: canonical URLs, social cards, sitemap and feeds.
  site: (process.env.SITE_URL || 'https://maldivians4chagos.com').replace(/\/+$/, ''),
  outDir: './site',
  trailingSlash: 'always',
  build: { format: 'directory' },
  devToolbar: { enabled: false },
});
