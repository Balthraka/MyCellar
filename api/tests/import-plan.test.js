// The page's import rules (web/index.html, between the <import-plan> marks), run on their own, and their results saved through the real Worker.
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makeEnv, setupProviders, call, inviteAndLogin } from './helpers.js';

const page = readFileSync(new URL('../web/index.html', import.meta.url), 'utf8');
const cut = (a, b) => { const i = page.indexOf(a); assert.ok(i > 0, a); return page.slice(i, page.indexOf(b, i)); };
const line = start => cut(start, '\n');
const P = new Function([
  "const today = () => '2026-12-29';", line('const uid  ='), line('const plain ='), line('const countOf ='), line('const toCents ='), line('const toApiDrink ='),
  line("const UNASSIGNED_SHELF ="), line('const MAX_POSITIONS ='), line('const DEFAULT_SCALE ='), cut('const DEFAULT_LOCATIONS = [', '\n    ];') + '\n];',
  cut('const joinStock =', '\n    };') + '\n    };', cut('// <import-plan>', '// </import-plan>'),
  'return { readCellarFile, sameDrink, importChoices, planImport, DEFAULT_LOCATIONS, stockIn };'].join('\n'))();

let ctx; before(async () => { await setupProviders(); ctx = await makeEnv(); }); after(() => ctx.close());

const bt = (id, location, sublocation, more = {}) => ({ id, location, sublocation, position: null, quantity: 1, dateAdded: '2025-01-01', status: 'in_stock', dateFinished: null, ...more });
const loc = (id, name, slots, positionsPerRow = null) => ({ id, name, slots, positionsPerRow });
const dr = (id, name, stock = [], more = {}) => ({ id, type: 'wine', name, stock, ...more });
const read = o => { const r = P.readCellarFile(JSON.stringify({ app: 'My Cellar', format: 1, cellar: 'dad', from: 'Dad', drinks: [], locations: [], ...o })); assert.ok(r.file, r.error); return r.file; };
const cellar = (drinks, locations) => ({ drinks: read({ drinks, locations }).drinks.map((d, i) => ({ ...d, _v: i + 1 })), locations: [...locations, P.DEFAULT_LOCATIONS.find(l => l.system)] });
const spots = d => d.stock.map(s => [s.location, s.sublocation, s.position, s.quantity]);
const get = (plan, name) => plan.items.map(i => i.drink).filter(d => d.name === name);
const other = more => ({ whose: 'other', bottles: true, places: 'copy', overlap: null, notes: false, ticks: {}, map: {}, ...more });

const FRIDGE = loc('wine-fridge', 'Wine Fridge', ['Top', 'Door']), RACK = loc('rack', 'Rack', ['R1', 'R2'], 12);
const DAD = () => read({ locations: [loc('wine-fridge', 'Wine Fridge', ['Top', 'Bottom']), loc('garage', 'Garage Rack', ['Row 1', 'Row 2'], 8), loc('empty', 'Shed', ['A'])], scale: [[50, 'Bah']], drinks: [
  dr('g', 'Penfolds Grange', [bt('1', 'garage', 'Row 2', { position: 5 }), bt('2', 'wine-fridge', 'Top', { quantity: 2 }), bt('3', 'wine-fridge', 'Bottom')], { year: 2020, producer: 'Penfolds', region: 'Barossa', price: 700, rating: 88, review: 'Too heavy', expertRating: 98, expertSource: 'WA' }),
  dr('n', 'New One', [bt('1', 'garage', 'Row 1', { position: 5 })], { rating: 91 }), dr('f', 'Finished One', [bt('1', 'garage', 'Row 1', { status: 'finished', dateFinished: '2025-05-05' })])] });
const ME = () => cellar([dr('mine', 'penfolds GRANGE', [bt('a', 'wine-fridge', 'Top')], { year: 2020, rating: 95, review: 'Superb', price: 850 }), dr('x', 'Other', [bt('a', 'rack', 'R1', { position: 5 })])], [FRIDGE, RACK]);

test('someone else, copy their locations: bottles stay exactly where they were, next to mine; empty places are not copied', () => {
  const me = ME(), p = P.planImport(DAD(), me, other({ overlap: 'extra' }));
  assert.deepEqual(p.locations.map(l => l.name), ['Wine Fridge', 'Rack', 'Garage Rack', 'Wine Fridge (2)']);
  assert.deepEqual(p.locations.slice(0, 2), [FRIDGE, RACK]);
  const [, , garage, fridge2] = p.locations.map(l => l.id), g = get(p, 'penfolds GRANGE')[0];
  assert.deepEqual(spots(g), [['wine-fridge', 'Top', null, 1], [garage, 'Row 2', 5, 1], [fridge2, 'Top', null, 2], [fridge2, 'Bottom', null, 1]]);
  assert.deepEqual([g.id, g.rating, g.review, g.price_cents, g.region, g.expertRating, g.importedNotes], ['mine', 95, 'Superb', 85000, 'Barossa', 98, undefined]);
  assert.equal(get(p, 'Finished One').length, 0); assert.equal(p.scale, null);
  assert.deepEqual([p.sum.newDrinks, p.sum.touched, p.sum.filled, p.sum.bottles, p.sum.unassigned, p.sum.noPosition, p.sum.overlap], [1, 1, 1, 5, 0, 0, 1]);
  assert.equal(me.drinks[0].region, '');   // nothing was changed in place
});
test('same bottles: not added, nothing counted twice; the rest still comes in', () => {
  const p = P.planImport(DAD(), ME(), other({ overlap: 'same' }));
  assert.equal(p.sum.skippedSame, 4); assert.equal(p.sum.bottles, 1); assert.deepEqual(spots(get(p, 'penfolds GRANGE')[0]), [['wine-fridge', 'Top', null, 1]]);
});
test('unassigned, and choosing for each location: same shelf name, no such shelf, taken position', () => {
  let p = P.planImport(DAD(), ME(), other({ overlap: 'extra', places: 'unassigned' }));
  assert.equal(p.sum.unassigned, 5); assert.equal(p.locations.length, 2); assert.ok(get(p, 'New One')[0].stock.every(s => s.location === 'unassigned' && s.sublocation === 'No shelf yet' && s.position === null));
  const file = DAD(); file.locations[1].slots = ['r1', 'R2']; for (const d of file.drinks) for (const s of d.stock) if (s.location === 'garage') s.sublocation = s.sublocation === 'Row 1' ? 'r1' : 'R2';
  p = P.planImport(file, ME(), other({ overlap: 'extra', places: 'choose', map: { garage: 'rack', 'wine-fridge': 'wine-fridge' } }));
  assert.deepEqual(spots(get(p, 'New One')[0]), [['rack', 'R1', null, 1]]);          // never a position by itself, free or not
  assert.deepEqual(spots(get(p, 'penfolds GRANGE')[0]), [['wine-fridge', 'Top', null, 3], ['rack', 'R2', null, 1], ['unassigned', 'No shelf yet', null, 1]]);
  assert.deepEqual([p.sum.noPosition, p.sum.unassigned, p.locations.length], [2, 1, 2]);
});
test('in one of mine a bottle never gets a position by itself, also when it is free; an ordinary location of mine has none to pick', () => {
  const file = read({ locations: [loc('a', 'A', ['S'], 6), loc('b', 'B', ['S'], 6), loc('c', 'C', ['S'])], drinks: [dr('1', 'One', [bt('1', 'a', 'S', { position: 2 })]), dr('2', 'Two', [bt('1', 'b', 'S', { position: 2 })]), dr('3', 'Three', [bt('1', 'c', 'S')])] });
  const me = cellar([], [loc('rk', 'Rk', ['S'], 6), loc('sh', 'Sh', ['S'])]);
  let p = P.planImport(file, me, other({ places: 'choose', map: { a: 'rk', b: 'rk', c: 'rk' } }));
  assert.deepEqual(p.items.map(i => i.drink.stock[0].position), [null, null, null]); assert.equal(p.sum.noPosition, 3);
  p = P.planImport(file, me, other({ places: 'choose', map: { a: 'sh', b: 'sh', c: 'sh' } }));
  assert.deepEqual(p.items.map(i => i.drink.stock[0].position), [null, null, null]); assert.equal(p.sum.noPosition, 0);
});
test('their ratings and notes: in a separate box, never as mine; replaced, not repeated, on a second import', () => {
  const me = ME(); let p = P.planImport(DAD(), me, other({ overlap: 'same', notes: true }));
  const g = get(p, 'penfolds GRANGE')[0], n = get(p, 'New One')[0];
  assert.deepEqual([g.rating, g.review, g.importedNotes.length, g.importedNotes[0].rating, g.importedNotes[0].review, g.importedNotes[0].from], [95, 'Superb', 1, 88, 'Too heavy', 'Dad']);
  assert.deepEqual([n.rating, n.importedNotes[0].rating], [null, 91]);
  me.drinks = [{ ...g, price: 850, _v: 9 }]; p = P.planImport(DAD(), me, other({ overlap: 'same', notes: true, ticks: { n: false } }));
  assert.equal(p.items.length, 0);
  p = P.planImport(DAD(), me, other({ overlap: 'same', notes: true, from: ' Grandpa ', ticks: { n: false } }));   // the same notes under another name: renamed, not added
  assert.deepEqual(p.items[0].drink.importedNotes.map(x => [x.from, x.review]), [['Grandpa', 'Too heavy']]);
  const again = DAD(); again.drinks[0].review = 'Better now'; p = P.planImport(again, me, other({ overlap: 'same', notes: true, ticks: { n: false } }));
  assert.deepEqual(p.items[0].drink.importedNotes.map(x => x.review), ['Better now']);
});
test('just the list: every drink, no bottles, no locations; ticks are respected', () => {
  const p = P.planImport(DAD(), ME(), other({ bottles: false, places: null, ticks: { n: false } }));
  assert.deepEqual([p.sum.newDrinks, p.sum.bottles, p.locations.length, get(p, 'Finished One')[0].stock.length, get(p, 'New One').length], [1, 0, 2, 0, 0]);
});
test('what counts as the same drink', () => {
  const m = (a, b) => !!P.sameDrink({ type: 'whisky', name: 'Lagavulin', ...a }, [{ type: 'whisky', name: 'lagavulin ', ...b }], '');
  assert.ok(m({}, {})); assert.ok(m({ abv: 43 }, {})); assert.ok(m({ producer: 'X' }, {})); assert.ok(m({ abv: 43 }, { abv: 43 }));
  assert.ok(!m({ abv: 43 }, { abv: 46 })); assert.ok(!m({ caskType: 'Port' }, { caskType: 'Sherry' })); assert.ok(!m({ ageStatement: 16 }, {})); assert.ok(!m({ year: 2020 }, { year: 2019 })); assert.ok(!m({ producer: 'X' }, { producer: 'Y' })); assert.ok(!m({}, { type: 'wine' }));
  const two = [{ type: 'wine', name: 'A', producer: 'X' }, { type: 'wine', name: 'A', producer: 'Y' }];
  assert.equal(P.sameDrink({ type: 'wine', name: 'A' }, two, ''), null); assert.equal(P.sameDrink({ type: 'wine', name: 'A', producer: 'Y' }, two, ''), two[1]);
});
test('my backup, bring back missing: only lost drinks, with rating and finished list; shelf kept, renamed or deleted since', () => {
  const file = read({ locations: [FRIDGE, RACK, loc('old', 'Old Cupboard', ['S'], 4)], drinks: [
    dr('k', 'Kept', [bt('1', 'wine-fridge', 'Top')], { rating: 50 }), dr('l', 'Lost', [bt('1', 'wine-fridge', 'Top'), bt('2', 'wine-fridge', 'Door'), bt('3', 'rack', 'R1', { position: 1 }), bt('4', 'rack', 'R2', { position: 1 }), bt('5', 'old', 'S', { position: 3 }), bt('6', 'old', 'S', { status: 'finished', dateFinished: '2025-01-01' })], { rating: 93, review: 'mine' }),
    dr('r', 'Readded', [bt('1', 'rack', 'R1', { position: 2 })])] });
  const me = cellar([dr('k', 'Kept, renamed', []), dr('r2', 'Readded', []), dr('t', 'Taker', [bt('1', 'rack', 'R1', { position: 1 })])], [loc('wine-fridge', 'Kitchen Fridge', ['Top']), RACK]);
  const p = P.planImport(file, me, { whose: 'mine', how: 'missing', ticks: {} });
  assert.deepEqual(p.items.map(i => i.drink.id), ['l']);
  assert.deepEqual(spots(p.items[0].drink), [['wine-fridge', 'Top', null, 1], ['unassigned', 'No shelf yet', null, 1], ['rack', 'R1', null, 1], ['rack', 'R2', 1, 1], ['old', 'S', 3, 1], ['old', 'S', null, 1]]);
  assert.deepEqual([p.items[0].drink.rating, p.items[0].drink.review, p.sum.finished, p.sum.unassigned, p.sum.noPosition], [93, 'mine', 1, 1, 1]);
  assert.deepEqual(p.locations.map(l => l.name), ['Kitchen Fridge', 'Rack', 'Old Cupboard']);
});
test('files from before today, and damaged ones', () => {
  const file = read({ format: undefined, cellar: undefined, from: undefined, locations: [loc('r', 'R', ['S', '', 'S'], 60), { id: 'unassigned', name: 'Unassigned', slots: ['x'], system: true }], drinks: [
    dr('a', 'A', [bt('1', 'r', 'S', { position: 1, quantity: 3 }), bt('2', 'r', 'S', { position: 1 }), bt('3', 'r', 'S', { position: 55 }), bt('4', 'r', ''), bt('5', 'gone', 'S'), bt('5', 'r', 'Nope'), bt('6', 'unassigned', ''), bt('7', 'r', 'S', { quantity: 0 }), 'x'], { producer: { a: 1 }, review: ['x'], rating: 'ninety', year: '2019', price: -4, abv: NaN }),
    dr('a', 'Same id'), { type: 'beer', name: 'x' }, null, dr('b', '')] });
  const a = file.drinks[0];
  assert.deepEqual(file.locations, [loc('r', 'R', ['S', 'Shelf 1'], 48)]); assert.equal(file.drinks.length, 2); assert.notEqual(file.drinks[1].id, 'a');
  assert.deepEqual([a.producer, a.review, a.rating, a.year, a.price, a.abv], ['', '', null, 2019, null, null]);
  assert.deepEqual(spots(a), [['r', 'S', null, 2], ['r', 'S', 1, 1], ['r', 'S', null, 1], ['r', 'S', null, 1], ['r', 'Shelf 1', null, 1], ['unassigned', 'No shelf yet', null, 1], ['unassigned', 'No shelf yet', null, 1], ['unassigned', 'No shelf yet', null, 1]]);
  assert.deepEqual(file.tidy, { skipped: 3, positions: 4, places: 2, shelves: 1 }); assert.equal(new Set(a.stock.map(s => s.id)).size, a.stock.length);
  for (const t of ['', 'hello', '[]', 'null', '{}', '{"drinks":5}', '{"drinks":[1,2]}', '{"format":2,"drinks":[]}']) assert.ok(P.readCellarFile(t).error, t);
  assert.equal(read({ locations: [] }).locations.length, 0);                                                      // a new file: really no locations
  assert.equal(P.readCellarFile('{"drinks":[],"locations":[]}').file.locations.length, 5);                        // an old one: the standard ones
});

test('through the real Worker: random cellars and random answers; every bottle is accounted for and mine never changes', async () => {
  let seed = 7; const rnd = n => (seed = (seed * 1103515245 + 12345) % 2147483648) % n, pick = a => a[rnd(a.length)];
  for (let round = 0; round < 40; round++) {
    const U = await inviteAndLogin(ctx, `r${round}@example.test`), go = (m, p, body) => call(ctx.env, m, p, { token: U.token, body });
    const names = ['Alpha', 'Beta', 'Gamma', 'Delta', 'Eta'];
    const make = (k, ids) => { const locations = [loc('wine-fridge', 'Wine Fridge', pick([['Top', 'Door'], ['Top'], ['top', 'Low']])), loc(ids + 'r', pick(['Rack', 'Wine Fridge', 'Garage']), ['R1', 'R2'], pick([4, 12, null]))], used = new Set();
      const drinks = Array.from({ length: k }, (_, i) => dr(ids + i, pick(names), Array.from({ length: rnd(4) }, (_, j) => { const l = pick(locations), s = pick(l.slots), pos = l.positionsPerRow && rnd(3) ? 1 + rnd(l.positionsPerRow) : null, key = l.id + s + pos, free = pos && !used.has(key); used.add(key);
        return bt('b' + j, l.id, s, { position: free ? pos : null, quantity: free ? 1 : 1 + rnd(3), ...(rnd(5) ? {} : { position: null, status: 'finished', dateFinished: '2025-01-01' }) }); }), { year: pick([2019, 2020, null]), rating: pick([null, 90]), review: pick(['', 'words']), region: pick(['', 'Here']) }));
      return { locations, drinks }; };
    const A = make(1 + rnd(6), 'm'), start = P.planImport(read({ ...A, cellar: 'me' }), { drinks: [], locations: [] }, { whose: 'mine', how: 'replace' });
    const send = async p => { const c = (await go('GET', '/cellar')).body; const r = await go('POST', '/ops/import', { replace: p.replace, items: p.items, locations: p.locations, ...(p.replace ? { scale: p.scale } : {}), have: c.drinks.map(d => [d.id, d.version]), settingsVersion: c.settings.version }); assert.equal(r.status, 200, `round ${round} ${JSON.stringify(r.body)}`); };
    const now = async () => { const c = (await go('GET', '/cellar')).body; return { drinks: c.drinks.map(({ version, price_cents, ...d }) => ({ ...d, price: price_cents == null ? null : price_cents / 100, _v: version })), locations: c.settings.locations }; };
    const count = c => c.drinks.flatMap(P.stockIn).reduce((n, s) => n + s.quantity, 0);
    await send(start); const was = await now();
    assert.deepEqual([was.drinks.length, count(was)], [start.sum.newDrinks, start.sum.bottles]);
    const file = read({ ...make(1 + rnd(8), 't'), cellar: 'them' }), ch = other({ bottles: rnd(5) > 0, places: pick(['copy', 'unassigned', 'choose']), overlap: pick(['same', 'extra']), notes: !!rnd(2), map: { tr: pick(['new', 'unassigned', 'mr', 'wine-fridge']), 'wine-fridge': pick(['new', 'wine-fridge', 'mr']) } });
    const p = P.planImport(file, was, ch); await send(p); const is = await now();
    assert.equal(count(is), count(was) + p.sum.bottles); assert.equal(is.drinks.length, was.drinks.length + p.sum.newDrinks);
    assert.equal(p.sum.places.reduce((n, x) => n + x.n, 0) + p.sum.unassigned, p.sum.bottles);
    if (ch.bottles) assert.equal(p.sum.bottles + p.sum.skippedSame, count(file));
    assert.deepEqual(is.locations.slice(0, 2), was.locations);
    for (const d of was.drinks) { const e = is.drinks.find(x => x.id === d.id); for (const k of ['name', 'rating', 'review', 'price', 'year', 'tastingNotes']) assert.deepEqual(e[k], d[k]);
      for (const s of d.stock) { const t = e.stock.find(x => x.id === s.id); assert.ok(t && t.location === s.location && t.sublocation === s.sublocation && t.position === s.position && t.quantity >= s.quantity); } }
    for (const s of is.drinks.flatMap(P.stockIn)) if (s.location !== 'unassigned') { const l = is.locations.find(x => x.id === s.location); assert.ok(l && l.slots.includes(s.sublocation) && (s.position == null || s.position <= l.positionsPerRow)); }
    // the same file with the same answers again adds nothing; with "extra" it adds only what was left out before
    const again = P.planImport(file, is, ch); assert.deepEqual([again.sum.newDrinks, again.sum.bottles], [0, 0]);
    if (ch.bottles) { const extra = P.planImport(file, is, { ...ch, overlap: 'extra' }); assert.equal(extra.sum.bottles, p.sum.skippedSame); assert.equal(extra.locations.length <= is.locations.length + 2, true); }
    // undo: the copy put back gives the cellar from before
    const copy = P.readCellarFile(JSON.stringify({ app: 'My Cellar', format: 1, cellar: 'me', drinks: was.drinks.map(({ _v, ...d }) => d), locations: was.locations })).file;
    await send(P.planImport(copy, is, { whose: 'mine', how: 'replace' })); const back = await now(), bare = c => c.drinks.map(({ _v, ...d }) => d);
    assert.deepEqual(bare(back), bare(was)); assert.deepEqual(back.locations, was.locations);
  }
});
