import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

// Every error code the Worker (core + app) can send must have a sentence in the page's ERROR_TEXT, because the error
// body is only { error: code } (no message).
test('the page has a sentence for every error code the Worker can send', () => {
  const codes = new Set();
  for (const dir of ['core', 'src']) {
    for (const f of readdirSync(new URL(`../${dir}/`, import.meta.url)).filter(f => f.endsWith('.js'))) {
      const src = readFileSync(new URL(`../${dir}/${f}`, import.meta.url), 'utf8');
      for (const m of src.matchAll(/HttpError\(\d+,\s*'([a-z_]+)'/g)) codes.add(m[1]);
      for (const m of src.matchAll(/\b(?:bad|forbidden|conflict)\('([a-z_]+)'/g)) codes.add(m[1]);
      for (const m of src.matchAll(/error: '([a-z_]+)'/g)) codes.add(m[1]);
    }
  }
  codes.delete('name'); codes.delete('items'); // validate.js's own bad(field, message) helper: the code is 'invalid'
  const page = readFileSync(new URL('../web/index.html', import.meta.url), 'utf8');
  const block = page.slice(page.indexOf('const ERROR_TEXT = {'), page.indexOf('class ApiError'));
  const missing = [...codes].filter(c => !new RegExp(`\\b${c}:`).test(block));
  assert.deepEqual(missing, []);
  assert.ok(codes.has('body_too_large') && codes.has('email_not_verified'));
});

test('the page does not read expires_at, send an id_token request field or wait for a 413', () => {
  const page = readFileSync(new URL('../web/index.html', import.meta.url), 'utf8');
  assert.ok(!/expires_at|\{\s*id_token\s*[:,}]|=== 413/.test(page)); // (Microsoft's own id_token URL fragment is fine)
});

// Pinning: the session token lives in localStorage, so a changed CDN file could steal it. Every outside script must be an exact
// version with a sha384 integrity hash and crossorigin. The only exceptions are Google's sign-in script (Google serves it itself,
// it cannot be pinned) and the Google Fonts stylesheet (a stylesheet, not code). docs/PRIVACY-HOSTS.md lists every host.
test('every outside script is pinned to an exact version with an integrity hash', () => {
  const page = readFileSync(new URL('../web/index.html', import.meta.url), 'utf8');
  const tags = [...page.matchAll(/<(script|link)\b[^>]*>/gi)].map(m => m[0]);
  const unpinnedOk = [/^https:\/\/accounts\.google\.com\/gsi\/client$/, /^https:\/\/fonts\.googleapis\.com\//];
  let pinned = 0;
  for (const tag of tags) {
    const url = (/\b(?:src|href)="([^"]+)"/.exec(tag) || [])[1];
    if (!url || !/^https?:\/\//.test(url) || /rel="preconnect"/.test(tag)) continue;
    if (unpinnedOk.some(re => re.test(url))) continue;
    assert.ok(/^https:\/\/cdn\.jsdelivr\.net\/npm\/(@[\w.-]+\/)?[\w.-]+@\d+\.\d+\.\d+\//.test(url), `not an exact version on jsDelivr: ${url}`);
    assert.ok(/\bintegrity="sha384-[A-Za-z0-9+/]{64}"/.test(tag), `no sha384 integrity hash: ${url}`);
    assert.ok(/\bcrossorigin="anonymous"/.test(tag), `no crossorigin: ${url}`);
    pinned++;
  }
  assert.equal(pinned, 3, 'React, ReactDOM and Babel');
  assert.ok(!/unpkg\.com|@18\/|@7\/|@latest/.test(page), 'no unpinned CDN address anywhere');
  // the hosts document must name every host the page contacts
  // (og:url and og:image only tell chat apps the page's own address: the page loads nothing from them)
  const contacted = page.replace(/<meta property="og:(?:url|image)" content="[^"]*">/g, '');
  const hosts = new Set([...contacted.matchAll(/https:\/\/([a-z0-9.-]+)\//gi)].map(m => m[1]).filter(h => !/^(www\.w3\.org|localhost)/.test(h)));
  const doc = readFileSync(new URL('../docs/PRIVACY-HOSTS.md', import.meta.url), 'utf8');
  for (const h of hosts) assert.ok(doc.includes(h), `docs/PRIVACY-HOSTS.md does not mention ${h}`);
});

// The logo: one picture on the home screen, the browser tab, the share card and inside the app. Files next to the page, drawn by scripts/make-icons.py.
const ICONS = new URL('../web/icons/', import.meta.url);
const iconPage = readFileSync(new URL('../web/index.html', import.meta.url), 'utf8');
const iconHead = iconPage.slice(iconPage.indexOf('<head>'), iconPage.indexOf('</head>'));

test('logo: head lines for the tab, the home screen and the share card', () => {
  for (const line of ['<link rel="icon" type="image/png" sizes="32x32" href="icons/icon-32.png">', '<link rel="icon" type="image/png" sizes="192x192" href="icons/icon-192.png">',
    '<link rel="apple-touch-icon" href="icons/icon-180.png">', '<link rel="manifest" href="icons/manifest.webmanifest">', '<meta name="theme-color" content="#0C0806">',
    '<meta property="og:type" content="website">', '<meta property="og:title" content="MyCellar">', '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">',
    '<meta name="twitter:card" content="summary_large_image">']) assert.equal(iconHead.split(line).length, 2, line);
  assert.match(iconHead, /<meta property="og:description" content="[^"]{10,}">/);
  // full addresses, both on the same site
  const url = iconHead.match(/<meta property="og:url" content="(https:\/\/[A-Za-z0-9-]+\.github\.io\/MyCellar\/)">/), image = iconHead.match(/<meta property="og:image" content="([^"]+)">/);
  assert.ok(url && image); assert.equal(image[1], url[1] + 'icons/og-image.png');
  assert.equal((iconHead.match(/rel="icon"/g) || []).length, 2);
});

test('logo: the manifest is relative and opens in a browser tab', () => {
  const m = JSON.parse(readFileSync(new URL('manifest.webmanifest', ICONS), 'utf8'));
  assert.deepEqual([m.name, m.start_url, m.scope, m.display], ['MyCellar', '../', '../', 'browser']);
  assert.deepEqual(m.icons.map(i => [i.src, i.sizes]), [['icon-192.png', '192x192'], ['icon-512.png', '512x512']]);
  for (const i of m.icons) assert.match(i.purpose, /maskable/);
});

test('logo: every file the page and the manifest point to exists, has the right size and holds picture data only', () => {
  const sizes = { 'icon-32.png': [32, 32], 'icon-180.png': [180, 180], 'icon-192.png': [192, 192], 'icon-512.png': [512, 512], 'og-image.png': [1200, 630] };
  const named = new Set([...iconPage.matchAll(/icons\/([a-z0-9-]+\.(?:png|webmanifest))/g)].map(x => x[1]));
  for (const i of JSON.parse(readFileSync(new URL('manifest.webmanifest', ICONS), 'utf8')).icons) named.add(i.src);
  assert.deepEqual([...named].sort(), [...Object.keys(sizes), 'manifest.webmanifest'].sort());
  for (const [file, size] of Object.entries(sizes)) {
    const png = readFileSync(new URL(file, ICONS)), chunks = [];
    assert.equal(png.toString('latin1', 1, 4), 'PNG');
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], size, file);
    for (let p = 8; p < png.length; p += 12 + png.readUInt32BE(p)) chunks.push(png.toString('latin1', p + 4, p + 8));
    assert.ok(chunks.every(c => ['IHDR', 'IDAT', 'IEND'].includes(c)), `${file} has extra chunks: ${chunks}`);
  }
});

test('logo: the same picture inside the app, no bottle emoji left', () => {
  assert.ok(!iconPage.includes('\u{1F37E}'));
  assert.ok(iconPage.includes('<img src="icons/icon-192.png"'));
  assert.equal((iconPage.match(/<Logo size=\{\d+\}\/>/g) || []).length, 5);   // top left and tab bar on a phone, top left and menu on a computer, sign-in screen
});
