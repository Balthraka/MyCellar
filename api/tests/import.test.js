import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makeEnv, setupProviders, call, inviteAndLogin } from './helpers.js';
import { buildSql } from '../scripts/import-local.mjs';

let ctx;
before(async () => { await setupProviders(); ctx = await makeEnv(); });
after(() => ctx.close());

const run = async sql => { for (const s of sql.split('\n').filter(l => l.trim() && !l.startsWith('--'))) await ctx.raw.prepare(s).run(); };

test('import keeps ids, converts dollars to integer cents, matches counts, and is rerunnable', async () => {
  const exp = JSON.parse(readFileSync(new URL('./fixtures/old-export.json', import.meta.url), 'utf8'));
  const U = await inviteAndLogin(ctx, 'import@example.test');
  const other = await inviteAndLogin(ctx, 'other@example.test');
  const r = buildSql(exp, 'Import@Example.test');
  assert.equal(r.drinkCount, 3); assert.equal(r.stockCount, 3);
  await run(r.sql); await run(r.sql); // twice: no duplicates, no errors
  const c = (await call(ctx.env, 'GET', '/cellar', { token: U.token })).body;
  assert.deepEqual(c.drinks.map(d => d.id), ['k02', 'k03', 'w01']);
  assert.deepEqual(Object.fromEntries(c.drinks.map(d => [d.id, d.price_cents])), { k02: 1999, k03: null, w01: 2850 });
  assert.equal(c.drinks.flatMap(d => d.stock).length, 3);
  assert.equal(c.drinks.find(d => d.id === 'k02').name, "It's a Test Whisky");
  assert.deepEqual(c.settings.locations.map(l => l.id), ['wine-fridge']); // system location is re-added by the app
  assert.deepEqual(c.settings.scale, [[80, 'Good'], [90, 'Great']]);
  assert.equal((await call(ctx.env, 'GET', '/cellar', { token: other.token })).body.drinks.length, 0);
  // the imported drink can be edited through the API at its version
  const w = c.drinks.find(d => d.id === 'w01');
  assert.equal((await call(ctx.env, 'PUT', '/drinks/w01', { token: U.token, body: { drink: { ...w, name: 'Edited' }, version: w.version } })).status, 200);
});

test('a backup with more than 50 drinks imports, and an empty location list does not wipe the standard locations', async () => {
  const U = await inviteAndLogin(ctx, 'big@example.test');
  const drinks = Array.from({ length: 120 }, (_, i) => ({ id: 'b' + i, type: 'wine', name: 'Backup ' + i, price: 10.5, stock: [{ id: 's', location: 'wine-fridge', sublocation: 'Top Shelf', position: null, quantity: 2, dateAdded: '2026-01-01', status: 'in_stock', dateFinished: null }] }));
  const r = buildSql({ drinks, locations: [], scale: [[80, 'Good']] }, 'big@example.test');
  assert.equal(r.drinkCount, 120);
  await run(r.sql);
  const c = (await call(ctx.env, 'GET', '/cellar', { token: U.token })).body;
  assert.equal(c.drinks.length, 120);
  assert.equal(c.drinks.flatMap(d => d.stock).length, 120);
  assert.equal(c.settings.locations, null);   // null: the page shows its standard locations
  assert.throws(() => buildSql({ drinks: [drinks[0], ...drinks.slice(1, 60), drinks[0]] }, 'big@example.test'), /same id/);
});

test('two bottles in one position: the first keeps it, the others keep only their shelf', () => {
  const st = (id, quantity) => ({ id, location: 'rack', sublocation: 'Row 1', position: 3, quantity, dateAdded: '2024-01-01', status: 'in_stock', dateFinished: null });
  const r = buildSql({ drinks: [{ id: 'a', type: 'wine', name: 'A', stock: [st('a1', 1)] }, { id: 'b', type: 'wine', name: 'B', stock: [st('b1', 1), { ...st('b2', 1), status: 'finished', dateFinished: '2024-02-01' }] }] }, 'x@example.test');
  assert.equal(r.unplaced, 1);
  assert.equal((r.sql.match(/'Row 1', 3, 1, '2024-01-01', 'in_stock'/g) || []).length, 1);
  assert.equal((r.sql.match(/'Row 1', NULL, 1, '2024-01-01', 'in_stock'/g) || []).length, 1);
});
