import { readFileSync } from 'node:fs';
import type { MatchStats, SetStats } from './stats';

// Written by scripts/site_model.py for this build. All data rules live there.
const path = process.env.HS11_SITE_MODEL;
if (!path) throw new Error('HS11_SITE_MODEL is not set. Run: npm run build --prefix website');

export type Text = string | { ru: string; en: string };
export interface Rate { won: number; attempts: number }
export interface Match {
  id: string; season: string; date: string; home: boolean; opponent: string; hall: string | null;
  state: 'upcoming' | 'awaiting_result' | 'postponed' | 'score_only' | 'restricted' | 'analysed';
  result: [number, number] | null; league_points: number | null; withdrawn: boolean;
  nevobo_sets: [number, number][] | null; sets: [number, number][] | null; season_sets: [number, number][] | null;
  review: { editorial: any } | null; stats: SetStats[] | null; video: string | null; [key: string]: any;
}
export interface Week { slug: string; week: string; season: string; monday: string; sunday: string; editorial: any; plan: any; [key: string]: any }
export interface Team { pos: number; team: string; points: number; played: number; wins: number; is_ours: boolean; [key: string]: any }

export const model: {
  team: string; season: string; today: string; data_as_of: string; home: any; card: any;
  matches: Match[]; weeks: Week[]; league: { standings: Team[]; [key: string]: any }; season_analysis: any;
  stats: { matches: MatchStats[]; periods: Record<string, string[]> }; [key: string]: any;
} = JSON.parse(readFileSync(path, 'utf8'));

export const matchById = (id: string | null) => model.matches.find(m => m.id === id);
export const seasonMatches = model.matches.filter(m => m.season === model.season && !m.withdrawn);
export const playedMatches = seasonMatches.filter(m => m.result);
export const us = model.league.standings.find(t => t.is_ours)!;
