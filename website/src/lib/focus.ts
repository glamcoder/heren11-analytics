// Plain sentences about counts: a player's weak spot, a lost point, a news line.
import { model, type Match, type Text } from './model';
import { pointTotals, playerTotals, scored, type MatchStats, type SetStats } from './stats';
import { bi, en, ru } from './text';

const matches = (n: number) => (n === 1 ? bi('последний матч', 'the last match') : bi(`последние ${ru(n, 'матч', 'матча', 'матчей')}`, `the last ${n} matches`));
const WHAT: Record<string, [Text, (f: any) => { ru: string; en: string }]> = {
  serve: [bi('Тренировать подачу: меньше ошибок', 'Train the serve: fewer errors'), f => bi(`${ru(f.count, 'ошибка', 'ошибки', 'ошибок')} на ${ru(f.attempts, 'подачу', 'подачи', 'подач')}`, `${en(f.count, 'error')} in ${en(f.attempts, 'serve')}`)],
  reception: [bi('Тренировать приём: меньше ошибок', 'Train reception: fewer errors'), f => bi(`${ru(f.count, 'ошибка', 'ошибки', 'ошибок')} на ${ru(f.attempts, 'приём', 'приёма', 'приёмов')}`, `${en(f.count, 'error')} in ${en(f.attempts, 'reception')}`)],
  clean: [bi('Тренировать приём: доводить мяч до связующего', 'Train reception: get the ball to the setter'), f => bi(`${f.count} чистых из ${ru(f.attempts, 'приёма', 'приёмов', 'приёмов')}`, `${f.count} clean of ${en(f.attempts, 'reception')}`)],
  attack: [bi('Тренировать атаку: реже мимо и в блок', 'Train attack: fewer out or blocked'), f => bi(`${f.count} мимо или в блок из ${ru(f.attempts, 'отмеченной атаки', 'отмеченных атак', 'отмеченных атак')}`, `${f.count} out or blocked of ${en(f.attempts, 'tagged attack')}`)],
};
const ENOUGH = 15;
export function focusText(focus: any): { title: Text; body: Text } | null {
  if (!focus) return null;
  const last = matches(focus.match_ids.length), f = focus.weakest;
  if (f) {
    const [title, fact] = WHAT[f.skill], text = fact(f);
    return { title, body: bi(`За ${last.ru} игрока: ${text.ru}. При среднем уровне команды было бы около ${f.usual}.`, `In the player’s ${last.en.replace('the ', '')}: ${text.en}. The team average would give about ${f.usual}.`) };
  }
  if (focus.tagged < ENOUGH) return { title: bi('Выводы делать рано', 'Too early to say'), body: bi(`За ${last.ru} игрока отмечено только ${ru(focus.tagged, 'действие', 'действия', 'действий')}.`, `Only ${en(focus.tagged, 'action')} tagged in the player’s ${last.en.replace('the ', '')}.`) };
  return { title: bi('Явного слабого места нет', 'No clear weak spot'), body: bi(`За ${last.ru} ошибок не больше, чем в среднем по команде.`, `No more errors than the team average in ${last.en}.`) };
}

const CAUSE: Record<string, Text> = { reception: bi('на приёме', 'reception'), own_attack: bi('на своей атаке', 'our own attack'), own_serve: bi('на своей подаче', 'our own serve'), their_attack: bi('на атаке соперника', 'their attack') };
/** The known causes of lost points, largest first. */
export function lostBy(sets: SetStats[]) {
  const sum: Record<string, number> = {};
  for (const s of sets) for (const [k, n] of Object.entries(s.lost_by)) sum[k] = (sum[k] ?? 0) + n;
  return Object.entries(CAUSE).map(([key, name]) => ({ key, name: name as { ru: string; en: string }, n: sum[key] ?? 0 })).sort((a, b) => b.n - a.n);
}
export function lostTitle(sets: SetStats[]) {
  const [a, b] = lostBy(sets);
  return a.n ? bi(`Больше всего очков теряем ${a.name.ru} (${a.n}) и ${b.name.ru} (${b.n})`, `We lose most points on ${a.name.en} (${a.n}) and ${b.name.en} (${b.n})`) : bi('Причины потерь неизвестны', 'We do not know what cost the points');
}
/** Own errors are what the other side got for free. */
export function pointsTitle(sets: SetStats[]) {
  const { won, lost } = pointTotals(sets), made = won.attack + won.ace + won.block, theirs = lost.attack + lost.ace + lost.block;
  return bi(`Сами заработали ${made}, соперник ${theirs}. Ошибками отдали ${lost.error}`, `We earned ${made}, they earned ${theirs}. We gave away ${lost.error}`);
}
export const topScorers = (list: MatchStats[], n = 3) => playerTotals(list).map(p => ({ ...p, points: scored(p.c) })).filter(p => p.points).sort((a, b) => b.points - a.points || +a.shirt - +b.shirt).slice(0, n);
/** Below this share of tagged rallies the player counts are clearly incomplete. */
export const isPartial = (sets: SetStats[]) => sets.reduce((n, s) => n + s.tagged, 0) < 0.6 * sets.reduce((n, s) => n + s.rallies, 0);
export const statsOf = (m: Match): MatchStats[] => (m.stats ? [{ id: m.id, sets: m.stats }] : []);
export const periodStats = (key: string) => model.stats.matches.filter(m => model.stats.periods[key].includes(m.id));
