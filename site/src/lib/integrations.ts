/**
 * Everything Standup works with, one page each: git and the agents it reads, the agent apps whose
 * worktrees it follows, and the editors and terminals the agents run in (src/data/sources.json).
 * An entry Standup installs in takes its command and its page's slug from src/data/install.json.
 */
import install from '@/data/install.json';
import sources from '@/data/sources.json';

export const groups = ['agents', 'apps', 'anywhere'] as const;
export type Group = (typeof groups)[number];

/** Every install route, with the repository filled in. `other` is any agent that reads SKILL.md folders. */
export const installs = install.agents.map((agent) => ({
  id: agent.id,
  name: agent.name,
  command: agent.command.replace('{repo}', install.repo),
  slug: 'slug' in agent ? agent.slug : undefined,
}));
export type Install = (typeof installs)[number];

export const integrations = groups.flatMap((group) =>
  sources[group].map((source) => {
    const route = installs.find((agent) => agent.id === source.id);
    const slug = route?.slug ?? ('slug' in source ? source.slug : undefined);
    if (!slug) throw new Error(`src/data/sources.json: ${source.id} has no page (slug)`);
    return { id: source.id, name: source.name, group, slug, install: route };
  }),
);
export type Integration = (typeof integrations)[number];

export const integration = (id: string) => integrations.find((entry) => entry.id === id);

/** The line under an install command: what to do once it has run. */
export function installNote(agent: Install, ui: Record<string, string>) {
  if (agent.id === 'cowork') return ui.installCowork;
  if (agent.id === 'cursor') return ui.installCursor;
  if (agent.command.startsWith('git clone')) return ui.installCopy;
  return ui.installOther;
}

/** The steps from nothing to a first update, for one entry: the page draws them, and they are its HowTo. */
export function installSteps(entry: Integration, ui: Record<string, string>) {
  const plain = (text: string) => text.replaceAll('`', '');
  const own = ui[`${entry.id}Step`];
  const steps = [
    entry.install
      ? {
          kind: 'install',
          title: ui.stepInstall.replace('{agent}', entry.name),
          text: `${entry.install.command}. ${installNote(entry.install, ui)}`,
        }
      : {
          kind: 'installAny',
          title: ui.stepInstallAny,
          text: ui.stepInstallAnyBody.replace('{name}', entry.name),
        },
    ...(own ? [{ kind: 'own', title: ui.stepWork, text: own }] : []),
    { kind: 'ask', title: ui.stepAsk, text: `“${ui.cmdTodaySay}”. ${ui.stepAskBody}` },
    { kind: 'setup', title: ui.stepSetup, text: ui.stepSetupBody },
    { kind: 'check', title: ui.stepCheck, text: ui.stepCheckBody },
  ];
  return steps.map((step) => ({ ...step, plain: plain(step.text) }));
}
