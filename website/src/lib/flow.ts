// Geometry of the score charts. Points come from the model; gaps are never bridged by a solid line.
type P = [number, number];
interface Flow { segments: P[][]; unlogged: { from: P; to: P; board: P[][] }[] }
interface Box { x: (total: number) => number; zero: number; unit: number }

const sum = (p: P) => p[0] + p[1], lead = (p: P) => p[0] - p[1];
const r = (n: number) => Math.round(n * 10) / 10;
export const leads = (f: Flow) => [0, ...f.segments.flat().map(lead), ...f.unlogged.flatMap(g => [g.from, g.to, ...g.board.flat()]).map(lead)];
/** Multiples of five inside the range, without zero. */
export const grid = (min: number, max: number) =>
  Array.from({ length: Math.floor((max - min) / 5) + 2 }, (_, i) => (Math.ceil(min / 5) + i) * 5).filter(v => v && v >= min && v <= max);

export function paths(f: Flow, { x, zero, unit }: Box) {
  const at = (p: P, v = lead(p)) => `${r(x(sum(p)))},${r(zero - v * unit)}`;
  const area = (s: P[], clip: (v: number) => number) =>
    [`${r(x(sum(s[0])))},${r(zero)}`, ...s.map(p => at(p, clip(lead(p)))), `${r(x(sum(s.at(-1)!)))},${r(zero)}`].join(' ');
  return {
    lines: f.segments.map(s => s.map(p => at(p)).join(' ')),
    up: f.segments.map(s => area(s, v => Math.max(v, 0))),
    down: f.segments.map(s => area(s, v => Math.min(v, 0))),
    gaps: f.unlogged.map(g => ({ x: r(x(sum(g.from))), width: r(x(sum(g.to)) - x(sum(g.from))) })),
    board: f.unlogged.flatMap(g => g.board).filter(b => b.length > 1).map(b => b.map(p => at(p)).join(' ')),
  };
}
export const total = (score: P) => sum(score);
