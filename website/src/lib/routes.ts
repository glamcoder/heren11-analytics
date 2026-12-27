import { matchById, model } from './model';

const SECTIONS = ['', 'matches', 'train', 'league', 'team', 'weeks', 'card', 'coach', 'half-season'];

/** Frozen report text can point to a match or week that has no page; its words then stay without a link. */
function exists(path: string) {
  const [, section, id] = path.split('/');
  if (!SECTIONS.includes(section)) return false;
  if (!id) return true;
  if (section === 'weeks') return model.weeks.some(w => w.slug === id);
  if (section === 'matches') { const m = matchById(id.replace(/\.ics$/, '')); return !!m && (path.split('/')[3] !== 'poster' || !!m.stats); }
  return section === 'team' && model.players.some((p: any) => [p.number, ...p.also].includes(Number(id)));
}

/** Address of a page of this site, written as '/matches/2017479/#set2'. External links stay. */
export function href(link: string): string | null {
  if (!link.startsWith('/')) return link;
  const at = link.search(/[?#]/);
  const [path, tail] = at < 0 ? [link, ''] : [link.slice(0, at), link.slice(at)];
  return exists(path) ? path + tail : null;
}
