#!/usr/bin/env node
// The live sky (src/lib/sky.js and sun.js) from dist/, in headless Chrome, for every kind of weather.
//
//   node scripts/sky.mjs check        each weather starts WebGL with no error in the console
//                                     (npm run build runs this, so a broken shader never ships)
//   npm run sky:stills                still frames of each weather at 390, 768 and 1440px, at a
//                                     fixed hour, compared with the saved ones
//   npm run sky:stills -- --save      save these frames as the ones to compare with
//
// Frames are kept in .sky/, not committed: each GPU draws a little differently. A frame differs
// when more than 0.05% of its pixels are off by more than 2 levels of 255, which is above the
// noise between two runs. Without Chrome or WebGL2 the check says so and passes.
import { createServer } from 'node:http';
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { extname, join } from 'node:path';
import { launchChrome } from './chrome.mjs';
import { dist } from './shared.mjs';

const mode = process.argv[2];
const save = process.argv.includes('--save');
if (mode !== 'check' && mode !== 'stills') {
  console.error('usage: node scripts/sky.mjs check | stills [--save]');
  process.exit(2);
}

// Every kind of weather sky.js knows, read from its KINDS table.
const source = readFileSync(new URL('../src/lib/sky.js', import.meta.url), 'utf8');
const table = source.slice(source.indexOf('const KINDS = {'));
const kinds = [...table.slice(0, table.indexOf('\n};')).matchAll(/^ {2}(\w+): /gm)].map(([, kind]) => kind);

// dist/ over HTTP (module scripts do not load from file://), and a fixed answer for /weather.
const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript',
  '.css': 'text/css',
  '.json': 'application/json',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.webp': 'image/webp',
  '.avif': 'image/avif',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
};
const server = createServer((request, response) => {
  const { pathname } = new URL(request.url, 'http://localhost');
  if (pathname === '/weather') {
    response.writeHead(200, { 'content-type': 'application/json' });
    return response.end(
      JSON.stringify({ sky: 'cloudy', temp: 3, place: 'Bucharest', lat: 44.43, lon: 26.1 }),
    );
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
const done = async (code, message) => {
  if (message) (code ? console.error : console.log)(message);
  await chrome?.close();
  server.close();
  process.exit(code);
};
if (!chrome) await done(0, 'sky: skipped, no Chrome or Chromium installed.');

// One weather at one size and hour, reduced motion, so the sky settles on one still frame.
async function open(kind, { width, height, scale = 1, at = '2026-12-06T12:30:00+02:00' }) {
  const tab = await chrome.tab(width, height, { mobile: width < 600, scale });
  const errors = [];
  tab.on('Runtime.consoleAPICalled', ({ type, args }) => {
    if (type === 'error')
      errors.push(
        args
          .map((a) => a.value ?? a.description)
          .join(' ')
          .trim(),
      );
  });
  tab.on('Runtime.exceptionThrown', ({ exceptionDetails: e }) =>
    errors.push((e.exception?.description ?? e.text).trim()),
  );
  await tab.call('Runtime.enable');
  await tab.call('Emulation.setEmulatedMedia', {
    features: [{ name: 'prefers-reduced-motion', value: 'reduce' }],
  });
  await tab.call('Emulation.setTimezoneOverride', { timezoneId: 'Europe/Bucharest' });
  await tab.call('Page.addScriptToEvaluateOnNewDocument', {
    source: `try { sessionStorage.setItem('sun-dial-used', '1'); localStorage.setItem('standup-consent', 'no'); } catch {}
      { const D = Date, off = new D(${JSON.stringify(at)}).getTime() - D.now();
        window.Date = class extends D { constructor(...a) { super(...(a.length ? a : [D.now() + off])); } static now() { return D.now() + off; } }; }`,
  });
  await tab.goto(`${origin}/?weather=${kind}`);
  const state = await tab.evaluate(`new Promise((resolve) => {
    const webgl2 = !!document.createElement('canvas').getContext('webgl2');
    const started = performance.now();
    const look = () => {
      const sky = 'gl' in document.documentElement.dataset;
      const sun = !!document.querySelector('.sun-dial-gl:not([hidden])');
      if ((sky && sun) || !webgl2 || performance.now() - started > 10000) resolve({ webgl2, sky, sun });
      else setTimeout(look, 100);
    };
    look();
  })`);
  return { tab, errors, state };
}

if (mode === 'check') {
  const failed = [];
  for (const kind of kinds) {
    const { tab, errors, state } = await open(kind, { width: 800, height: 500 });
    if (!state.webgl2) await done(0, 'sky: skipped, this Chrome has no WebGL2.');
    await new Promise((resolve) => setTimeout(resolve, 400)); // a few frames, for errors while drawing
    if (!state.sky) failed.push(`${kind}: the WebGL sky did not start`);
    if (!state.sun) failed.push(`${kind}: the WebGL sun did not start`);
    for (const error of errors) failed.push(`${kind}: ${error}`);
    await tab.close();
    if (failed.length) break; // a broken shader breaks every weather; one is enough to show it
  }
  if (failed.length)
    await done(1, `sky check failed (the page would fall back to the CSS sky):\n${failed.join('\n')}`);
  await done(0);
}

// Stills: every weather at noon, and the ones whose look turns on the hour at that hour too.
const HOURS = {
  day: '2026-12-06T12:30:00+02:00',
  dusk: '2026-12-06T16:20:00+02:00',
  night: '2026-12-06T22:30:00+02:00',
};
const cases = [
  ...kinds.map((kind) => [kind, 'day']),
  ['overcast', 'dusk'],
  ['clear', 'night'],
  ['storm', 'night'],
  ['snowstorm', 'night'],
];
const SIZES = [
  [390, 844],
  [768, 1024],
  [1440, 900],
];
const folder = new URL(`../.sky/${save ? 'saved' : 'now'}/`, import.meta.url);
mkdirSync(folder, { recursive: true });
const saved = new URL('../.sky/saved/', import.meta.url);

const blank = await chrome.tab(100, 100);
const compare = (a, b) =>
  blank.evaluate(`(async () => {
    const pixels = async (png) => {
      const image = new Image();
      image.src = 'data:image/png;base64,' + png;
      await image.decode();
      const canvas = new OffscreenCanvas(image.width, image.height);
      const context = canvas.getContext('2d');
      context.drawImage(image, 0, 0);
      return context.getImageData(0, 0, image.width, image.height).data;
    };
    const [p, q] = await Promise.all([pixels('${a}'), pixels('${b}')]);
    if (p.length !== q.length) return { max: 255, share: 1 };
    let max = 0, over = 0;
    for (let i = 0; i < p.length; i += 4) {
      const d = Math.max(Math.abs(p[i] - q[i]), Math.abs(p[i + 1] - q[i + 1]), Math.abs(p[i + 2] - q[i + 2]));
      if (d > max) max = d;
      if (d > 2) over++;
    }
    return { max, share: over / (p.length / 4) };
  })()`);

const rows = [];
let differ = 0;
for (const [width, height] of SIZES) {
  for (const [kind, hour] of cases) {
    const name = `${width}-${kind}-${hour}.png`;
    const { tab, errors, state } = await open(kind, { width, height, scale: 2, at: HOURS[hour] });
    if (!state.webgl2) await done(1, 'sky: this Chrome has no WebGL2.');
    await new Promise((resolve) => setTimeout(resolve, 3500)); // the clouds settle over many frames
    const png = await tab.screenshot({ format: 'png' });
    await tab.close();
    writeFileSync(new URL(name, folder), png);
    for (const error of errors) rows.push(`${name}  error: ${error}`);
    if (save) continue;
    const before = new URL(name, saved);
    if (!existsSync(before)) {
      rows.push(`${name}  no saved frame`);
      continue;
    }
    const { max, share } = await compare(readFileSync(before).toString('base64'), png.toString('base64'));
    const bad = share > 0.0005;
    differ += bad;
    rows.push(
      `${name.padEnd(30)} max ${String(max).padStart(3)}  ${(share * 100).toFixed(3)}% of pixels${bad ? '  DIFFERS' : ''}`,
    );
  }
}
console.log(rows.join('\n'));
await done(
  differ ? 1 : 0,
  save
    ? `Saved ${cases.length * SIZES.length} frames in .sky/saved/.`
    : `${differ} of ${cases.length * SIZES.length} frames differ. These frames are in .sky/now/, the saved ones in .sky/saved/.`,
);
