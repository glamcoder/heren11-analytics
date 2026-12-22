import { model, type Text } from './model';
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

interface Skill { name: Text; share?: { text: Text; count: (s: any) => number }; good?: Text; play?: Text; bad?: Text }
/** Names of the three dots of each skill. A skill without a share is observed only. */
export const SKILLS: Record<string, Skill> = {
  serve: { name: bi('Подача', 'Serve'), share: { text: bi('подач в игру', 'serves in play'), count: s => s.good + s.play }, good: bi('эйс', 'ace'), play: bi('в игру', 'in play'), bad: bi('ошибка', 'error') },
  reception: { name: bi('Приём', 'Reception'), share: { text: bi('чисто', 'clean'), count: s => s.good }, good: bi('чисто', 'clean'), play: bi('сложно', 'difficult'), bad: bi('ошибка', 'error') },
  attack: { name: bi('Атака', 'Attack'), share: { text: bi('очко', 'kill'), count: s => s.good }, good: bi('очко', 'kill'), play: bi('в игре', 'in play'), bad: bi('ошибка или блок', 'error or blocked') },
  set: { name: bi('Передача', 'Set'), share: { text: bi('удобно', 'playable'), count: s => s.good }, good: bi('удобно', 'playable'), play: bi('с трудом', 'limited'), bad: bi('ошибка', 'error') },
  block: { name: bi('Блок', 'Block') },
  dig: { name: bi('Защита', 'Dig'), share: { text: bi('под контролем', 'controlled'), count: s => s.good }, good: bi('под контролем', 'controlled'), play: bi('в игре', 'in play'), bad: bi('ошибка', 'error') },
};
