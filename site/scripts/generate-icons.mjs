#!/usr/bin/env node
/**
 * Render the site's icons from the plugin's night icon (scripts/brand/icon.html):
 *   favicon-16/32.png and favicon.ico (16/32/48): rounded, the mark larger so it reads in a tab
 *   apple-touch-icon.png (180), icon-192/512.png: square, since iOS and Android round them
 * Each is drawn at 1024 and scaled down by Chrome. Needs Google Chrome or Chromium (scripts/chrome.mjs).
 *
 *   npm run generate:icons
 */
import { writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { launchChrome } from './chrome.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const pub = path.resolve(here, '..', 'public');
const TAB = { rounded: true, scale: 1.4 };
const HOME = { rounded: false, scale: 1.22 }; // the plugin icon's own size
const PNGS = [
  [16, 'favicon-16.png', TAB],
  [32, 'favicon-32.png', TAB],
  [180, 'apple-touch-icon.png', HOME],
  [192, 'icon-192.png', HOME],
  [512, 'icon-512.png', HOME],
];
const ICO = [16, 32, 48];
const fail = (message) => {
  console.error(`generate-icons: ${message}`);
  process.exit(1);
};

/** An .ico file holding one PNG per size. */
function ico(images) {
  const header = Buffer.alloc(6 + 16 * images.length);
  header.writeUInt16LE(1, 2); // type: icon
  header.writeUInt16LE(images.length, 4);
  let offset = header.length;
  images.forEach(({ size, png }, i) => {
    const entry = 6 + 16 * i;
    header.writeUInt8(size, entry);
    header.writeUInt8(size, entry + 1);
    header.writeUInt16LE(1, entry + 4); // color planes
    header.writeUInt16LE(32, entry + 6); // bits per pixel
    header.writeUInt32LE(png.length, entry + 8);
    header.writeUInt32LE(offset, entry + 12);
    offset += png.length;
  });
  return Buffer.concat([header, ...images.map(({ png }) => png)]);
}

const chrome = (await launchChrome()) ?? fail('install Google Chrome or Chromium and retry.');
try {
  const tab = await chrome.tab(1024, 1024);
  await tab.call('Emulation.setDefaultBackgroundColorOverride', { color: { r: 0, g: 0, b: 0, a: 0 } });
  const drawings = new Map();
  // The icon drawn at 1024, then halved step by step on a canvas down to `size`, so nothing aliases.
  const render = async (size, options) => {
    const key = JSON.stringify(options);
    if (!drawings.has(key)) {
      await tab.goto(pathToFileURL(path.join(here, 'brand/icon.html')).href);
      await tab.evaluate(`(window.icon(${key}), new Promise((r) => setTimeout(r, 400)))`);
      drawings.set(key, (await tab.screenshot({ format: 'png' })).toString('base64'));
    }
    const png = await tab.evaluate(`(async () => {
      const img = new Image();
      img.src = 'data:image/png;base64,${drawings.get(key)}';
      await img.decode();
      let from = img, side = 1024;
      do {
        side = Math.max(${size}, Math.round(side / 2));
        const canvas = Object.assign(document.createElement('canvas'), { width: side, height: side });
        const ctx = canvas.getContext('2d');
        ctx.imageSmoothingQuality = 'high';
        ctx.drawImage(from, 0, 0, side, side);
        from = canvas;
      } while (side > ${size});
      return from.toDataURL('image/png').split(',')[1];
    })()`);
    return Buffer.from(png, 'base64');
  };
  for (const [size, name, options] of PNGS) writeFileSync(path.join(pub, name), await render(size, options));
  const images = [];
  for (const size of ICO) images.push({ size, png: await render(size, TAB) });
  writeFileSync(path.join(pub, 'favicon.ico'), ico(images));
} finally {
  await chrome.close();
}
console.log(`generate-icons: ${[...PNGS.map(([, name]) => name), 'favicon.ico'].join(', ')}`);
