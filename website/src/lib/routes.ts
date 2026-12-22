import { matchById, model } from './model';

// ROLLOUT ONLY: the new site grows page by page under /next/. A link to a page that is
// not built yet goes to the old site, or to nothing when the old site has no such page.
// The switch PR deletes READY and oldSite().
const READY: RegExp[] = [/^\/$/, /^\/matches\//, /^\/card\/$/];
const base = import.meta.env.BASE_URL.replace(/\/$/, '');

function oldSite(path: string): string | null {
  const [, section, id] = path.split('/');
  if (section === 'weeks') {
    const week = model.weeks.find(w => w.slug === id);
    return week ? `/reports/${week.season}/${week.week}/report.html` : id ? null : '/index.html#weekly-reports';
  }
  if (section === 'matches') {
    const match = matchById(id);
    return match?.review ? `/matches/${match.season}/${match.id}/report.html` : id ? null : '/index.html#match-reviews';
  }
  const view = { train: 'practice', league: 'hub', team: 'squad' }[section];
  return view && !id ? `/studio.html#${view}` : null;
}

/** Address of a page of this site, written as '/matches/2017479/#set2'. External links stay. */
export function href(link: string): string | null {
  if (!link.startsWith('/')) return link;
  const at = link.search(/[?#]/);
  const [path, tail] = at < 0 ? [link, ''] : [link.slice(0, at), link.slice(at)];
  if (READY.some(page => page.test(path))) return base + path + tail;
  const old = oldSite(path);
  return old && !old.includes('#') ? old + tail : old;
}
