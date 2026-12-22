import type { Rate, Text } from './model';
import { href } from './routes';

export const bi = (ru: string | number, en: string | number = ru) => ({ ru: String(ru), en: String(en) });
export const both = (text: Text) => (typeof text === 'string' ? bi(text) : text);
export const cap = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/** Russian plural: 1 очко, 2 очка, 5 очков. */
export function ru(n: number, one: string, few: string, many: string) {
  const d = Math.abs(n) % 100, u = d % 10;
  return `${n}\u00a0${d > 10 && d < 20 ? many : u === 1 ? one : u > 1 && u < 5 ? few : many}`;
}
export const en = (n: number, one: string, many = `${one}s`) => `${n}\u00a0${n === 1 ? one : many}`;
export const points = (n: number) => bi(ru(n, 'очко', 'очка', 'очков'), en(n, 'point'));

export const percent = (r: Rate) => `${Math.round((100 * r.won) / r.attempts)}%`;
/** A percentage never stands without its counts. */
export const rate = (r: Rate) => `${percent(r)} (${r.won}/${r.attempts})`;
export const signed = (n: number) => (n > 0 ? `+${n}` : n < 0 ? `−${-n}` : '0');
export const score = (s: [number, number]) => `${s[0]}–${s[1]}`;

const MONTH = {
  ru: ['января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря'],
  ruShort: ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек'],
  en: ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'],
};
const DAY = {
  ru: ['воскресенье', 'понедельник', 'вторник', 'среда', 'четверг', 'пятница', 'суббота'],
  ruOn: ['в воскресенье', 'в понедельник', 'во вторник', 'в среду', 'в четверг', 'в пятницу', 'в субботу'],
  ruShort: ['вс', 'пн', 'вт', 'ср', 'чт', 'пт', 'сб'],
  en: ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
};
/** Dates in the data carry Dutch local time, so the text is read as written. */
export function date(iso: string) {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number);
  const w = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
  return {
    day: d, time: iso.slice(11, 16),
    long: bi(`${d}\u00a0${MONTH.ru[m - 1]}`, `${d}\u00a0${MONTH.en[m - 1]}`),
    short: bi(`${d}\u00a0${MONTH.ruShort[m - 1]}`, `${d}\u00a0${MONTH.en[m - 1].slice(0, 3)}`),
    month: bi(MONTH.ruShort[m - 1], MONTH.en[m - 1].slice(0, 3)),
    weekday: bi(DAY.ru[w], DAY.en[w]), on: bi(DAY.ruOn[w], `on ${DAY.en[w]}`),
    weekdayShort: bi(DAY.ruShort[w], DAY.en[w].slice(0, 3)),
  };
}
/** A UTC timestamp as Dutch local time in the shape date() reads. */
export const local = (iso: string) =>
  new Date(iso).toLocaleString('sv-SE', { timeZone: 'Europe/Amsterdam' }).replace(' ', 'T');

const club = (team: string) => team.replace(/^(?:vc|vv|the)\s+/i, '').replace(/\s+HS\s+\d+$/, '');
const number = (team: string) => team.match(/\d+$/)?.[0] ?? '';
/** "vc De Where HS 4" is "De Where 4". */
export const short = (team: string) => `${club(team)} ${number(team)}`.trim();
/** Shortest clear label within a list: MOVE, DW 3 when De Where has two teams, HS 8 for our own club. */
export function tiny(team: string, all: string[], ours: string) {
  const name = club(team);
  if (name === club(ours)) return `HS ${number(team)}`;
  if (all.filter(t => club(t) === name).length === 1) return name;
  const words = name.split(' ');
  return `${words.length > 1 ? words.map(w => w[0]).join('') : name} ${number(team)}`;
}

const escape = (s: string) => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!);
/** Inline marks of report text: `code`, [label](link), **bold**. Same grammar as report_blocks.py. */
export function inline(text: string): string {
  let out = '', at = 0;
  for (const m of text.matchAll(/`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)|\*\*(.+?)\*\*/g)) {
    out += escape(text.slice(at, m.index));
    if (m[1] !== undefined) out += `<b class="n">${escape(m[1])}</b>`;
    else if (m[2] !== undefined) {
      const link = href(m[3]);
      out += link ? `<a href="${escape(link)}">${inline(m[2])}</a>` : inline(m[2]);
    } else out += `<strong>${inline(m[4])}</strong>`;
    at = m.index + m[0].length;
  }
  return out + escape(text.slice(at));
}

/** "21 – 27 дек" or "30 ноя – 6 дек". */
export function range(from: string, to: string) {
  const a = date(from), b = date(to);
  const start = a.month.en === b.month.en ? bi(a.day) : a.short;
  return bi(`${start.ru} – ${b.short.ru}`, `${start.en} – ${b.short.en}`);
}
