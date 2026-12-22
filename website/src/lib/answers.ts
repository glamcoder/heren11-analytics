// Every rule-based answer line of the site, in both languages. Report text is never written here.
import { matchById, model, us, type Match, type Text } from './model';
import { bi, both, cap, date, en, points, rate, ru, score, short } from './text';

const WE_ARE_RU = ['первые', 'вторые', 'третьи', 'четвёртые', 'пятые', 'шестые', 'седьмые', 'восьмые', 'девятые', 'десятые', 'одиннадцатые', 'двенадцатые'];
const NTH_EN = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth'];
const OF_RU = ['', 'одного', 'двух', 'трёх', 'четырёх', 'пяти'];
const IN_RU = ['', 'одном матче', 'двух матчах', 'трёх матчах', 'четырёх матчах', 'пяти матчах'];
const COUNT_EN = ['', 'one', 'two', 'three', 'four', 'five'];

export const place = (pos: number) => bi(`${pos}-е место`, `Place ${pos}`);
export const where = (m: Match) => (m.home ? bi('дома', 'home') : bi('в гостях', 'away'));
const whereSentence = (m: Match) => (m.home ? bi('дома', 'at home') : bi('в гостях', 'away'));
const won = (m: Match) => m.result![0] > m.result![1];

const THINGS_RU = ['', 'Одна вещь', 'Две вещи', 'Три вещи', 'Четыре вещи', 'Пять вещей'];
/** Heading of the yellow panel: a match plan, this week's plan, or the last plan we have. */
export function planQuestion(n: number, forMatch: boolean, fromWeek: number) {
  const r = THINGS_RU[n] ?? `Вещей: ${n}`, e = `${COUNT_EN[n] ? cap(COUNT_EN[n]) : n} ${n === 1 ? 'thing' : 'things'}`;
  if (forMatch) return bi(`${r} на матч`, `${e} for the match`);
  if (fromWeek === model.home.week_number) return bi(`${r} на эту неделю`, `${e} this week`);
  return bi(`${r} из отчёта недели ${fromWeek}`, `${e} from the week ${fromWeek} report`);
}

export function homeKicker() {
  const h = model.home, n = h.week_number;
  if (h.match_week) {
    const on = date(matchById(h.next_match_id)!.date).on;
    return bi(`Неделя ${n}, матч ${on.ru}`, `Week ${n}, match ${on.en}`);
  }
  return h.played_this_week ? bi(`Неделя ${n}, матч сыгран`, `Week ${n}, match played`) : bi(`Неделя ${n}, пауза`, `Week ${n}, no match`);
}

export function homeTitle() {
  const next = matchById(model.home.next_match_id);
  if (!next) return bi('Матчей в календаре пока нет', 'No matches in the calendar yet');
  const d = date(next.date);
  if (model.home.match_week) {
    const at = whereSentence(next);
    return bi(`${short(next.opponent)}, ${at.ru}. ${cap(d.weekday.ru)}, ${d.long.ru}, ${d.time}`,
      `${short(next.opponent)} ${at.en}. ${d.weekday.en} ${d.long.en}, ${d.time}`);
  }
  return bi(`Матчей нет до ${d.long.ru}. Время тренировать слабые места`, `No match until ${d.long.en}. Time to train the weak spots`);
}

export function form() {
  const t = model.season_analysis.trend, n = us.pos - 1;
  const title = {
    down: bi('Пока не растём', 'not improving yet'), up: bi('Становимся лучше', 'getting better'),
    unclear: bi('Явного роста пока нет', 'no clear change yet'), none: bi('Для тренда мало записей', 'too few recordings for a trend'),
  }[(t?.direction ?? 'none') as 'down' | 'up' | 'unclear' | 'none'];
  const heading = bi(`${WE_ARE_RU[n] ? `Мы ${WE_ARE_RU[n]}` : `Мы на ${us.pos}-м месте`}. ${title.ru}`,
    `We are ${NTH_EN[n] ?? `number ${us.pos}`}, ${title.en}`);
  if (!t) return { heading, text: null };
  const k = t.first.match_ids.length;
  const lead = { down: bi('Пока нет.', 'Not yet.'), up: bi('Да.', 'Yes.'), unclear: bi('Пока неясно.', 'Not clear yet.') }[t.direction as 'down' | 'up' | 'unclear'];
  return {
    heading,
    text: bi(
      `${lead.ru} Съём: ${rate(t.first.sideout)} в первых ${OF_RU[k]} матчах с полной записью, ${rate(t.last.sideout)} в последних ${OF_RU[k]}. Очки на своей подаче: ${rate(t.first.breakpoint)} и ${rate(t.last.breakpoint)}. Соперники были разной силы, поэтому это сигнал, а не вывод.`,
      `${lead.en} Side-out: ${rate(t.first.sideout)} in the first ${COUNT_EN[k]} fully recorded matches, ${rate(t.last.sideout)} in the last ${COUNT_EN[k]}. Break-point: ${rate(t.first.breakpoint)} and ${rate(t.last.breakpoint)}. The opponents were not equally strong, so read it as a signal, not a verdict.`),
  };
}

export const lastQuestion = (m: Match) => (won(m) ? bi('Почему выиграли последний матч?', 'Why did we win the last match?')
  : bi('Почему проиграли последний матч?', 'Why did we lose the last match?'));

// A full stop after a short month name does not end a sentence.
const FIRST = /^(.*?(?<!(?:^|\s)(?:янв|фев|февр|мар|апр|июн|июл|авг|сен|сент|окт|ноя|нояб|дек|vs|No))[.!?])\s+(\S[\s\S]*)$/;
const MAX_TITLE = 90;
/** Title and body for a match: the review's headline, else a short first sentence, else the result. */
export function matchStory(m: Match): { title: Text; body: Text | null } {
  const hero = m.review?.editorial.hero;
  if (hero?.headline) return { title: hero.headline, body: hero.lede };
  if (hero) {
    const lede = both(hero.lede), r = lede.ru.match(FIRST), e = lede.en.match(FIRST);
    if (r && e && Math.max(r[1].length, e[1].length) <= MAX_TITLE) {
      return { title: bi(r[1].slice(0, -1), e[1].slice(0, -1)), body: bi(r[2], e[2]) };
    }
  }
  const at = whereSentence(m), s = score(m.result!);
  return {
    title: bi(`${won(m) ? 'Выиграли' : 'Проиграли'} ${at.ru} ${s}`, `${won(m) ? 'Won' : 'Lost'} ${s} ${at.en}`),
    body: hero?.lede ?? bi('Разбора этого матча пока нет.', 'There is no review of this match yet.'),
  };
}

export const leaguePoints = (n: number) => bi(`+${ru(n, 'очко', 'очка', 'очков')} в таблицу`, `+${en(n, 'league point')}`);

export function nextTitle(m: Match) {
  const d = date(m.date), at = where(m);
  return bi(`${d.long.ru}, ${short(m.opponent)} ${at.ru}`, `${d.long.en}, ${short(m.opponent)} ${at.en}`);
}

export function nextContext(m: Match) {
  const before = model.matches.filter(x => x.opponent === m.opponent && x.result && x.date < m.date).at(-1);
  const them = model.league.standings.find(t => t.team === m.opponent);
  const parts = [];
  if (before) {
    const d = date(before.date).short, at = whereSentence(before), s = score(before.result!);
    parts.push(bi(`В прошлый раз, ${d.ru}, ${won(before) ? 'выиграли' : 'проиграли'} ${at.ru} ${s}.`,
      `Last time, ${d.en}, we ${won(before) ? 'won' : 'lost'} ${s} ${at.en}.`));
  } else parts.push(bi('В этом сезоне ещё не играли.', 'We have not played them this season.'));
  if (them) parts.push(bi(`У них ${points(them.points).ru}, у нас ${us.points}.`, `They have ${points(them.points).en}, we have ${us.points}.`));
  return bi(parts.map(p => p.ru).join(' '), parts.map(p => p.en).join(' '));
}

export function tableTitle() {
  const above = model.league.standings.find(t => t.pos === us.pos - 1), below = model.league.standings.find(t => t.pos === us.pos + 1);
  const parts = [];
  if (above) {
    const n = above.points - us.points;
    parts.push(n ? bi(`до ${above.pos}-го места ${points(n).ru}`, `${points(n).en} to place ${above.pos}`)
      : bi(`поровну с ${above.pos}-м местом`, `level with place ${above.pos}`));
  }
  if (below) {
    const n = us.points - below.points;
    parts.push(n ? bi(`отрыв от ${below.pos}-го ${n}`, `${n} clear of place ${below.pos}`)
      : bi(`поровну с ${below.pos}-м`, `level with place ${below.pos}`));
  }
  return bi(cap(parts.map(p => p.ru).join(', ')), cap(parts.map(p => p.en).join(', ')));
}

/** "Week 52 · Sixth at the winter break" without the week, which the page shows already. */
export function weekTitle(title: Text) {
  const t = both(title), cut = (s: string) => s.replace(/^(?:Week|Неделя)\s+\d+\s*[·:–-]\s*/, '');
  return bi(cut(t.ru), cut(t.en));
}

export function setSource() {
  const n = model.matches.filter(m => m.season_sets && JSON.stringify(m.season_sets) !== JSON.stringify(m.nevobo_sets)).length;
  if (!n) return bi('Анализ сетов — по счёту на табло.', 'Set analysis uses the scoreboard.');
  return bi(`Анализ сетов — по счёту на табло; в ${IN_RU[n] ?? `${n} матчах`} он отличается от Nevobo.`,
    `Set analysis uses the scoreboard; in ${COUNT_EN[n] ?? n} ${n === 1 ? 'match' : 'matches'} it differs from Nevobo.`);
}
