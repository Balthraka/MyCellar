// POST /ops/import: a whole file saved in one batch, or not at all. Made-up data only.
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { makeEnv, setupProviders, call, inviteAndLogin, makeDrink, LOCS } from './helpers.js';

let ctx, n = 0;
before(async () => { await setupProviders(); ctx = await makeEnv(); });
after(() => ctx.close());
const person = async () => { const u = await inviteAndLogin(ctx, `imp${++n}@example.test`); const go = (m, p, body) => call(ctx.env, m, p, { token: u.token, body });
  const cellar = async () => (await go('GET', '/cellar')).body; const have = async () => { const c = await cellar(); return { have: c.drinks.map(d => [d.id, d.version]), settingsVersion: c.settings.version }; };
  return { u, go, cellar, have }; };
const b = (id, more = {}) => ({ id, location: 'rack', sublocation: 'R1', position: null, quantity: 1, dateAdded: '2024-01-01', status: 'in_stock', dateFinished: null, ...more });
const drink = (id, more = {}) => ({ id, type: 'wine', name: 'Wine ' + id, price_cents: null, stock: [b(id + 'b')], ...more });
const big = (k, more = {}) => Array.from({ length: k }, (_, i) => ({ drink: drink('n' + i, { review: 'r'.repeat(400), ...more }), version: null }));

test('300 drinks, new locations and labels go in with one request', async () => {
  const P = await person();
  const r = await P.go('POST', '/ops/import', { replace: true, ...(await P.have()), items: big(300), locations: LOCS, scale: [[50, 'Meh']] });
  assert.equal(r.status, 200, JSON.stringify(r.body));
  const c = await P.cellar();
  assert.equal(c.drinks.length, 300); assert.deepEqual(c.settings.scale, [[50, 'Meh']]); assert.equal(c.settings.locations.length, LOCS.length);
});
test('nothing is saved when any drink or the settings changed since the summary', async () => {
  const P = await person();
  await P.go('PUT', '/drinks/a', { drink: drink('a'), version: null });
  const old = await P.have();
  const body = (h, extra = {}) => ({ replace: false, ...h, items: big(260), locations: LOCS, ...extra });
  const steps = [
    () => P.go('PUT', '/drinks/a', { drink: drink('a', { name: 'Edited' }), version: 1 }),
    () => P.go('PUT', '/drinks/b', { drink: drink('b'), version: null }),
    () => P.go('DELETE', '/drinks/a'),
    () => P.go('PUT', '/settings', { scale: [[1, 'x']], version: 0 }),
  ];
  let h = old;
  for (const step of steps) {
    assert.ok((await step()).status < 300);
    for (const replace of [false, true]) { const r = await P.go('POST', '/ops/import', body(h, { replace })); assert.deepEqual([r.status, r.body.error], [409, 'conflict']); }
    h = await P.have();
  }
  assert.deepEqual((await P.cellar()).drinks.map(d => d.id), ['b']);
  assert.equal((await P.go('POST', '/ops/import', body(h))).status, 200);
  assert.equal((await P.go('POST', '/ops/import', body(h))).status, 409);   // the same request sent twice counts once
  assert.equal((await P.cellar()).drinks.length, 261);
});
test('a clash at the very end undoes everything, also when replacing', async () => {
  const P = await person();
  await P.go('PUT', '/drinks/a', { drink: drink('a', { stock: [b('1', { position: 3 })] }), version: null });
  const items = [...big(250), { drink: drink('z', { stock: [b('1', { position: 3 })] }), version: null }];
  let r = await P.go('POST', '/ops/import', { replace: false, ...(await P.have()), items, locations: LOCS });
  assert.deepEqual([r.status, r.body.error], [409, 'position_taken']);
  items.push({ drink: drink('y', { stock: [b('1', { position: 3 })] }), version: null });
  r = await P.go('POST', '/ops/import', { replace: true, ...(await P.have()), items, locations: LOCS });
  assert.deepEqual([r.status, r.body.error], [409, 'position_taken']);
  const c = await P.cellar(); assert.deepEqual([c.drinks.length, c.settings.version], [1, 0]);
});
test('replace: an empty file empties the cellar, and a device still showing the old one cannot save over the new one', async () => {
  const P = await person();
  await P.go('PUT', '/drinks/a', { drink: drink('a'), version: null });
  assert.equal((await P.go('POST', '/ops/import', { replace: true, ...(await P.have()), items: [{ drink: drink('a', { name: 'Restored' }), version: null }], locations: [] })).status, 200);
  assert.equal((await P.go('PUT', '/drinks/a', { drink: drink('a', { name: 'Stale' }), version: 1 })).status, 409);
  assert.equal((await P.cellar()).drinks[0].name, 'Restored');
  assert.equal((await P.go('POST', '/ops/import', { replace: true, ...(await P.have()), items: [], locations: [] })).status, 200);
  const c = await P.cellar(); assert.deepEqual([c.drinks, c.settings.locations], [[], []]);
});
test('adding bottles to an existing drink keeps its other bottles; another person is never touched', async () => {
  const P = await person(), Q = await person();
  for (const X of [P, Q]) await X.go('PUT', '/drinks/a', { drink: drink('a'), version: null });
  const r = await P.go('POST', '/ops/import', { replace: false, ...(await P.have()), items: [{ drink: drink('a', { stock: [b('ab'), b('new', { quantity: 2 })] }), version: 1 }], locations: LOCS });
  assert.equal(r.status, 200);
  assert.deepEqual((await P.cellar()).drinks[0].stock.map(s => [s.id, s.quantity]), [['ab', 1], ['new', 2]]);
  await P.go('POST', '/ops/import', { replace: true, ...(await P.have()), items: [], locations: [] });
  assert.equal((await Q.cellar()).drinks.length, 1);
});
test('files are not trusted: wrong types are refused, unknown fields are dropped', async () => {
  const P = await person();
  const send = async (d, more = {}) => P.go('POST', '/ops/import', { replace: false, ...(await P.have()), items: [{ drink: { ...drink('x'), ...d }, version: null }], locations: LOCS, ...more });
  for (const d of [{ producer: { a: 1 } }, { review: ['x'] }, { rating: '90' }, { rating: 101 }, { year: 1e9 }, { tastingNotes: 'x' }, { importedNotes: [1] }, { importedNotes: [{ review: {} }] }, { imported: [{ bottles: [{}] }] }, { type: 'beer' }, { name: '' }, { id: '../x' }, { stock: [b('1', { quantity: 0 })] }, { review: 'x'.repeat(10_001) }]) {
    const r = await send(d); assert.equal(r.status, 400, JSON.stringify(d).slice(0, 60));
  }
  for (const more of [{ replace: 'yes' }, { have: 'x' }, { have: [['a']] }, { settingsVersion: -1 }, { items: 'x' }, { items: [null] }, { locations: undefined }, { scale: [[1, 'a']] }]) assert.equal((await send({}, more)).status, 400, JSON.stringify(more));
  assert.equal((await P.cellar()).drinks.length, 0);
  assert.equal((await send({ hack: '<script>', __proto__x: 1, importedNotes: [{ cellar: 'c', from: 'Dad', rating: 88, review: 'ok' }], imported: [{ cellar: 'c', drink: 'd', bottles: ['1'] }] })).status, 200);
  const d = (await P.cellar()).drinks[0];
  assert.equal(d.hack, undefined); assert.equal(d.importedNotes[0].review, 'ok'); assert.deepEqual(d.imported[0].bottles, ['1']);
});
test('limits: 1,000 drinks and 1,500,000 characters', async () => {
  const P = await person();
  let r = await P.go('POST', '/ops/import', { replace: true, ...(await P.have()), items: big(1001), locations: [] });
  assert.equal(r.status, 400);
  r = await P.go('POST', '/ops/import', { replace: true, ...(await P.have()), items: big(1000, { review: 'r'.repeat(900) }), locations: [] });
  assert.equal(r.status, 200, JSON.stringify(r.body)); assert.equal((await P.cellar()).drinks.length, 1000);
  assert.equal((await P.go('POST', '/ops/import', { replace: true, ...(await P.have()), items: big(1000, { review: 'r'.repeat(1700) }), locations: [] })).status, 400);
});
test('import needs a sign-in', async () => { assert.equal((await call(ctx.env, 'POST', '/ops/import', { body: {} })).status, 401); });
