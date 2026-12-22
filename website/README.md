# Static website

From the repository root, install the locked dependencies and build with Astro.

```sh
npm ci --prefix website
npm run build --prefix website
```

Two sites are built during the rollout of
[ADR 0006](../docs/decisions/0006-website-view-model.md):

- `/` is the current site. Python renderers prepare the HTML and `legacy/` wraps it.
- `/next/` is the new site in `src/`. `scripts/site_model.py` writes one validated
  JSON model and the components render it. Data rules belong in that script, answer
  lines in `src/lib/answers.ts`, and every colour, size and component style in
  `src/styles/hs11.css`, which is a copy of the design file. Pages that are not
  built yet link to the current site (`src/lib/routes.ts`).

`python3 scripts/check_site.py` checks the result: links and anchors, both languages,
broken values, `noindex`, and the published addresses in `legacy-urls.txt`. CI and the
Pages workflow run the same build and the same check. `HS11_SITE_NOW` (ISO 8601) sets
another build time, for example to look at a match week.

Astro creates each static HTML route in `_site/`. No server or
JavaScript framework is required to serve the generated site. The Python-only
`python3 scripts/build_site.py` also remains available for local checks.
`HS11_SITE_OUTPUT` can select an alternate output directory. Astro may rebuild the generated repository `_site/`; custom destinations
and Python-only builds require a fresh directory.
