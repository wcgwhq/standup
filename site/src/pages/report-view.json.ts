import type { APIRoute } from 'astro';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';
import sample from '@/data/view-sample.json';

/**
 * What the homepage's live report view loads (src/components/ReportView.astro): the plugin's
 * own view, put together by the plugin's own server code at build time, so the site always shows
 * the view the plugin ships, and the reports it runs on (scripts/view-sample.py).
 */
const skill = join(process.cwd(), '..', 'plugin', 'skills', 'standup');
const app = execFileSync(
  'python3',
  ['-c', 'import standup_mcp, sys; sys.stdout.write(standup_mcp.app_html())'],
  {
    cwd: skill,
    encoding: 'utf8',
    maxBuffer: 16 * 1024 * 1024,
  },
);

export const GET: APIRoute = () =>
  new Response(JSON.stringify({ app, ...sample }), {
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
