// Addresses of the site before the 2026 rebuild. The list is fixed: new reports never had one.
import { readFileSync } from 'node:fs';
import { matchById, model } from '../lib/model';
import { redirectPage } from '../lib/redirect';

const last = matchById(model.home.last_match_id);
const lastMatch = last ? `/matches/${last.id}/` : '/matches/';
// Views of the old Studio page, opened by its hash.
const STUDIO = { locker: '/card/', hub: '/league/', warroom: '/matches/', court: '/team/#rotations', momentum: lastMatch, squad: '/team/#players', practice: '/train/' };

function target(url: string): [string, Record<string, string>?] {
  if (url === '/studio.html') return ['/', STUDIO];
  const week = url.match(/^\/reports\/[\d-]+\/(\d{4})-W(\d{2})\/report\.html$/), match = url.match(/^\/matches\/[\d-]+\/(\d+)\/report\.html$/);
  if (week) return [`/weeks/${week[1]}-w${week[2]}/`];
  if (match) return [`/matches/${match[1]}/`];
  throw new Error(`legacy-urls.txt: no new page for ${url}`);
}

const urls = readFileSync(process.env.HS11_LEGACY_URLS!, 'utf8').split('\n').filter(url => url && url !== '/index.html');
export const getStaticPaths = () => urls.map(url => ({ params: { old: url.slice(1, -'.html'.length) }, props: { url } }));
export const GET = ({ props }: any) => redirectPage(...target(props.url));
