// Places the parts of a published review on the match page. Nothing of its text is dropped:
// a block without its own place goes to the notes drawer.
import type { Match, Text } from './model';
import { both } from './text';

/** Charts the match page draws in its own sections, by the name reports use for them. */
export const MATCH_WIDGETS = ['score_flow_overview', 'set_flow_scrubbers', 'sideout_duel', 'score_phase_rates',
  'opponent_serve_turns', 'rotation_analysis', 'player_skills_audit', 'chronology_summary'];

export function place(match: Match) {
  const e = match.review?.editorial, captions: Record<string, Text> = {}, setNotes: Record<string, Text> = {};
  // Removes charts that have their own section and keeps their captions and set notes.
  const rest = (blocks: any[]): any[] => blocks.flatMap(b => {
    if (b.type === 'widget') {
      if (!MATCH_WIDGETS.includes(b.widget)) throw new Error(`Match ${match.id}: widget "${b.widget}" has no component. Add it to src/lib/review.ts`);
      if (b.caption) captions[b.widget] = b.caption;
      Object.assign(setNotes, b.params?.set_notes ?? {});
      return [];
    }
    if (b.type !== 'drawer') return [b];
    const inner = rest(b.blocks);
    // The short count next to the title is only true while the drawer is complete.
    const whole = JSON.stringify(inner) === JSON.stringify(b.blocks);
    return inner.length ? [{ ...b, blocks: inner, meta: whole ? b.meta : undefined }] : [];
  });
  if (!e) return { captions, setNotes, video: null, moments: [], overview: [], priorities: [], cards: [], drills: [], coaching: [], players: [], analysis: [], remarks: [], figures: [] };
  const overview = rest(e.overview_blocks), coaching = rest(e.coaching.blocks), players = rest(e.players?.extra_blocks ?? []), analysis = rest(e.analysis.blocks);
  const moments = overview.find(b => b.type === 'card_grid'), cards = coaching.find(b => b.type === 'card_grid')?.cards ?? [];
  const goals = cards.map(goal);
  return {
    captions, setNotes, moments: moments?.cards ?? [],
    video: overview.find(b => b.type === 'video_embed') ?? null,
    overview: overview.filter(b => b !== moments && b.type !== 'video_embed'),
    priorities: goals, cards,
    // The panel shows a title and one text. Cards with more than that are repeated in full below it.
    drills: cards.some((c: any, i: number) => goals[i].body !== c.body || c.bullets?.length || c.tag || c.pill || c.link || c.links?.length) ? cards : [],
    coaching: coaching.filter(b => b.cards !== cards), players, analysis,
    // Captions of charts that show none of their own.
    remarks: ['set_flow_scrubbers', 'player_skills_audit'].map(name => captions[name]).filter(Boolean),
    figures: e.hero.kpis.filter((k: any) => !k.metric),
  };
}

const GOAL = { ru: /(?:^|[.!?;]\s+)(Цель(?=[\s:—–-]).*?[.!?])(?=\s|$)|^(Цель.*)$/su, en: /(?:^|[.!?;]\s+)(Target\b.*?[.!?])(?=\s|$)|^(Target.*)$/su };
/** A priority shows its goal line. Cards without one in both languages keep their full text. */
function goal(card: any): { title: Text; body: Text } {
  const title = strip(card.title), bullet = card.bullets?.find((b: any) => /^Target/.test(both(b).en));
  if (bullet) return { title, body: bullet };
  const body = both(card.body), find = (lang: 'ru' | 'en') => { const m = body[lang].match(GOAL[lang]); return m && (m[1] ?? m[2]); };
  const r = find('ru'), n = find('en');
  return { title, body: r && n ? { ru: r, en: n } : card.body };
}
/** "1 · Stop runs" without its number: the panel counts by itself. */
const strip = (t: Text) => { const b = both(t), cut = (s: string) => s.replace(/^\d+\s*[·.)]\s*/, ''); return { ru: cut(b.ru), en: cut(b.en) }; };

/** A three-column table with a signal column is a list of rules: situation, signal, action. */
export const isRules = (table: any) => table.columns.length === 3 && /trigger|signal/i.test(both(table.columns[1]).en);
export const cellsOf = (table: any): Text[][] => table.rows.map((r: any) => (Array.isArray(r) ? r : r.cells));
export function ruleRows(blocks: any[]) {
  const table = blocks.find(b => b.type === 'table' && isRules(b));
  return table ? cellsOf(table) : null;
}
