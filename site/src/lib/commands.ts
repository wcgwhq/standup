/** The commands, grouped, with their words from the locale (src/data/commands.json). */
import data from '@/data/commands.json';

export const commandGroups = (ui: Record<string, string>) =>
  data.groups.map((group) => ({
    id: group.id.toLowerCase(),
    heading: ui[`cmdGroup${group.id}`],
    commands: group.commands.map((id) => ({
      id: id.toLowerCase(),
      name: ui[`cmd${id}Name`],
      say: ui[`cmd${id}Say`],
      does: ui[`cmd${id}Does`],
      more: ui[`cmd${id}More`],
    })),
  }));
