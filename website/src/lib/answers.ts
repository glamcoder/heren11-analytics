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
export function planQuestion(n: number, forMatch: boolean, fromWeek: number | null) {
  const r = THINGS_RU[n] ?? `Вещей: ${n}`, e = `${COUNT_EN[n] ? cap(COUNT_EN[n]) : n} ${n === 1 ? 'thing' : 'things'}`;
  if (forMatch) return bi(`${r} на матч`, `${e} for the match`);
  if (!fromWeek) return bi(`${r} из последнего разбора`, `${e} from the last review`);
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
      `${lead.ru} Очки на приёме: ${rate(t.first.sideout)} в первых ${OF_RU[k]} матчах с полной записью, ${rate(t.last.sideout)} в последних ${OF_RU[k]}. Очки на своей подаче: ${rate(t.first.breakpoint)} и ${rate(t.last.breakpoint)}. Соперники были разной силы, поэтому это сигнал, а не вывод.`,
      `${lead.en} Points on receive: ${rate(t.first.sideout)} in the first ${COUNT_EN[k]} fully recorded matches, ${rate(t.last.sideout)} in the last ${COUNT_EN[k]}. Points on serve: ${rate(t.first.breakpoint)} and ${rate(t.last.breakpoint)}. The opponents were not equally strong, so read it as a signal, not a verdict.`),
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
  const before = model.matches.filter(x => !x.withdrawn && x.opponent === m.opponent && x.result && x.date < m.date).at(-1);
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
  const n = model.matches.filter(m => !m.withdrawn && m.season_sets && JSON.stringify(m.season_sets) !== JSON.stringify(m.nevobo_sets)).length;
  if (!n) return bi('Анализ сетов — по счёту на табло.', 'Set analysis uses the scoreboard.');
  return bi(`Анализ сетов — по счёту на табло; в ${IN_RU[n] ?? `${n} матчах`} он отличается от Nevobo.`,
    `Set analysis uses the scoreboard; in ${COUNT_EN[n] ?? n} ${n === 1 ? 'match' : 'matches'} it differs from Nevobo.`);
}

// --- matches ---------------------------------------------------------------------

const NTH_RU = ['', 'первый', 'второй', 'третий', 'четвёртый', 'пятый'];
const HEAVY = 10, CLOSE = 3;
const sumSets = (m: Match) => (m.sets ?? []).reduce<[number, number]>((t, s) => [t[0] + s[0], t[1] + s[1]], [0, 0]);
export const matchPoints = sumSets;
export const wonMatch = won;
const seasonPoints = (m: Match) => m.season_sets!.reduce<[number, number]>((t, s) => [t[0] + s[0], t[1] + s[1]], [0, 0]);

export const seasonTitle = (played: number, left: number) => bi(`${played} сыграно, ${left} впереди`, `${played} played, ${left} to go`);

export function seasonSets(matches: Match[]) {
  const [closeWon, closeLost] = model.season_analysis.records.all.close_sets;
  const heavy = matches.flatMap(m => m.season_sets!).filter(([a, b]) => b - a >= HEAVY).length;
  const first = !(closeWon + closeLost) ? bi('Близких сетов ещё не было', 'No close sets yet') : closeWon > closeLost ? bi('Близкие сеты берём', 'We win close sets') : closeWon < closeLost ? bi('Близкие сеты чаще отдаём', 'We lose more close sets than we win')
    : bi('Близкие сеты делим поровну', 'We split the close sets');
  const unlucky = matches.filter(m => !won(m) && seasonPoints(m)[0] > seasonPoints(m)[1]).at(-1);
  const facts = [bi(`Сеты с разницей до ${CLOSE} очков: ${closeWon} выиграли, ${closeLost} проиграли.`, `Sets decided by ${CLOSE} points or fewer: ${closeWon} won, ${closeLost} lost.`)];
  if (unlucky) {
    const d = date(unlucky.date).short, p = score(seasonPoints(unlucky)), s = score(unlucky.result!), name = short(unlucky.opponent);
    facts.push(bi(`Самый обидный матч: ${name}, ${d.ru}. Набрали больше очков, ${p}, и проиграли ${s}.`, `The unlucky one: ${name}, ${d.en}. We scored more points, ${p}, and lost ${s}.`));
  }
  return {
    title: heavy ? bi(`${first.ru}, крупных поражений в сетах: ${heavy}`, `${first.en}, and lost ${en(heavy, 'set')} by ${HEAVY} or more`) : first,
    text: bi(facts.map(f => f.ru).join(' '), facts.map(f => f.en).join(' ')),
  };
}

/** What a visitor finds behind a played match. */
export function matchDepth(m: Match) {
  if (m.state === 'score_only') return bi('Только счёт: записи нет', 'Score only: no video');
  if (!m.review) return bi('Статистика есть, разбора пока нет', 'Statistics only, no review yet');
  if (m.state === 'restricted') return bi('Разбор без процентов: запись неполная', 'Review without rates: video is incomplete');
  return m.analysis.players?.rated_actions ? bi('Полный разбор', 'Full review') : bi('Разбор без игроков', 'Review without players');
}

export const meetingsBefore = (m: Match) => model.matches.filter(x => !x.withdrawn && x.season === m.season && x.opponent === m.opponent && x.result && x.date < m.date);
export const meetingAfter = (m: Match) => model.matches.find(x => x.season === m.season && x.opponent === m.opponent && !x.result && x.date > m.date);

export function comingUp(m: Match) {
  const before = meetingsBefore(m).at(-1), d = model.league.opponents[m.opponent]?.difficulty;
  const last = before ? bi(`В прошлый раз ${score(before.result!)}`, `Last time ${score(before.result!)}`) : bi('Ещё не играли', 'Not played yet');
  return d == null ? last : bi(`${last.ru} · сложность ${difficulty(d).ru}`, `${last.en} · difficulty ${difficulty(d).en}`);
}
export const difficulty = (d: number) => bi(`${d.toFixed(1).replace('.', ',')}/10`, `${d.toFixed(1)}/10`);

export const matchQuestion = (m: Match) => (won(m) ? bi('Почему выиграли?', 'Why did we win?') : bi('Почему проиграли?', 'Why did we lose?'));

const theirs = (r: { won: number; attempts: number }) => ({ won: r.attempts - r.won, attempts: r.attempts });
export function overviewTitle(m: Match) {
  const headline = m.review?.editorial.hero.headline;
  if (headline) return headline as Text;
  const rates = m.analysis.rates, [a, b] = sumSets(m);
  if (rates?.sideout?.attempts && rates?.breakpoint?.attempts) {
    const us = rate(rates.sideout), them = rate(theirs(rates.breakpoint));
    const diff = rates.sideout.won / rates.sideout.attempts - (1 - rates.breakpoint.won / rates.breakpoint.attempts);
    if (Math.abs(diff) < 0.02) return bi('На приёме обе команды выигрывали одинаково часто', 'Both teams won equally often on receive');
    return diff < 0 ? bi(`Соперник чаще выигрывал на приёме: ${them} против ${us}`, `They won more on receive: ${them} to our ${us}`)
      : bi(`Мы чаще выигрывали на приёме: ${us} против ${them}`, `We won more on receive: ${us} to their ${them}`);
  }
  if (a > b && !won(m)) return bi('Набрали больше очков, но проиграли', 'We scored more points but lost');
  return bi(`По очкам ${a}–${b}`, `${a}–${b} on points`);
}

export function comparison(m: Match) {
  const before = meetingsBefore(m).at(-1);
  if (!before) return null;
  const margin = (x: Match) => sumSets(x)[0] - sumSets(x)[1], was = margin(before), now = margin(m), s = (n: number) => (n > 0 ? `+${n}` : n < 0 ? `−${-n}` : '0');
  const title = now > was ? bi(`Да: разница ${s(was)} стала ${s(now)}`, `Yes: the margin went from ${s(was)} to ${s(now)}`)
    : now < was ? bi(`Нет: разница ${s(was)} стала ${s(now)}`, `No: the margin went from ${s(was)} to ${s(now)}`)
    : bi(`Так же: разница снова ${s(now)}`, `The same: the margin is ${s(now)} again`);
  return { before, title, was, now };
}

export function restrictedNote(m: Match) {
  const a = m.analysis, partial = a.sets.filter((s: any) => s.logged < s.expected).map((s: any) => s.number).join(', ');
  const board = a.sets.some((s: any) => s.flow.unlogged.some((g: any) => g.board.length));
  return bi(`На записи ${a.logged} из ${ru(a.expected, 'розыгрыша', 'розыгрышей', 'розыгрышей')}${partial ? `, неполные сеты: ${partial}` : ''}.${board ? ' Недостающий ход счёта взят с табло и показан пунктиром.' : ''}`,
    `The video has ${a.logged} of ${en(a.expected, 'rally', 'rallies')}${partial ? `, incomplete sets: ${partial}` : ''}.${board ? ' The missing score flow comes from the scoreboard and is dashed.' : ''}`);
}

export function playersTitle(n: number, enough: number) {
  const r = `${ru(n, 'действие', 'действия', 'действий')}`, e = en(n, 'action');
  if (!n) return bi('Действия видны, но оценить их нельзя', 'Actions were seen, but none can be rated');
  return n < enough ? bi(`Только ${r}: выводы делать рано`, `Only ${e}: too early to judge`) : bi(`Оценено ${r}`, `${e} rated`);
}

/** Set scores alone: what they say and nothing more. */
export function scoreOnlyLede(m: Match) {
  const lost = m.sets!.filter(([a, b]) => a < b), taken = m.sets!.length - lost.length, far = lost.filter(([a, b]) => b - a >= 6).length;
  const r = [`Взяли ${ru(taken, 'сет', 'сета', 'сетов')}, отдали ${lost.length}`], e = [`We won ${en(taken, 'set')} and lost ${lost.length}`];
  if (far) { r.push(`из них с разницей 6+: ${far}`); e.push(`${far} of them by 6 or more`); }
  return bi(`Записи нет, поэтому знаем только счёт. ${r.join(', ')}.`, `There is no video, so we only know the score. ${e.join(', ')}.`);
}

export function previewLede(m: Match) {
  const them = model.league.standings.find(t => t.team === m.opponent);
  if (!them) return null;
  const near = Math.abs(them.pos - us.pos) === 1;
  return bi(`${near ? 'Сосед по таблице' : `Соперник на ${them.pos}-м месте`}: ${points(them.points).ru} за ${ru(them.played, 'матч', 'матча', 'матчей')}, у нас ${us.points} за ${us.played}.`,
    `${near ? 'Our neighbour in the table' : `They are in place ${them.pos}`}: ${points(them.points).en} from ${en(them.played, 'match', 'matches')}, we have ${us.points} from ${us.played}.`);
}

export function setsTitle(ours: any[], other: any[]) {
  const rows = ours.map(o => ({ ...o, them: other.find(t => t.number === o.number) })).filter(r => r.played >= 3 && r.them?.played >= 3)
    .map(r => ({ ...r, edge: r.wins / r.played - r.them.wins / r.them.played })).sort((a, b) => b.edge - a.edge);
  const best = rows[0];
  if (!best) return bi('Данных пока мало', 'Not enough sets yet');
  const n = best.number;
  return bi(`${cap(NTH_RU[n])} сет: мы берём ${best.wins} из ${best.played}, они ${best.them.wins} из ${best.them.played}`,
    `Set ${n}: we win ${best.wins} of ${best.played}, they win ${best.them.wins} of ${best.them.played}`);
}

export function outcomeTitle(outcomes: any[]) {
  const worst = Math.max(...outcomes.filter(o => o.result[0] > o.result[1]).map(o => o.place[1]));
  return bi(`С победой будем не ниже ${worst}-го места`, `A win keeps us in place ${worst} or higher`);
}

export function lastTimeTitle(m: Match) {
  const at = whereSentence(m), s = score(m.result!);
  return bi(`${won(m) ? 'Выиграли' : 'Проиграли'} ${s} ${at.ru}`, `We ${won(m) ? 'won' : 'lost'} ${s} ${at.en}`);
}

/** A short news text about a result, from Nevobo facts only. */
export function newsItem(m: Match): { title: Text; body: Text } {
  const at = whereSentence(m), s = score(m.result!), name = short(m.opponent), close = Math.abs(m.result![0] - m.result![1]) === 1;
  const title = won(m) ? bi(`Победа ${s}: ${name}`, `${s} win against ${name}`) : bi(`Поражение ${s}: ${name}`, `${s} defeat to ${name}`);
  const last = m.nevobo_sets?.at(-1); // Nevobo can publish a result before its set scores
  const end = close && last ? bi(` Всё решил последний сет, ${score(last)}.`, ` The last set decided it, ${score(last)}.`)
    : m.result!.includes(0) ? bi(won(m) ? ' Взяли все сеты.' : ' Соперник взял все сеты.', won(m) ? ' We took every set.' : ' They took every set.') : bi('');
  return { title, body: bi(`Сыграли ${at.ru} и ${won(m) ? 'выиграли' : 'уступили'} со счётом ${s}.${end.ru}`, `We played ${at.en} and ${won(m) ? 'won' : 'lost'} ${s}.${end.en}`) };
}

// --- training --------------------------------------------------------------------

export function trainKicker(next?: Match) {
  if (!next) return bi('Без матча впереди', 'No match ahead');
  const d = date(next.date).long, name = short(next.opponent);
  return model.home.match_week ? bi(`Игровая неделя, ${name}, ${d.ru}`, `Match week, ${name}, ${d.en}`) : bi(`До матча ${d.ru}, ${name}`, `Until the match on ${d.en}, ${name}`);
}

const POINTS_RU = (n: number) => (n % 10 === 1 && n % 100 !== 11 ? 'пункта' : 'пунктов');
/** Whole percentage points still missing; zero or less means the target is met. */
export const missing = (r: { won: number; attempts: number }, target: number) => {
  const gap = target - (100 * r.won) / r.attempts;
  return gap > 0 ? Math.max(1, Math.round(gap)) : 0;
};
export function targetTitle(r: { won: number; attempts: number }, target: number) {
  const n = missing(r, target);
  return n ? bi(`До цели на приёме не хватает ${n} ${POINTS_RU(n)}`, `${n} ${n === 1 ? 'point' : 'points'} short of the target on receive`)
    : bi('Цель на приёме достигнута', 'The target on receive is met');
}
/** An incomplete video can hide a longer run, so a short one there is unknown, not a success. */
export function runsTitle(runs: { length: number; incomplete: boolean }[], limit: number) {
  const short = runs.filter(r => r.length <= limit), held = short.filter(r => !r.incomplete).length, open = short.length - held;
  if (!short.length) return bi(`Ни разу не удержали соперника на ${limit} очках подряд`, `We have never held an opponent to ${limit} in a row`);
  const unknown = open ? bi(`, ещё в ${open} запись неполная`, `, ${open} more ${open === 1 ? 'has' : 'have'} incomplete video`) : bi('');
  return bi(`Серии до ${limit} очков: подтверждено в ${held} из ${runs.length} матчей${unknown.ru}`, `Runs held to ${limit}: confirmed in ${held} of ${runs.length} matches${unknown.en}`);
}

// --- league ----------------------------------------------------------------------

const weAre = (n: number) => bi(WE_ARE_RU[n - 1] ?? `на ${n}-м месте`, NTH_EN[n - 1] ?? `number ${n}`);

export function leagueTitle() {
  const table = model.league.standings, first = Math.max(1, us.pos - 2), last = Math.min(table.length, us.pos + 2);
  const at = (pos: number) => table.find(t => t.pos === pos)!.points, gap = at(first) - at(last), w = weAre(us.pos);
  return bi(`${cap(w.ru)}. С ${first}-го по ${last}-е место ${points(gap).ru}`, `${cap(w.en)}. ${cap(points(gap).en)} cover places ${first} to ${last}`);
}

export function standingTitle() {
  const a = weAre(us.pos), b = weAre(us.ppm_rank);
  return us.pos === us.ppm_rank ? bi(`${cap(a.ru)} и по очкам, и по очкам за матч`, `${cap(a.en)} on points and on points per match`)
    : bi(`По очкам ${a.ru}, по очкам за матч ${b.ru}`, `${cap(a.en)} on points, ${b.en} on points per match`);
}

/** Points per match we need for a better place, if every rival keeps its own pace. */
export function climbTitle(left: number) {
  const rivals = model.league.standings.filter(t => !t.is_ours).map(t => model.league.projected[t.team]).sort((a: number, b: number) => b - a);
  if (!left) return bi('Все наши матчи сыграны', 'All our matches are played');
  for (let place = Math.max(1, us.pos - 2); place <= rivals.length; place++) {
    const need = (rivals[place - 1] - us.points) / left;
    if (need > 5) continue;
    if (need <= us.ppm) return bi(`Наш темп уже даёт ${place}-е место`, `Our pace is already enough for place ${place}`);
    const n = Math.ceil(need * 10) / 10;
    return bi(`Для ${place}-го места нужно ${n.toFixed(1).replace('.', ',')} очка за матч`, `Place ${place} needs ${n.toFixed(1)} points per match`);
  }
  return bi('Выше подняться уже не получится', 'We can no longer climb');
}

// --- team and players --------------------------------------------------------------

export function teamTitle() {
  const r = model.season_analysis.records.all, n = r.match_ids.length, all = r.points[0] + r.points[1];
  const share = `${Math.round((100 * r.points[0]) / all)}%`;
  return bi(`${share} очков и ${ru(r.wins, 'победа', 'победы', 'побед')} из ${n}`, `${share} of the points and ${en(r.wins, 'win')} from ${n}`);
}
export function teamLede() {
  const r = model.season_analysis.records.all, [a, b] = r.close_sets;
  return bi(`Очки в играх ${score(r.points)}. Сеты с разницей до ${CLOSE} очков: ${a} выиграли, ${b} проиграли.`, `Points in play ${score(r.points)}. Sets decided by ${CLOSE} points or fewer: ${a} won, ${b} lost.`);
}
export function trendTitle() {
  const t = model.season_analysis.trend;
  return { down: bi('На приёме и на подаче пока хуже, чем раньше', 'We win less on receive and on serve than before'), up: bi('На приёме и на подаче играем лучше', 'We win more on receive and on serve than before'),
    unclear: bi('Явного движения пока нет', 'No clear movement yet'), none: bi('Для тренда мало записей', 'Too few recordings for a trend') }[(t?.direction ?? 'none') as 'down' | 'up' | 'unclear' | 'none'];
}
export function setNumbersTitle() {
  const rows = model.season_analysis.by_set.filter((s: any) => s.played >= 3).sort((a: any, b: any) => b.wins / b.played - a.wins / a.played);
  if (rows.length < 2) return bi('Сетов пока мало', 'Not enough sets yet');
  const best = rows[0].number, worst = rows.at(-1).number;
  return bi(`Лучший сет ${NTH_RU[best]}, самый слабый ${NTH_RU[worst]}`, `Set ${best} is our best, set ${worst} our weakest`);
}
export function heavyLosses(matches: Match[]) {
  return matches.flatMap(m => m.season_sets!.filter(([a, b]) => b - a >= HEAVY).map(s => `${short(m.opponent)} ${score(s)}`)).join(', ');
}
/** Do sets follow whoever reaches 8 first? Needs ten sets, both cases, and a clear difference. */
export function firstToEight() {
  const { us: a, them: b } = model.season_analysis.first_to_8;
  if (a.attempts + b.attempts < 10 || !a.attempts || !b.attempts || a.won / a.attempts - b.won / b.attempts < 0.4) return null;
  return bi(`По всем записям: мы первыми набрали 8 в ${ru(a.attempts, 'сете', 'сетах', 'сетах')} и выиграли ${a.won}. Соперник был первым в ${b.attempts}, и мы выиграли ${b.won}. Отчасти это логично: эти 8 очков идут в счёт сета.`,
    `In all recordings, we reached 8 first in ${en(a.attempts, 'set')} and won ${a.won}. They were first in ${b.attempts}, and we won ${b.won}. Part of that is natural: those 8 points count towards the set.`);
}
export function phasesTitle() {
  if (firstToEight()) return bi('Кто первым набирает\u00a08, тот обычно берёт сет', 'Whoever reaches\u00a08 first usually wins the set');
  if (Object.values<any>(model.season_analysis.phases).some(p => !p.sideout.attempts)) return bi('Данных пока мало', 'Not enough data yet');
  const share = (k: string) => { const r = model.season_analysis.phases[k].sideout; return (100 * r.won) / r.attempts; };
  const names = { opening: bi('в начале', 'early'), middle: bi('в середине', 'mid-set'), closing: bi('в концовке', 'late') };
  const sorted = (Object.keys(names) as (keyof typeof names)[]).sort((a, b) => share(b) - share(a)), gap = share(sorted[0]) - share(sorted[2]);
  return gap < 6 ? bi('На приёме играем ровно весь сет', 'We receive steadily through the set')
    : bi(`На приёме лучше всего ${names[sorted[0]].ru}, хуже ${names[sorted[2]].ru}`, `We receive best ${names[sorted[0]].en}, worst ${names[sorted[2]].en}`);
}

/** Rotations by points won minus points lost, best first. Ten points at least. */
function rotationBalance(rotations: Record<string, any>) {
  return Object.entries(rotations).filter(([, r]) => r).map(([name, r]) => {
    const won = r.sideout.won + r.breakpoint.won, all = r.sideout.attempts + r.breakpoint.attempts;
    return { n: name.slice(1), won, lost: all - won, net: 2 * won - all, all };
  }).filter(r => r.all >= 10).sort((a, b) => b.net - a.net);
}
export function rotationTitle(rotations: Record<string, any>) {
  const rows = rotationBalance(rotations), best = rows[0], worst = rows.at(-1)!;
  if (rows.length < 2 || best.net === worst.net) return bi('Очков пока мало', 'Not enough points yet');
  return bi(`Лучшая расстановка №${best.n}, худшая №${worst.n}`, `Rotation ${best.n} is our best, rotation ${worst.n} our worst`);
}
const FEW_MATCHES = 5;
export function rotationText(rotations: Record<string, any>, matches: number) {
  const rows = rotationBalance(rotations), best = rows[0], worst = rows.at(-1)!;
  if (rows.length < 2 || best.net === worst.net) return null;
  const caution = matches === 1 ? bi(' За один матч разница может быть случайной.', ' Over one match the difference may be chance.')
    : matches < FEW_MATCHES ? bi(` Это только ${ru(matches, 'матч', 'матча', 'матчей')}, разница может быть случайной.`, ` That is only ${en(matches, 'match', 'matches')}, so the difference may be chance.`) : bi('');
  return bi(`В №${best.n} выиграли ${ru(best.won, 'очко', 'очка', 'очков')} и проиграли ${best.lost}, в №${worst.n} выиграли ${worst.won} и проиграли ${worst.lost}.${caution.ru}`,
    `Rotation ${best.n} won ${en(best.won, 'point')} and lost ${best.lost}; rotation ${worst.n} won ${worst.won} and lost ${worst.lost}.${caution.en}`);
}

// --- why we lost a set ---------------------------------------------------------------

const list = (parts: string[], and: string) => (parts.length > 1 ? `${parts.slice(0, -1).join(', ')} ${and} ${parts.at(-1)}` : parts[0]);
const joinRu = (parts: string[]) => list(parts, 'и'), joinEn = (parts: string[]) => list(parts, 'and');
/** One reason from site_model.set_reasons: a short name and the plain fact behind it. */
export function reasonText(r: any): { title: Text; body: Text } {
  if (r.kind === 'run') {
    const from = r.runs.map((x: any) => score(x.before)), open = r.runs.some((x: any) => x.lower_bound);
    const n = ru(r.length, 'очко', 'очка', 'очков'), e = en(r.length, 'point');
    if (from.length > 1) return { title: bi('Серии соперника', 'Their runs'), body: bi(`При ${joinRu(from)} отдали по ${n} подряд.`, `At ${joinEn(from)} we lost ${e} in a row each time.`) };
    const more = open ? bi('не меньше ', 'at least ') : bi('');
    return { title: bi('Серия соперника', 'Their run'), body: r.runs[0].before.join() === '0,0'
      ? bi(`Начали сет с ${score(r.runs[0].after)}.`, `We started the set ${score(r.runs[0].after)}.`)
      : bi(`При ${from[0]} отдали ${more.ru}${n} подряд.`, `At ${from[0]} we lost ${more.en}${e} in a row.`) };
  }
  if (r.kind === 'rotation') {
    const all = r.rotations.map((x: any) => x.name.slice(1)), one = all.length === 1;
    return { title: one ? bi(`Расстановка №${all[0]}`, `Rotation ${all[0]}`) : bi(`Расстановки №${joinRu(all)}`, `Rotations ${joinEn(all)}`),
      body: one ? bi(`Выиграли ${ru(r.rotations[0].won, 'очко', 'очка', 'очков')}, проиграли ${r.rotations[0].lost}.`, `Won ${en(r.rotations[0].won, 'point')}, lost ${r.rotations[0].lost}.`)
        : bi(`В каждой проиграли на ${ru(r.deficit, 'очко', 'очка', 'очков')} больше, чем выиграли.`, `Lost ${en(r.deficit, 'point')} more than we won in each.`) };
  }
  const [title, where] = r.kind === 'receive' ? [bi('Приём', 'Receiving'), bi('На подаче соперника', 'On their serve')] : [bi('Своя подача', 'Our serve'), bi('На своей подаче', 'On our serve')];
  return { title, body: bi(`${where.ru} выиграли ${r.won} из ${r.attempts}. Обычно выиграли бы около ${r.usual}.`, `${where.en} we won ${r.won} of ${r.attempts}. We would usually win about ${r.usual}.`) };
}
export const noReason = (video: 'none' | 'partial' | 'full') => ({
  none: bi('Этого сета нет на записи.', 'This set is not on the video.'),
  partial: bi('Запись неполная, причину не называем.', 'The video is incomplete, so we name no reason.'),
  full: bi('Одной явной причины нет: уступали понемногу весь сет.', 'No single clear reason: we lost ground little by little.'),
}[video]);

// --- weeks -------------------------------------------------------------------------

export function placesTitle(weeks: { number: number; pos: number }[]) {
  const now = weeks.at(-1)!, best = weeks.reduce((a, b) => (b.pos <= a.pos ? b : a));
  return best.pos === now.pos ? bi(`Сейчас ${now.pos}-е место, лучшее за сезон`, `Place ${now.pos} now, our best this season`)
    : bi(`Сейчас ${now.pos}-е место, лучшее было ${best.pos}-е на неделе ${best.number}`, `Place ${now.pos} now, our best was ${best.pos} in week ${best.number}`);
}
/** "Next Match Briefing · vs MOVE HS 3" keeps its second half: the section already names the first. */
export function briefingTitle(title?: Text) {
  if (!title) return bi('План на матч', 'The match plan');
  const t = both(title), cut = (s: string) => cap(s.split(' · ').slice(1).join(' · ') || s);
  return bi(cut(t.ru), cut(t.en));
}
