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
// Astro empties the output directory, so only an earlier build of this site may be there.
if (existsSync(output)) {
  const stat = await lstat(output);
  const generated = !stat.isSymbolicLink() && stat.isDirectory() &&
    ['.nojekyll', 'index.html', 'robots.txt'].every(name => existsSync(join(output, name)));
  if (!generated || output !== join(repository, '_site')) {
    throw new Error('Output already exists and is not the generated repository _site');
  }
}
const work = await mkdtemp(join(tmpdir(), 'hs11-site-'));
try {
  // One validated model. A broken rule stops the build before anything is written.
  const model = join(work, 'site-model.json');
  const prepared = spawnSync(process.env.PYTHON || 'python3', ['scripts/site_model.py', '--output', model], { cwd: repository, stdio: 'inherit' });
  if (prepared.status !== 0) throw prepared.error || new Error('Site model failed');
  process.env.HS11_SITE_MODEL = model;
  process.env.HS11_LEGACY_URLS = join(website, 'legacy-urls.txt');
  await build({
    root: website,
    outDir: output,
    output: 'static',
    trailingSlash: 'always',
    build: { format: 'directory', inlineStylesheets: 'never' },
  });
  for (const name of ['index.html', '.nojekyll', 'robots.txt']) await readFile(join(output, name));
} finally {
  await rm(work, { recursive: true, force: true });
}
