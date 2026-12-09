#!/usr/bin/env node
/**
 * Capture the sky the Wrapped share card stands on from the built site (dist/), into this folder:
 *   sky-day.jpg    the live sky behind /wrapped/ at 1pm on a clear day, 2400×1260
 * Run after `npm run build` when the sky changes, then `npm run generate:og`.
 *
 *   node scripts/brand/capture.mjs
 */
import { createServer } from 'node:http';
import { existsSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launchChrome } from '../chrome.mjs';
import { dist } from '../shared.mjs';

const here = fileURLToPath(new URL('.', import.meta.url));
const AT = '2026-12-08T13:00:00+02:00'; // 1pm, so the sky is day
const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript',
  '.css': 'text/css',
  '.json': 'application/json',
};

if (!existsSync(join(dist, 'index.html'))) {
  console.error('capture: build the site first (npm run build).');
  process.exit(1);
}
const server = createServer((request, response) => {
  const { pathname } = new URL(request.url, 'http://localhost');
  if (pathname === '/weather') {
    response.writeHead(200, { 'content-type': 'application/json' });
    return response.end(JSON.stringify({ sky: 'clear', temp: 8, place: 'Bucharest', lat: 44.43, lon: 26.1 }));
  }
  let file = join(dist, decodeURIComponent(pathname));
  if (existsSync(file) && statSync(file).isDirectory()) file = join(file, 'index.html');
  if (!file.startsWith(dist) || !existsSync(file)) {
    response.writeHead(404);
    return response.end();
  }
  response.writeHead(200, { 'content-type': TYPES[extname(file)] ?? 'application/octet-stream' });
  response.end(readFileSync(file));
});
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const origin = `http://127.0.0.1:${server.address().port}`;

const chrome = await launchChrome({ webgl: true });
const wait = (ms) => `new Promise((r) => setTimeout(r, ${ms}))`;
// A tab at 2x, in Bucharest at AT, with motion reduced so the sky holds still.
async function open(path, width, height) {
  const tab = await chrome.tab(width, height, { scale: 2 });
  await tab.call('Emulation.setTimezoneOverride', { timezoneId: 'Europe/Bucharest' });
  await tab.call('Emulation.setEmulatedMedia', {
    features: [{ name: 'prefers-reduced-motion', value: 'reduce' }],
  });
  await tab.call('Page.addScriptToEvaluateOnNewDocument', {
    source: `try { sessionStorage.setItem('sun-dial-used', '1'); localStorage.setItem('standup-consent', 'no'); } catch {}
      { const D = Date, off = new D(${JSON.stringify(AT)}).getTime() - D.now();
        window.Date = class extends D { constructor(...a) { super(...(a.length ? a : [D.now() + off])); } static now() { return D.now() + off; } }; }`,
  });
  await tab.goto(origin + path);
  return tab;
}
const shot = async (tab, clip, format) =>
  Buffer.from(
    (
      await tab.call('Page.captureScreenshot', {
        format,
        quality: format === 'jpeg' ? 90 : undefined,
        clip: { ...clip, scale: 1 },
      })
    ).data,
    'base64',
  );

try {
  // The sky alone: the window is taller than the card, so the horizon haze stays below the crop.
  const sky = await open('/wrapped/?weather=clear', 1200, 1400);
  await sky.evaluate(wait(4000));
  await sky.evaluate(`document.head.append(Object.assign(document.createElement('style'), {
    textContent: 'body * { visibility: hidden !important } .sky-weather { visibility: visible !important }' }))`);
  await sky.evaluate(wait(800));
  writeFileSync(join(here, 'sky-day.jpg'), await shot(sky, { x: 0, y: 0, width: 1200, height: 630 }, 'jpeg'));
} finally {
  await chrome.close();
  server.close();
}
console.log('capture: scripts/brand/sky-day.jpg');
