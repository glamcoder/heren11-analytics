// Adds up the counts per set from scripts/player_stats.py. No imports: the browser runs this file too.
export interface Bi { ru: string; en: string }
type Counts = Record<string, number>;
export interface SetStats {
  number: number; rallies: number; court: number; tagged: number; points: { won: Counts; lost: Counts }; lost_by: Counts;
  rotations: Record<string, { receive: [number, number]; serve: [number, number]; lost: Counts }>;
  roles: Record<string, Counts>; team: Counts; players: Record<string, Counts>; lineups: { shirts: Record<string, number | null>; rallies: number }[];
}
export interface MatchStats { id: string; sets: SetStats[] }
export interface Row { label: Bi | null; shirt?: string; cells: string[]; strong?: boolean }

const t = (ru: string, en: string): Bi => ({ ru, en });
const add = (rows: Counts[]) => rows.reduce<Counts>((sum, row) => {
  for (const [k, v] of Object.entries(row)) sum[k] = k === 'run' ? Math.max(sum[k] ?? 0, v) : (sum[k] ?? 0) + v;
  return sum;
}, {});
const signed = (n: number) => (n > 0 ? `+${n}` : n < 0 ? `−${-n}` : '0');
/** A percentage needs ten attempts, as everywhere on the site. */
const share = (n: number, all: number) => (all >= 10 ? `${n} (${Math.round((100 * n) / all)}%)` : String(n));
export const scored = (c: Counts) => (c.kill ?? 0) + (c.ace ?? 0) + (c.block ?? 0);
export const errors = (c: Counts) => (c.serve_error ?? 0) + (c.reception_error ?? 0) + (c.attack_error ?? 0) + (c.blocked ?? 0);

/** One line per player: all counters, and how many matches and sets the player was on court. */
export function playerTotals(matches: MatchStats[], set = 0) {
  const lines: Record<string, Counts[]> = {}, played: Record<string, Set<string>> = {};
  for (const m of matches) for (const s of m.sets) if (!set || s.number === set) for (const [shirt, line] of Object.entries(s.players)) {
    (lines[shirt] ??= []).push({ ...line, sets: line.on ? 1 : 0 });
    if (line.on) (played[shirt] ??= new Set()).add(m.id);
  }
  return Object.entries(lines).map(([shirt, rows]): { shirt: string; c: Counts } => ({ shirt, c: { ...add(rows), matches: played[shirt]?.size ?? 0 } }));
}
export const setsOf = (matches: MatchStats[], set = 0) => matches.flatMap(m => m.sets.filter(s => !set || s.number === set));
export const pointTotals = (sets: SetStats[]) => ({ won: add(sets.map(s => s.points.won)), lost: add(sets.map(s => s.points.lost)) });
export const teamTotals = (sets: SetStats[]) => add(sets.map(s => s.team));
export const rotationTotals = (sets: SetStats[]) => ['R1', 'R2', 'R3', 'R4', 'R5', 'R6'].map(name => {
  const cells = sets.map(s => s.rotations[name]).filter(Boolean), pair = (k: 'receive' | 'serve') => cells.reduce((x, c) => [x[0] + c[k][0], x[1] + c[k][1]], [0, 0]);
  const receive = pair('receive'), serve = pair('serve'), won = receive[0] + serve[0];
  return { name, receive, serve, won, lost: receive[1] + serve[1] - won, causes: add(cells.map(c => c.lost)) };
});

interface View { key: string; name: Bi; heads: Bi[]; note: Bi; /** season: every match, when `matches` is only a part of it; its team line stands below for comparison. */
  rows: (matches: MatchStats[], set: number, roles: Record<string, Bi>, season?: MatchStats[]) => Row[] }
const byPlayer = (heads: Bi[], used: (c: Counts) => number, sort: (c: Counts) => number, cells: (c: Counts, team: Counts) => string[], total?: (team: Counts) => string[]) => ({
  heads, rows: (matches: MatchStats[], set: number, _roles?: Record<string, Bi>, season?: MatchStats[]): Row[] => {
    const team = teamTotals(setsOf(matches, set));
    const rows: Row[] = playerTotals(matches, set).filter(p => used(p.c)).sort((a, b) => sort(b.c) - sort(a.c) || +a.shirt - +b.shirt).map(p => ({ label: null, shirt: p.shirt, cells: cells(p.c, team) }));
    return total && rows.length ? [...rows, { label: t('Команда', 'Team'), cells: total(team), strong: true }, ...(season ? [{ label: t('За сезон', 'Season'), cells: total(teamTotals(setsOf(season))), strong: true }] : [])] : rows;
  },
});
const attackCells = (c: Counts) => [c.attacks, c.kill, c.attack_error, c.blocked, c.continued, c.attacks - c.kill - c.attack_error - c.blocked - c.continued].map(String);

export const VIEWS: View[] = [
  { key: 'court', name: t('Время', 'Court time'),
    note: t('Очки + и − — выигранные и проигранные очки команды, пока игрок был на площадке. На это влияют все шестеро, не только он.', 'Points + and − are team points won and lost while the player was on court. All six players shape them, not just this one.'),
    ...byPlayer([t('Матчи', 'Matches'), t('Сеты', 'Sets'), t('Розыгрыши', 'Rallies'), t('Очки +', 'Points +'), t('Очки −', 'Points −'), t('Разница', 'Balance')],
      c => c.on, c => c.on, c => [String(c.matches), String(c.sets), String(c.on), String(c.won), String(c.lost), signed(c.won - c.lost)]) },
  { key: 'points', name: t('Вклад', 'Contribution'),
    note: t('Очки = атака + эйсы + блок. Ошибки = подача + приём + атака мимо или в блок. Считаем только то, что видно на записи.', 'Points = attack + aces + blocks. Errors = serve + reception + attacks out or blocked. We count only what the video shows.'),
    ...byPlayer([t('Очки', 'Points'), t('Атака', 'Attack'), t('Эйсы', 'Aces'), t('Блок', 'Block'), t('Ошибки', 'Errors'), t('Разница', 'Balance')],
      c => scored(c) + errors(c), c => scored(c), c => [String(scored(c)), String(c.kill), String(c.ace), String(c.block), String(errors(c)), signed(scored(c) - errors(c))],
      c => [String(scored(c)), String(c.kill), String(c.ace), String(c.block), String(errors(c)), signed(scored(c) - errors(c))]) },
  (() => {
    const players = byPlayer([t('Атак', 'Attacks'), t('Очко', 'Point'), t('Ошибка', 'Error'), t('В блок', 'Blocked'), t('Игра шла дальше', 'Play went on'), t('?', '?')], c => c.attacks, c => c.kill, attackCells);
    return { key: 'attack', name: t('Атака', 'Attack'), heads: players.heads,
      note: t('Процент не считаем: на записи отмечены в основном атаки, которыми закончился розыгрыш. «?»: по записи не видно, чем кончилась атака. Амплуа — по расстановке в этом сете.', 'No percentages: the tags mostly hold attacks that ended the rally. “?”: the video does not show how the attack ended. Roles follow the line-up of that set.'),
      rows: (matches: MatchStats[], set: number, roles: Record<string, Bi>) => {
        const sets = setsOf(matches, set), sums = Object.keys(roles).map(role => ({ role, c: add(sets.map(s => s.roles[role]).filter(Boolean)) })).filter(r => r.c.attacks);
        return [...players.rows(matches, set), ...sums.sort((a, b) => b.c.kill - a.c.kill).map(r => ({ label: roles[r.role], cells: attackCells(r.c), strong: true }))];
      } };
  })(),
  { key: 'serve', name: t('Подача', 'Serve'),
    note: t('«Очки подряд» — самая длинная серия выигранных очков на подаче этого игрока.', '“Points in a row” is the longest run of points won on this player’s serve.'),
    ...byPlayer([t('Подач', 'Serves'), t('Эйсы', 'Aces'), t('Ошибки', 'Errors'), t('Очки подряд', 'Points in a row')],
      c => c.serves, c => c.serves, c => [String(c.serves), String(c.ace), share(c.serve_error, c.serves), String(c.run)], c => [String(c.serves), String(c.ace), share(c.serve_error, c.serves), '']) },
  { key: 'reception', name: t('Приём', 'Reception'),
    note: t('Первая колонка — сколько подач пришло на игрока и какая это доля всех отмеченных приёмов. Чисто: мяч дошёл до места связующего у сетки.', 'The first column is how many serves came to the player, and the share of all tagged receptions. Clean: the ball reached the setter’s place at the net.'),
    ...byPlayer([t('Принял', 'Received'), t('Чисто', 'Clean'), t('Сложно', 'Difficult'), t('Ошибка', 'Error')],
      c => c.received, c => c.received, (c, team) => [share(c.received, team.received), share(c.clean, c.received), String(c.difficult), String(c.reception_error)],
      c => [String(c.received), share(c.clean, c.received), String(c.difficult), String(c.reception_error)]) },
  { key: 'rotations', name: t('Расстановки', 'Rotations'),
    heads: [t('Выиграли', 'Won'), t('Проиграли', 'Lost'), t('Наш приём', 'Our reception'), t('Наша атака', 'Our attack'), t('Наша подача', 'Our serve'), t('Их атака', 'Their attack'), t('Другое', 'Other')],
    note: t('После «Проиграли» — на чём потеряли эти очки. «Другое»: прочие ошибки и розыгрыши без известной причины.', 'After “Lost”: what cost those points. “Other” holds other errors and rallies without a known cause.'),
    rows: (matches, set) => rotationTotals(setsOf(matches, set)).filter(r => r.won + r.lost).map(r => ({ label: t(`№${r.name[1]}`, r.name),
      cells: [r.won, r.lost, r.causes.reception, r.causes.own_attack, r.causes.own_serve, r.causes.their_attack, r.causes.other + r.causes.unknown].map(String) })) },
];
