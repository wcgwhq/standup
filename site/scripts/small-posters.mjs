#!/usr/bin/env node
/**
 * Make the small posters, public/wrapped/small/*.webp (360 wide), from the large ones. The
 * homepage banner, the viewer's strip and the wall on a wide screen show a poster no larger.
 * Run it after a poster in public/wrapped/large changes. Needs cwebp.
 *
 *   npm run generate:posters
 */
import { execFileSync } from 'node:child_process';
import { mkdirSync, readdirSync, rmSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const posters = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'public', 'wrapped');
const [large, small] = [path.join(posters, 'large'), path.join(posters, 'small')];
rmSync(small, { recursive: true, force: true });
mkdirSync(small);
const files = readdirSync(large).filter((name) => name.endsWith('.webp'));
for (const name of files)
  execFileSync('cwebp', [
    ...['-quiet', '-q', '90', '-m', '6', '-sharp_yuv', '-resize', '360', '640'],
    ...[path.join(large, name), '-o', path.join(small, name)],
  ]);
console.log(`small-posters: ${files.length} posters`);
