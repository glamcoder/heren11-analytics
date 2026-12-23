// What to do next: the short plan of the newest report. Reports without one give the match card, else
// their priorities, else the last courtside card.
import { planQuestion } from './answers';
import { matchById, model } from './model';

const { home, card } = model;
const week = model.weeks.find(w => w.slug === home.latest_week);
const priorities = week?.plan.priorities ?? [];
const simple: any[] = week?.plan.simple ?? [];
const day = matchById(home.next_match_id)?.date.slice(0, 10);
/** True when the plan was written for the match of this week. */
export const planReady: boolean = home.match_week && (simple.length ? !!day && week!.monday <= day && day <= week!.sunday : !!card?.for_next_match);
const useCard = !simple.length && (planReady || !priorities.length);
export const planItems: any[] = simple.length ? simple.map(p => ({ title: p.action, body: p.why })) : useCard ? card?.items ?? [] : priorities;
/** Drills behind a short plan. Without one, the priorities are the plan. */
export const planShort = simple.length > 0;
export const planDrills: any[] = planShort ? priorities : [];
export const planOutlook: any[] = planReady ? week?.plan.outlook ?? [] : [];
export const weekNumber = (slug: string) => Number(slug.split('-w')[1]);
const source = useCard ? card?.source : { week: week?.slug };
export const planWeek: number | null = source?.week ? weekNumber(source.week) : null;
/** Match whose review the card comes from, when no weekly report has one. */
export const planMatch: string | null = source?.match_id ?? null;
export const planTitle = planQuestion(planItems.length, planReady, planWeek);
