#!/usr/bin/env node
/**
 * Render the share cards (1200×630 JPEG) from scripts/brand/og.html, with words from the
 * default locale's catalog:
 *   public/og-image.jpg     every page but /wrapped/: the question in the /wrapped/ grid over the night sky with the moon (brand/night.js)
 *   public/og-wrapped.jpg   /wrapped/: a blue sheet and a wall of the gallery's posters
 * Needs Google Chrome or Chromium (scripts/chrome.mjs).
 *
 *   npm run generate:og
 */
import { readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { defaultLocale, siteName } from '../site.config.mjs';
import { launchChrome } from './chrome.mjs';
import { catalog } from './shared.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const fail = (message) => {
  console.error(`generate-og: ${message}`);
  process.exit(1);
};

const { ui } = catalog(defaultLocale);
const wrapped = JSON.parse(readFileSync(path.join(root, 'src/data/wrapped.json'), 'utf8'));
const CARDS = {
  // Shorter than the homepage's headline: the card asks about the agents alone (Radu, 2026-12-09).
  'og-image.jpg': ['home', { headline: 'Your agents were busy all day.', turn: ui.headlineTurn }],
  'og-wrapped.jpg': [
    'wrapped',
    {
      name: ui.wrappedName.replace('{site}', '').trim(),
      year: wrapped.to.slice(0, 4),
      lede: ui.wrappedLede,
      facts: `${wrapped.prompts.toLocaleString('en')} prompts · ${wrapped.conversations.toLocaleString('en')} conversations`,
      url: 'standup.wcgw.fun/wrapped', // as on the posters' own footer
    },
  ],
};

const chrome = (await launchChrome()) ?? fail('install Google Chrome or Chromium and retry.');
try {
  for (const [file, [name, words]] of Object.entries(CARDS)) {
    const tab = await chrome.tab(1200, 630);
    await tab.goto(pathToFileURL(path.join(root, 'scripts/brand/og.html')).href);
    await tab.evaluate(`window.card(${JSON.stringify(name)}, ${JSON.stringify(words)})`);
    writeFileSync(path.join(root, 'public', file), await tab.screenshot({ format: 'jpeg', quality: 88 }));
    await tab.close();
  }
} finally {
  await chrome.close();
}
console.log(
  `generate-og: ${Object.keys(CARDS)
    .map((f) => `public/${f}`)
    .join(', ')} (${siteName}, ${defaultLocale})`,
);
