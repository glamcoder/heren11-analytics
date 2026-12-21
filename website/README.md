# Static website

From the repository root, install the locked dependencies and build with Astro.

```sh
npm ci --prefix website
npm run build --prefix website
```

The build prepares verified content and cache-versioned assets with the Python
renderers, then Astro creates each static HTML route in `_site/`. No server or
JavaScript framework is required to serve the generated site. The Python-only
`python3 scripts/build_site.py` also remains available for local checks.
`HS11_SITE_OUTPUT` can select an alternate output directory. Astro may rebuild the generated repository `_site/`; custom destinations
and Python-only builds require a fresh directory.
