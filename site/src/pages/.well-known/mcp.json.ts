import type { APIRoute } from 'astro';
import { copy, defaultLocale } from '@/i18n';
import install from '@/data/install.json';
import plugin from '../../../../plugin/.claude-plugin/plugin.json';
import { publisher, siteName } from '../../../site.config.mjs';

/** Read-only discovery card for coding agents and MCP-aware clients. */
export const GET: APIRoute = ({ site }) => {
  const origin = site!;
  const repo = `https://github.com/${install.repo}`;
  const raw = `https://raw.githubusercontent.com/${install.repo}/main/plugin`;
  const card = {
    name: siteName,
    version: plugin.version,
    description: copy(defaultLocale).description,
    url: origin.href,
    publisher: {
      name: publisher.name || siteName,
      url: publisher.url || origin.href,
    },
    repository: repo,
    license: 'MIT',
    capabilities: {
      tools: false,
      resources: true,
      prompts: false,
    },
    documentation: {
      llms: new URL('/llms.txt', origin).href,
      llmsFull: new URL('/llms-full.txt', origin).href,
      sitemap: new URL('/sitemap.xml', origin).href,
      readme: `${raw}/README.md`,
      skill: `${raw}/skills/standup/SKILL.md`,
    },
    resources: [
      {
        name: 'llms-summary',
        uri: new URL('/llms.txt', origin).href,
        mimeType: 'text/plain',
        description:
          'Product overview, install commands for every supported coding agent, and links to all public pages.',
      },
      {
        name: 'llms-full',
        uri: new URL('/llms-full.txt', origin).href,
        mimeType: 'text/plain',
        description: 'Full Markdown text of every public page on the site.',
      },
      {
        name: 'home-markdown',
        uri: new URL('/index.md', origin).href,
        mimeType: 'text/markdown',
        description: 'Homepage as Markdown. Any public route also answers Accept: text/markdown.',
      },
    ],
  };

  return new Response(`${JSON.stringify(card, null, 2)}\n`, {
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
};
