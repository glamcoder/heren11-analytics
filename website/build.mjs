import { lstat, mkdtemp, mkdir, readdir, readFile, rename, rm, writeFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
process.env.ASTRO_TELEMETRY_DISABLED = '1';
const { build } = await import('astro');

const website = dirname(fileURLToPath(import.meta.url));
const repository = dirname(website);
const output = resolve(repository, process.env.HS11_SITE_OUTPUT || '_site');
if (existsSync(output)) {
  const stat = await lstat(output);
  const generated = !stat.isSymbolicLink() && stat.isDirectory() &&
    ['.nojekyll', 'index.html', 'studio.html', 'robots.txt'].every(name => existsSync(join(output, name)));
  if (!generated || output !== join(repository, '_site')) {
    throw new Error('Output already exists and is not the generated repository _site');
  }
}
const work = await mkdtemp(join(tmpdir(), 'hs11-astro-'));
const publicDir = join(work, 'public');
const pagesDir = join(work, 'pages');
const pagePaths = [];

// Move the validated HTML content out of the public tree: Astro owns every
// document route. Retain the Python renderer's legacy assets and cache hashes.
async function collectPages(directory) {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) await collectPages(path);
    else if (entry.isFile() && path.endsWith('.html')) {
      const page = relative(publicDir, path);
      pagePaths.push(page);
      const destination = join(pagesDir, page);
      await mkdir(dirname(destination), { recursive: true });
      await rename(path, destination);
    }
  }
}
try {
  const result = spawnSync(process.env.PYTHON || 'python3', [
    'scripts/build_site.py', '--output', publicDir, '--astro-manifest', join(work, 'shell.json'),
  ], { cwd: repository, stdio: 'inherit' });
  if (result.status !== 0) throw result.error || new Error('Python content preparation failed');
  await collectPages(publicDir);
  await writeFile(join(work, 'routes.json'), JSON.stringify(pagePaths.sort()));
  process.env.HS11_ASTRO_CONTENT = work;
  await build({
    root: website,
    publicDir,
    outDir: output,
    output: 'static',
    build: { format: 'file' },
    site: undefined,
    compressHTML: false,
  });
  for (const path of pagePaths) await readFile(join(output, path));
} finally {
  await rm(work, { recursive: true, force: true });
}
