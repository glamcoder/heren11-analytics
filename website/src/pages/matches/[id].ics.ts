import { model } from '../../lib/model';
import { short } from '../../lib/text';

export const getStaticPaths = () => model.matches.filter(m => m.state === 'upcoming').map(m => ({ params: { id: m.id }, props: { m } }));

const utc = (time: number) => new Date(time).toISOString().replace(/[-:]|\.\d+/g, '');
const text = (s: string) => s.replace(/[\\;,]/g, c => `\\${c}`);

export function GET({ props: { m } }: any) {
  const start = Date.parse(m.date), name = short(m.opponent);
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//HS 11//heren11.nl//RU', 'BEGIN:VEVENT', `UID:${m.id}@heren11.nl`,
    `DTSTAMP:${utc(Date.parse(model.data_as_of))}`, `DTSTART:${utc(start)}`, `DTEND:${utc(start + 2 * 3600e3)}`,
    `SUMMARY:${text(m.home ? `HS 11 – ${name}` : `${name} – HS 11`)}`, ...(m.address ? [`LOCATION:${text(m.address)}`] : []), 'END:VEVENT', 'END:VCALENDAR'];
  return new Response(`${lines.join('\r\n')}\r\n`, { headers: { 'Content-Type': 'text/calendar; charset=utf-8' } });
}
