import { href } from './routes';

/** A static page for an address that moved: canonical link, refresh without JavaScript, and a script
 *  that keeps ?query and #anchor. `views` sends single anchors of the old page somewhere else. */
export function redirectPage(path: string, views: Record<string, string> = {}) {
  const to = href(path);
  if (!to) throw new Error(`Redirect to ${path}: this page does not exist`);
  const targets = Object.fromEntries(Object.entries(views).map(([view, page]) => {
    const target = href(page);
    if (!target) throw new Error(`Redirect to ${page}: this page does not exist`);
    return [`#${view}`, target];
  }));
  // The query always stays, because it can hold the language. The anchor stays unless it was an old view.
  const script = `const v=${JSON.stringify(targets)}[location.hash],u=new URL(v||${JSON.stringify(to)},location.href);u.search=location.search;if(!v)u.hash=location.hash;location.replace(u.pathname+u.search+u.hash)`;
  return new Response(`<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>HS 11</title><link rel="canonical" href="${to}">
<script>${script}</script><meta http-equiv="refresh" content="0;url=${to}"></head>
<body><p><a href="${to}"><span class="ru" lang="ru">Страница переехала</span> / <span class="en" lang="en">This page has moved</span></a></p></body></html>
`, { headers: { 'Content-Type': 'text/html; charset=utf-8' } });
}
