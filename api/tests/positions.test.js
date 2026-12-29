// One bottle per numbered position, enforced by the Worker (the page also stops it, but two devices can act at the same moment).
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { makeEnv, setupProviders, call, inviteAndLogin } from './helpers.js';

let ctx, U, V;
before(async () => { await setupProviders(); ctx = await makeEnv(); U = await inviteAndLogin(ctx, 'rack@example.test'); V = await inviteAndLogin(ctx, 'rack2@example.test'); });
after(() => ctx.close());

const b = (id, position, more = {}) => ({ id, location: 'rack', sublocation: 'R1', position, quantity: 1, dateAdded: '2026-01-01', status: 'in_stock', dateFinished: null, ...more });
const put = (id, stock, version = null, who = U) => call(ctx.env, 'PUT', '/drinks/' + id, { token: who.token, body: { drink: { id, type: 'wine', name: id, stock }, version } });
const taken = r => assert.deepEqual([r.status, r.body.error], [409, 'position_taken']);

test('a second drink cannot take a filled position, and nothing of that save is stored', async () => {
  assert.equal((await put('a', [b('1', 1), b('2', 2)])).status, 200);
  taken(await put('b', [b('1', 5), b('2', 2)]));
  const c = (await call(ctx.env, 'GET', '/cellar', { token: U.token })).body;
  assert.deepEqual(c.drinks.map(d => d.id), ['a']);
});
test('several bottles in one position are refused, on ordinary shelves they are fine', async () => {
  taken(await put('c', [b('1', 6, { quantity: 3 })]));
  taken(await put('c', [b('1', 6), b('2', 6)]));
  assert.equal((await put('c', [b('1', null, { quantity: 30, location: 'fridge' })])).status, 200);
});
test('swapping, shifting and removing within one save is allowed; only the end state counts', async () => {
  assert.equal((await put('a', [b('1', 2), b('2', 1)], 1)).status, 200);     // swap
  assert.equal((await put('a', [b('2', 1)], 2)).status, 200);                // the first row goes, the second moves up a row
  assert.equal((await put('d', [b('1', 2)])).status, 200);                   // so position 2 is free again
});
test('a finished bottle does not hold its position; another shelf, location or person has its own positions', async () => {
  assert.equal((await put('a', [b('2', 1, { status: 'finished', dateFinished: '2026-02-02' })], 3)).status, 200);
  assert.equal((await put('e', [b('1', 1), b('2', 1, { sublocation: 'R2' }), b('3', 1, { location: 'other' })])).status, 200);
  assert.equal((await put('e', [b('1', 1)], null, V)).status, 200);
});
test('a stale version is still reported as a conflict, not as a taken position', async () => {
  const r = await put('e', [b('1', 1)], 9); assert.deepEqual([r.status, r.body.error], [409, 'conflict']);
  const n = await put('e', [b('1', 9)]); assert.deepEqual([n.status, n.body.error], [409, 'conflict']);
});
test('ten devices going for the same position at once: exactly one gets it', async () => {
  const rs = await Promise.all(Array.from({ length: 10 }, (_, i) => put('race' + i, [b('1', 40)])));
  assert.equal(rs.filter(r => r.status === 200).length, 1);
  assert.equal(rs.filter(r => r.body.error === 'position_taken').length, 9);
});
test('a bulk save (renaming a shelf) is all or nothing', async () => {
  const items = [{ drink: { id: 'x1', type: 'wine', name: 'x1', stock: [b('1', 20)] }, version: null }, { drink: { id: 'x2', type: 'wine', name: 'x2', stock: [b('1', 20)] }, version: null }];
  taken(await call(ctx.env, 'POST', '/drinks/bulk', { token: U.token, body: { items } }));
  const c = (await call(ctx.env, 'GET', '/cellar', { token: U.token })).body; assert.ok(!c.drinks.some(d => d.id.startsWith('x')));
});
