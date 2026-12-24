import { lstat, mkdtemp, readFile, rm } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
process.env.ASTRO_TELEMETRY_DISABLED = '1';
const { build } = await import('astro');

const website = dirname(fileURLToPath(import.meta.url));
const repository = dirname(website);
const output = resolve(repository, process.env.HS11_SITE_OUTPUT || '_site');
const work = await mkdtemp(join(tmpdir(), 'hs11-site-'));
// The team site and the public site. Each sees only its own model.
const sites = [
  { source: 'src', output, model: join(work, 'site-model.json') },
  { source: 'src-public', output: `${output}_public`, model: join(work, 'public-model.json') },
];
try {
  // Astro empties the output directory, so only an earlier build of this site may be there.
  for (const { output } of sites) {
    if (!existsSync(output)) continue;
    const stat = await lstat(output);
    const generated = !stat.isSymbolicLink() && stat.isDirectory() &&
      ['.nojekyll', 'index.html', 'robots.txt'].every(name => existsSync(join(output, name)));
    if (!generated || !['_site', '_site_public'].some(name => output === join(repository, name))) {
      throw new Error(`${output} already exists and is not a generated site of this repository`);
    }
  }
  // One validated model. A broken rule stops the build before anything is written.
  const prepared = spawnSync(process.env.PYTHON || 'python3',
    ['scripts/site_model.py', '--output', sites[0].model, '--public-output', sites[1].model], { cwd: repository, stdio: 'inherit' });
  if (prepared.status !== 0) throw prepared.error || new Error('Site model failed');
  process.env.HS11_LEGACY_URLS = join(website, 'legacy-urls.txt');
  for (const { source, output, model } of sites) {
    process.env.HS11_SITE_MODEL = model;
    await build({
      root: website,
      srcDir: join(website, source),
      outDir: output,
      output: 'static',
      trailingSlash: 'always',
      build: { format: 'directory', inlineStylesheets: 'never' },
    });
    for (const name of ['index.html', '.nojekyll', 'robots.txt']) await readFile(join(output, name));
  }
} finally {
  await rm(work, { recursive: true, force: true });
}
