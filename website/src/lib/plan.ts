// What to do next: the match plan, else the priorities of the newest report, else its courtside card.
import { planQuestion } from './answers';
import { model } from './model';

const { home, card } = model;
const week = model.weeks.find(w => w.slug === home.latest_week);
const priorities = week?.plan.priorities ?? [];
/** True when the courtside card was written for the match of this week. */
export const planReady: boolean = home.match_week && !!card?.for_next_match;
const useCard = planReady || !priorities.length;
export const planItems: any[] = useCard ? card?.items ?? [] : priorities;
export const planOutlook: any[] = planReady ? week?.plan.outlook ?? [] : [];
export const weekNumber = (slug: string) => Number(slug.split('-w')[1]);
const source = useCard ? card?.source : { week: week?.slug };
export const planWeek: number | null = source?.week ? weekNumber(source.week) : null;
/** Match whose review the card comes from, when no weekly report has one. */
export const planMatch: string | null = source?.match_id ?? null;
export const planTitle = planQuestion(planItems.length, planReady, planWeek);
