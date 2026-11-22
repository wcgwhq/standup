import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { loadEnvFile } from 'node:process';

// Astro evaluates config before loading .env. Read the local file explicitly.
const envFile = new URL('.env', import.meta.url);
if (existsSync(envFile)) loadEnvFile(envFile);

// prettier-ignore
const url = new URL(process.env.SITE_URL || 'http://localhost:4321/');
if (
  !['http:', 'https:'].includes(url.protocol) ||
  url.pathname !== '/' ||
  url.search ||
  url.hash ||
  url.username ||
  url.password
) {
  throw new Error('SITE_URL must be a public HTTP(S) origin without a path, credentials, query or fragment.');
}

/** Canonical origin (trailing slash). Override with SITE_URL in .env. */
export const siteUrl = url.href;

/** Human-facing site name. */
// prettier-ignore
export const siteName = process.env.SITE_NAME || 'Standup';

/** The wcgw kit version this site was made with, or last upgraded to. The kit writes wcgw.json. */
// (Read from the working directory: in a build this module no longer sits in the site's root.)
export const kit = existsSync('wcgw.json') ? JSON.parse(readFileSync('wcgw.json', 'utf8')).kit : '';

/** Dev server port, fixed per project so the local URL never changes. PORT=<n> npm run dev overrides it. */
export const devPort = 4817;

/** Dark appearance that follows each visitor's system setting; false is light only. Colors: global.css. */
export const darkMode = true;

/**
 * Locale codes, default first. Each has src/i18n/<code>.json. The default is unprefixed (/),
 * the rest live under /<code>/, and every page exists in every locale.
 * (prettier-ignore: the scaffold writes this array on one line, however many locales.)
 */
// prettier-ignore
export const locales = ['en'];

export const defaultLocale = 'en';

/** Content Signals (contentsignals.org) for robots.txt. Flip values here, not in the host. */
export const contentSignal = 'search=yes, ai-input=yes, ai-train=yes';

/**
 * Microsoft Clarity project ID (heatmaps and session recordings); '' turns it off.
 * BaseLayout loads it with consent denied, so it sets no cookies, and only on the canonical host.
 */
export const clarityId = 'zf9yzq7m84';

/**
 * Google Tag Manager Web container ID; '' turns it off.
 * BaseLayout loads it on the canonical host with Consent Mode v2 default-denied.
 */
export const gtmId = 'GTM-TJW39LDZ';

/** ISO date the site first shipped. */
export const published = '2026-11-11';

/**
 * ISO date of the last commit that touched this folder; `published` outside a git checkout.
 * Every command runs here (AGENTS.md), and a bundled copy of this file has another address,
 * so git is asked about the working directory.
 */
const lastCommit = () => {
  try {
    const options = { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] };
    return execFileSync('git', ['log', '-1', '--format=%cs', '--', '.'], options).trim();
  } catch {
    return '';
  }
};
export const modified = lastCommit() || published;

/** Who publishes the site and the plugin: the Organization in JSON-LD. */
export const publisher = {
  name: 'What Could Go Wrong',
  url: 'https://wcgw.fun/',
  sameAs: ['https://github.com/wcgwhq', 'https://x.com/wcgwfun'],
};
