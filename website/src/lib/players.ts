import { model, type Text } from './model';
import type { SetStats } from './stats';
import { bi } from './text';

/** Sample sizes below which a percentage says nothing. */
export const MIN_SKILL = 10, MIN_RATE = 5, MIN_MATCH = 50;

export const ROLES: [string, Text][] = [
  ['setter', bi('Связующий', 'Setter')], ['libero', bi('Либеро', 'Libero')], ['outside', bi('Доигровщик', 'Outside hitter')],
  ['opposite', bi('Диагональный', 'Opposite')], ['middle', bi('Центральный', 'Middle blocker')], ['unlisted', bi('Роль не указана', 'Role not listed')],
];
export const roleName = (role: string) => ROLES.find(([key]) => key === role)![1];
export const playerOf = (shirt: number) => model.players.find((p: any) => p.number === shirt || p.also.includes(shirt));
const order = (shirt: number) => ROLES.findIndex(([key]) => key === playerOf(shirt).role);
export const byRole = (a: { number: number }, b: { number: number }) => order(a.number) - order(b.number) || a.number - b.number;

/** The line-up used most in these sets, for the rotation court. */
export function mainLineup(sets: SetStats[]) {
  const count = new Map<string, number>(), all = sets.reduce((n, s) => n + s.court, 0);
  for (const s of sets) for (const l of s.lineups) { const key = JSON.stringify(l.shirts); count.set(key, (count.get(key) ?? 0) + l.rallies); }
  const [key, rallies] = [...count].sort((a, b) => b[1] - a[1])[0] ?? [];
  return key ? { shirts: JSON.parse(key) as Record<string, number | null>, rallies: rallies!, all } : null;
}

interface Skill { name: Text; share?: { text: Text; count: (s: any) => number }; good?: Text; play?: Text; bad?: Text }
/** The dots of a skill: rated actions, or for attack and block every tagged one, because those tags are counts and never a rate. */
export function dots(s: any): { good: number; play: number; bad: number; rated: number } {
  if (!s.counted) return s;
  const [good, play, bad] = s.counted;
  return { good, play, bad, rated: good + play + bad };
}
/** Names of the three dots of each skill. A skill without a share gets no percentage. */
export const SKILLS: Record<string, Skill> = {
  serve: { name: bi('Подача', 'Serve'), share: { text: bi('подач в игру', 'serves in play'), count: s => s.good + s.play }, good: bi('эйс', 'ace'), play: bi('в игру', 'in play'), bad: bi('ошибка', 'error') },
  reception: { name: bi('Приём', 'Reception'), share: { text: bi('чисто', 'clean'), count: s => s.good }, good: bi('чисто', 'clean'), play: bi('сложно', 'difficult'), bad: bi('ошибка', 'error') },
  attack: { name: bi('Атака', 'Attack'), good: bi('очко', 'kill'), play: bi('в игре', 'in play'), bad: bi('ошибка или блок', 'error or blocked') },
  set: { name: bi('Передача', 'Set'), share: { text: bi('удобно', 'playable'), count: s => s.good }, good: bi('удобно', 'playable'), play: bi('с трудом', 'limited'), bad: bi('ошибка', 'error') },
  block: { name: bi('Блок', 'Block'), good: bi('очко', 'point'), play: bi('касание', 'touch'), bad: bi('ошибка', 'error') },
  dig: { name: bi('Защита', 'Dig'), share: { text: bi('под контролем', 'controlled'), count: s => s.good }, good: bi('под контролем', 'controlled'), play: bi('в игре', 'in play'), bad: bi('ошибка', 'error') },
};
