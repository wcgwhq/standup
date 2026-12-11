# Share card and icons

| Asset | How |
|---|---|
| Share card 1200×630 | `ogImage` on `BaseLayout` takes a PNG or JPEG under `public/`; `verify-build` fails when a page's file is missing. `npm run generate:og` renders `scripts/brand/og.html`: `og-image.jpg` (the question in the `/wrapped/` grid, thin white lines over the night icon's sky from `scripts/brand/night.js`, without the mark, with the moon in the top right cell; the logo below) and `og-wrapped.jpg` (for `/wrapped/`: the page's ruled letter grid in blue ink on the sky, with seven gallery posters), with words from the default language's catalog. Wrapped's sky is captured from the built site by `node scripts/brand/capture.mjs`; run it again when the sky changes. Needs Chrome or Chromium. |
| Icons | `npm run generate:icons` draws the plugin's night icon (`scripts/brand/icon.html`, layers in `night.js`) at 1024 and scales it down: rounded with a larger mark for the tab sizes and `favicon.ico`, square for `apple-touch-icon.png` and the PWA icons. Needs Chrome or Chromium. |
| Posters | `public/wrapped/large` (1080 wide, the viewer), `public/wrapped` (720, the wall on a phone) and `public/wrapped/small` (360, the homepage banner, the viewer's strip and the wall on a wide screen). `npm run generate:posters` makes the small ones from the large. Needs `cwebp`. |
| More pictures | `scripts/chrome.mjs` drives one headless Chrome with no dependency: use it for a share card per page or any other rendered image |
| Layout | Absolute `og:image` / Twitter image via `Astro.site`, never relative |
