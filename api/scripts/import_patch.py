"""Import from a file, 29 Dec 2026. Applied by build-web.py after audit3_patch.py.
 Settings > Import from a file. The page reads and tidies the file, works out the result (planImport, plain functions between the
 <import-plan> marks, tested by tests/import-plan.test.js), shows a summary, and sends it in one request (POST /ops/import): all or nothing."""
def rep(src, old, new, n=1):
    assert src.count(old) == n, (src.count(old), old[:110])
    return src.replace(old, new)

PLAN = r"""    // ─── Import from a file ────────────────────────────────────────────────
    // <import-plan>  Plain functions, no screen: tests/import-plan.test.js runs them on their own.
    const IMPORT_MAX = { drinks: 1000, chars: 1450000, locations: 100, entries: 200 };
    const NOTE_KEYS = ['nose', 'palate', 'finish'];
    let idNo = 0; const freshId = () => uid() + (idNo++).toString(36);   // many ids in the same moment stay different
    const same = (a, b) => plain(a).trim() === plain(b).trim();
    const blankV = v => v == null || String(v).trim() === '';

    // Reads a file into the page's own shape. It can come from anyone, so every field is checked: what is unusable becomes blank or is left out,
    // and `tidy` says what was changed. Returns { error } or { file }.
    function readCellarFile(text) {
      const obj = v => v !== null && typeof v === 'object' && !Array.isArray(v);
      let raw; try { raw = JSON.parse(String(text).replace(/^\uFEFF/, '')); } catch { return { error: 'This file cannot be read. Pick a file saved with Download my data.' }; }
      if (!obj(raw) || !Array.isArray(raw.drinks)) return { error: 'This is not a My Cellar file. Pick a file saved with Download my data.' };
      if (raw.format != null && raw.format !== 1) return { error: 'This file was made by a newer version of My Cellar. Refresh the page and try again.' };
      const tidy = { skipped: 0, positions: 0, places: 0, shelves: 0 };
      const isId = v => typeof v === 'string' && /^[A-Za-z0-9_-]{1,60}$/.test(v);
      const txt = (v, max = 300) => typeof v === 'string' ? v.slice(0, max) : typeof v === 'number' ? String(v) : '';
      const num = (v, lo, hi, whole) => { const n = typeof v === 'number' ? v : typeof v === 'string' && v.trim() ? Number(v) : NaN; return Number.isFinite(n) && n >= lo && n <= hi && (!whole || Number.isInteger(n)) ? n : null; };
      const date = v => typeof v === 'string' && /^\d{4}-\d\d-\d\d/.test(v) ? v.slice(0, 10) : null;
      const notes = v => Object.fromEntries(NOTE_KEYS.map(k => [k, txt(obj(v) ? v[k] : '', 5000)]));

      // Locations. Older files with an empty list came from people who never changed the standard ones.
      const listed = Array.isArray(raw.locations) ? raw.locations.filter(l => obj(l) && !l.system && l.id !== 'unassigned') : [];
      const source = listed.length || (raw.format === 1 && Array.isArray(raw.locations)) ? listed : DEFAULT_LOCATIONS.filter(l => !l.system);
      const locations = [], blankShelf = new Map();
      for (const l of source.slice(0, IMPORT_MAX.locations)) {
        const id = isId(l.id) && !locations.some(x => x.id === l.id) ? l.id : freshId(), slots = [];
        for (const s of (Array.isArray(l.slots) ? l.slots : []).slice(0, 200)) {
          let name = txt(s, 100).trim(); if (!name) { let n = 1; while (slots.includes(`Shelf ${n}`)) n++; name = `Shelf ${n}`; blankShelf.set(id, name); tidy.shelves++; }
          if (!slots.includes(name)) slots.push(name);
        }
        const pos = num(l.positionsPerRow, 1, 1000, true);
        locations.push({ id, name: txt(l.name, 100).trim() || 'Location', slots, positionsPerRow: pos == null ? null : Math.min(pos, MAX_POSITIONS) });
      }
      const at = new Map(locations.map(l => [l.id, l]));

      const held = new Set(), usedIds = new Set(), drinks = [];
      for (const d of raw.drinks) {
        if (!obj(d) || (d.type !== 'wine' && d.type !== 'whisky') || !txt(d.name).trim()) { tidy.skipped++; continue; }
        const id = isId(d.id) && !usedIds.has(d.id) ? d.id : freshId(); usedIds.add(id);
        const stock = [], seen = new Set();
        for (const s of Array.isArray(d.stock) ? d.stock : []) {
          const quantity = obj(s) ? num(s.quantity, 1, 100000, true) : null;
          if (quantity == null || (s.status !== 'in_stock' && s.status !== 'finished')) continue;
          const bid = isId(s.id) && !seen.has(s.id) ? s.id : freshId(); seen.add(bid);
          const e = { id: bid, location: txt(s.location, 100) || 'unassigned', sublocation: txt(s.sublocation, 100), position: num(s.position, 1, 10000, true), quantity, dateAdded: date(s.dateAdded), status: s.status, dateFinished: s.status === 'finished' ? date(s.dateFinished) : null };
          if (e.status === 'in_stock') {
            const loc = at.get(e.location);
            if (loc && !e.sublocation.trim() && blankShelf.has(loc.id)) e.sublocation = blankShelf.get(loc.id);
            if (!loc || (loc.slots.length > 0 && !loc.slots.includes(e.sublocation))) { if (e.location !== 'unassigned') tidy.places += quantity; Object.assign(e, { location: 'unassigned', sublocation: UNASSIGNED_SHELF, position: null }); }
            else if (e.position != null) {   // one bottle per position: the first keeps it, any other keeps only the shelf
              const k = JSON.stringify([e.location, e.sublocation, e.position]);
              if (!loc.positionsPerRow || e.position > loc.positionsPerRow || held.has(k)) { e.position = null; tidy.positions += quantity; }
              else { held.add(k); if (quantity > 1) { stock.push({ ...e, id: freshId(), quantity: quantity - 1, position: null }); e.quantity = 1; tidy.positions += quantity - 1; } }
            }
          }
          stock.push(e);
        }
        const imp = (Array.isArray(d.importedNotes) ? d.importedNotes : []).filter(obj).slice(0, 20).map(n => ({ cellar: txt(n.cellar, 64), drink: txt(n.drink, 64), from: txt(n.from, 80), date: txt(n.date, 40), rating: num(n.rating, 0, 100), review: txt(n.review, 5000), reviewDate: txt(n.reviewDate, 40), tastingNotes: notes(n.tastingNotes) }));
        const marks = (Array.isArray(d.imported) ? d.imported : []).filter(obj).slice(0, 20).map(n => ({ cellar: txt(n.cellar, 64), drink: txt(n.drink, 64), bottles: (Array.isArray(n.bottles) ? n.bottles : []).filter(isId).slice(0, 1000) }));
        drinks.push({ id, type: d.type, name: txt(d.name).trim(), producer: txt(d.producer), year: num(d.year, 1800, 2100, true), isNV: d.isNV === true, price: num(d.price, 0, 1000000),
          wineColor: txt(d.wineColor, 40) || 'red', grape: txt(d.grape), region: txt(d.region), appellation: txt(d.appellation), whiskyStyle: txt(d.whiskyStyle, 40) || 'other', whiskyRegion: txt(d.whiskyRegion),
          ageStatement: num(d.ageStatement, 0, 200, true), isNAS: d.isNAS === true, abv: num(d.abv, 0, 100), caskType: txt(d.caskType), mashBill: txt(d.mashBill),
          rating: num(d.rating, 0, 100), review: txt(d.review, 10000), reviewDate: date(d.reviewDate) || '', expertRating: num(d.expertRating, 0, 100), expertSource: txt(d.expertSource), tastingNotes: notes(d.tastingNotes),
          ...(imp.length ? { importedNotes: imp } : {}), ...(marks.length ? { imported: marks } : {}), stock });
      }
      if (!drinks.length && raw.drinks.length) return { error: 'No drinks in this file can be read. Pick a file saved with Download my data.' };
      const scale = (Array.isArray(raw.scale) ? raw.scale : []).filter(c => Array.isArray(c) && num(c[0], 0, 100, true) != null && txt(c[1], 50).trim()).slice(0, 20).map(c => [num(c[0], 0, 100, true), txt(c[1], 50)]);
      return { file: { cellar: isId(raw.cellar) ? raw.cellar : '', from: txt(raw.from, 80).trim(), saved: date(raw.exportedAt), drinks, locations, scale: scale.length ? scale : null, tidy } };
    }

    // The drink of mine that is the same as `d`, or null. The same name, vintage and age, and nothing that says otherwise (producer, ABV, cask).
    // A drink that came from this cellar before is recognised even if it was renamed since.
    function sameDrink(d, mine, cellar) {
      const mark = cellar && mine.find(m => (m.imported || []).some(x => x.cellar === cellar && x.drink === d.id)); if (mark) return mark;
      const clash = (a, b) => !blankV(a) && !blankV(b) && !same(a, b);
      const hits = mine.filter(m => m.type === d.type && same(m.name, d.name) && (m.year || null) === (d.year || null) && (m.ageStatement || null) === (d.ageStatement || null) && !clash(m.producer, d.producer) && !clash(m.abv, d.abv) && !clash(m.caskType, d.caskType));
      return hits.find(m => same(m.producer, d.producer)) || (hits.length === 1 ? hits[0] : null);
    }
    const stockIn = d => d.stock.filter(s => s.status === 'in_stock');
    const hasOwnWords = d => d.rating != null || !blankV(d.review) || NOTE_KEYS.some(k => !blankV(d.tastingNotes?.[k]));

    // Which drinks of the file can come in, and which are ticked to start with.
    function importChoices(file, cur, ch) {
      if (ch.whose === 'mine') return file.drinks.filter(d => !cur.drinks.some(m => m.id === d.id) && !sameDrink(d, cur.drinks, '')).map(d => ({ drink: d, mine: null, on: true }));
      return file.drinks.map(d => ({ drink: d, mine: sameDrink(d, cur.drinks, file.cellar), on: !ch.bottles || stockIn(d).length > 0 }));
    }

    // Works out the whole result without changing anything.
    // ch: { whose:'mine'|'other', how:'replace'|'missing', bottles, places:'copy'|'unassigned'|'choose', map:{ theirLocationId: 'new'|'unassigned'|myLocationId }, overlap:'same'|'extra', notes, from (the name shown with the notes), ticks:{ drinkId: bool } }
    function planImport(file, cur, ch, now = today()) {
      const sum = { newDrinks: 0, touched: 0, filled: 0, bottles: 0, finished: 0, places: [], unassigned: 0, noPosition: 0, known: 0, skippedSame: 0, notes: 0, notesTooLong: 0, locations: 0, overlap: 0 };
      const done = (items, locations, scale, replace) => {
        const body = { replace, items: items.map(d => ({ drink: toApiDrink(d), version: d._v ?? null })), locations: locations.filter(l => !l.system), scale };
        const error = body.items.length > IMPORT_MAX.drinks ? `This is more than ${IMPORT_MAX.drinks.toLocaleString('en')} drinks, which is the most that can be imported at once.`
          : JSON.stringify(body).length > IMPORT_MAX.chars ? 'This is too much text to import at once. Try fewer drinks.'
          : body.locations.length > IMPORT_MAX.locations ? `You would have more than ${IMPORT_MAX.locations} locations. Put some of theirs in your own, or in Unassigned.`
          : items.some(d => d.stock.length > IMPORT_MAX.entries) ? 'One drink would have too many separate bottle entries. Untick it and try again.' : null;
        return { ...body, sum, error };
      };
      if (ch.whose === 'mine' && ch.how === 'replace') {
        sum.newDrinks = file.drinks.length; sum.bottles = countOf(file.drinks.flatMap(stockIn)); sum.finished = countOf(file.drinks.flatMap(d => d.stock.filter(s => s.status === 'finished')));
        sum.locations = file.locations.length; sum.notes = file.drinks.filter(hasOwnWords).length;
        return done(file.drinks, file.locations, file.scale || DEFAULT_SCALE, true);
      }

      const locations = [...cur.locations.filter(l => !l.system)], added = new Map(), placed = new Map();
      const taken = new Set(cur.drinks.flatMap(stockIn).filter(s => s.position != null).map(s => `${s.location}:${s.sublocation}:${s.position}`));
      const byId = id => locations.find(l => l.id === id), theirs = id => file.locations.find(l => l.id === id);
      const freeName = n => { let name = n, i = 2; while (locations.some(l => same(l.name, name))) name = `${n} (${i++})`; return name; };
      const copyId = id => { let h = 5381; for (const c of `${file.cellar}|${id}`) h = ((h * 33) ^ c.charCodeAt(0)) >>> 0; return `c${h.toString(36)}-${id}`.slice(0, 60); };   // the same every time, so a second import finds the copy
      function addPlace(l, id) { const copy = { ...l, id, name: freeName(l.name) }; locations.push(copy); added.set(id, copy.name); sum.locations++; return copy; }
      const putAt = (loc, e, isNew) => {
        const shelf = loc.slots.find(s => s === e.sublocation) || loc.slots.find(s => same(s, e.sublocation)) || (loc.slots.length ? null : e.sublocation);
        if (shelf == null) return null;
        const k = `${loc.id}:${shelf}:${e.position}`, ok = loc.positionsPerRow && e.position != null && e.quantity === 1 && e.position <= loc.positionsPerRow && !taken.has(k);
        if (ok) taken.add(k); else if (loc.positionsPerRow) sum.noPosition += e.quantity;
        const p = placed.get(loc.id) || { name: loc.name, n: 0, isNew: added.has(loc.id) }; p.n += e.quantity; placed.set(loc.id, p);
        return { location: loc.id, sublocation: shelf, position: ok ? e.position : null };
      };
      function place(e) {
        const l = theirs(e.location); let to = null;
        if (l && ch.whose === 'mine') to = putAt(byId(l.id) || addPlace(l, l.id), e);
        else if (l) {
          const want = ch.places === 'unassigned' ? 'unassigned' : ch.places === 'choose' ? ch.map?.[l.id] || 'new' : 'new';
          if (want !== 'unassigned') { const loc = want === 'new' ? byId(copyId(l.id)) || addPlace(l, copyId(l.id)) : byId(want); to = loc && putAt(loc, want === 'new' ? e : { ...e, position: null }); }   // in one of mine: never a position by itself, the person picks it
        }
        if (!to) sum.unassigned += e.quantity;
        sum.bottles += e.quantity;
        return { ...e, ...(to || { location: 'unassigned', sublocation: UNASSIGNED_SHELF, position: null }) };
      }

      const ticked = importChoices(file, cur, ch).filter(c => ch.ticks?.[c.drink.id] ?? c.on), out = new Map();
      if (ch.whose === 'mine') {
        for (const { drink } of ticked) {
          sum.newDrinks++; sum.finished += countOf(drink.stock.filter(s => s.status === 'finished')); if (hasOwnWords(drink)) sum.notes++;
          out.set(drink.id, { ...drink, stock: drink.stock.map(e => e.status === 'in_stock' ? place(e) : e) });
        }
      } else for (const { drink: d, mine } of ticked) {
        const cellar = file.cellar || 'unmarked', base = mine ? out.get(mine.id) || mine : null;
        const mark = (base?.imported || []).find(x => x.cellar === cellar && x.drink === d.id), known = new Set(mark?.bottles || []);
        let entries = ch.bottles ? stockIn(d) : [];
        sum.known += countOf(entries.filter(e => known.has(e.id))); entries = entries.filter(e => !known.has(e.id));
        if (mine && entries.length && stockIn(mine).length) { sum.overlap++; if (ch.overlap !== 'extra') { sum.skippedSame += countOf(entries); entries = []; } }
        let next;
        if (!base) { next = { ...d, id: freshId(), rating: null, review: '', reviewDate: '', tastingNotes: { nose: '', palate: '', finish: '' }, stock: [] }; delete next.importedNotes; delete next.imported; sum.newDrinks++; }
        else {
          const fill = {};
          for (const k of ['producer', 'grape', 'region', 'appellation', 'whiskyRegion', 'abv', 'caskType', 'mashBill']) if (blankV(base[k]) && !blankV(d[k])) fill[k] = d[k];
          if (base.expertRating == null && d.expertRating != null) Object.assign(fill, { expertRating: d.expertRating, expertSource: d.expertSource });
          next = { ...base, ...fill }; if (Object.keys(fill).length) sum.filled++;
        }
        const before = next;
        if (ch.notes && hasOwnWords(d)) {
          const note = { cellar, drink: d.id, from: (ch.from ?? file.from).trim().slice(0, 80), date: now, rating: d.rating, review: d.review, reviewDate: d.reviewDate, tastingNotes: d.tastingNotes };
          const words = n => JSON.stringify([n.from || '', n.rating ?? null, n.review || '', n.reviewDate || '', ...NOTE_KEYS.map(k => n.tastingNotes?.[k] || '')]);
          const had = next.importedNotes || [], prior = had.find(n => n.cellar === cellar && n.drink === d.id);   // from an earlier import: replaced if it changed since, or gets another name
          if (!prior || words(prior) !== words(note)) {
            const withNote = { ...next, importedNotes: [...had.filter(n => n !== prior), note].slice(-20) };
            if (JSON.stringify({ ...withNote, stock: [] }).length > 19000) sum.notesTooLong++; else { sum.notes++; next = withNote; }
          }
        }
        if (entries.length) next = { ...next, stock: entries.map(e => ({ ...place(e), id: freshId(), status: 'in_stock', dateFinished: null })).reduce(joinStock, next.stock || []) };
        if (!base || entries.length) next = { ...next, imported: [...(next.imported || []).filter(x => x !== mark), { cellar, drink: d.id, bottles: [...known, ...entries.map(e => e.id)] }].slice(-20) };
        if (!base || next !== before || JSON.stringify({ ...before, _v: 0 }) !== JSON.stringify({ ...base, _v: 0 })) { out.set(next.id, next); if (mine) sum.touched = [...out.values()].filter(x => x._v != null).length; }
      }
      sum.places = [...placed.values()];
      return done([...out.values()], locations, null, false);
    }
    // </import-plan>

"""

VIEW = r"""    // One tap picks an answer. Used by the import questions.
    function Choice({ label, options, value, onChange }) {
      return (<div role="radiogroup" aria-label={label} style={{marginBottom:'22px',scrollMarginTop:'12px'}}>
        <h2 style={{fontSize:'14px',fontWeight:'600',color:'#E8DCC8',marginBottom:'9px',lineHeight:'1.4'}}>{label}</h2>
        {options.map(([v, title, text]) => { const on = value === v; return (
          <button key={String(v)} type="button" role="radio" aria-checked={on} onClick={e=>{ const g = e.currentTarget.parentElement; onChange(v); setTimeout(()=>g.scrollIntoView({ block:'start', behavior:'smooth' }), 60); }} style={{display:'flex',gap:'12px',alignItems:'flex-start',width:'100%',textAlign:'left',minHeight:'52px',padding:'12px 14px',marginBottom:'7px',borderRadius:'8px',border:`1px solid ${on?'#C8922A':'#2A1E16'}`,background:on?'#1C1208':'#0F0906'}}>
            <span aria-hidden="true" style={{width:'18px',height:'18px',borderRadius:'50%',border:`2px solid ${on?'#C8922A':'#5A4838'}`,background:on?'radial-gradient(#C8922A 45%, transparent 50%)':'none',flexShrink:0,marginTop:'1px'}}/>
            <span><span style={{display:'block',fontSize:'13px',fontWeight:'600',color:on?'#E8C170':'#C0A890'}}>{title}</span>{text && <span style={{display:'block',fontSize:'12px',color:'#A3886E',lineHeight:'1.5',marginTop:'3px'}}>{text}</span>}</span>
          </button>); })}
      </div>);
    }
    const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
    const listNames = a => a.length > 4 ? `${a.slice(0, 3).join(', ')} and ${a.length - 3} more` : a.length > 1 ? `${a.slice(0, -1).join(', ')} and ${a[a.length - 1]}` : a[0] || '';

    function ImportView({ user, drinks, locations, onClose, onSaveCopy, onImport }) {
      const [file, setFile] = useState(null), [fileNo, setFileNo] = useState(0), [err, setErr] = useState('');
      const START = { whose: null, how: null, bottles: null, places: null, map: {}, overlap: null, notes: false, ticks: {} };
      const [ch, setCh] = useState(START);
      const [showList, setShowList] = useState(false);
      const [copy, setCopy] = useState(null);      // name of the saved copy
      const [phrase, setPhrase] = useState(''), [busy, setBusy] = useState(false);
      const saving = useContext(SavingCtx);
      const set = p => { setCh(c => ({ ...c, ...p })); setPhrase(''); };
      function open(text) {
        const r = readCellarFile(text); setCh(START); setShowList(false); setPhrase(''); setErr(r.error || ''); setFile(r.file || null); setFileNo(n => n + 1);
      }
      async function pick(e) {
        const f = e.target.files && e.target.files[0]; e.target.value = ''; if (!f) return;
        if (f.size > 20000000) { setFile(null); setErr('This file is too big to be a My Cellar file.'); return; }
        try { open(await f.text()); } catch { setFile(null); setErr('This file could not be opened. Try again.'); }
      }
      const cur = useMemo(() => ({ drinks, locations }), [drinks, locations]);
      const mine = ch.whose === 'mine', replace = mine && ch.how === 'replace', missing = mine && ch.how === 'missing', other = ch.whose === 'other';
      const choices = useMemo(() => file && (missing || (other && ch.bottles !== null)) ? importChoices(file, cur, ch) : [], [file, cur, ch.whose, ch.how, ch.bottles]);
      const isOn = c => ch.ticks[c.drink.id] ?? c.on, on = choices.filter(isOn);
      const theirPlaces = file && other && ch.bottles ? file.locations.map(l => ({ l, n: countOf(on.flatMap(c => stockIn(c.drink)).filter(s => s.location === l.id)) })).filter(x => x.n > 0) : [];
      const placesDone = !ch.bottles || ch.places !== null || !theirPlaces.length;
      const plan = useMemo(() => file && (replace || missing || (other && ch.bottles !== null && placesDone)) ? planImport(file, cur, ch) : null, [file, cur, ch, placesDone]);
      const needOverlap = other && plan && plan.sum.overlap > 0, ready = plan && (!needOverlap || ch.overlap !== null);
      const s = plan && plan.sum, nothing = ready && !replace && !plan.items.length, empty = !drinks.length;
      const words = file && other ? on.filter(c => hasOwnWords(c.drink)).length : 0;
      const phraseOk = !replace || empty || phrase.trim().toUpperCase() === 'REPLACE';
      const canGo = ready && !plan.error && !nothing && (empty || copy) && phraseOk && !busy && !saving;
      async function saveCopy() { setErr(''); try { setCopy(await onSaveCopy()); } catch (e) { setErr(e.message || 'The copy could not be saved. Try again.'); } }
      async function go() {
        if (!canGo) return; setBusy(true);
        const ok = await onImport(now => planImport(file, now, ch), JSON.stringify(s), { replace, missing });
        setBusy(false); if (!ok) { setCopy(null); setPhrase(''); }
      }
      const p = {fontSize:'13px',color:'#B8A088',lineHeight:'1.6'}, card = {background:'#0F0906',border:'1px solid #1C1208',borderRadius:'8px',padding:'14px 16px',marginBottom:'22px'}, h = {fontSize:'14px',fontWeight:'600',color:'#E8DCC8',marginBottom:'9px'};
      const tidy = file && [
        file.tidy.skipped && `${plural(file.tidy.skipped, 'entry', 'entries')} could not be read and will be left out.`,
        file.tidy.positions && `${bottlesText(file.tidy.positions)} shared a position or had one that does not exist, so ${file.tidy.positions === 1 ? 'it keeps its' : 'they keep their'} shelf and will show "No position yet".`,
        file.tidy.places && `${bottlesText(file.tidy.places)} had a location or shelf that is not in the file, so ${file.tidy.places === 1 ? 'it goes' : 'they go'} to Unassigned.`,
        file.tidy.shelves && `${plural(file.tidy.shelves, 'shelf', 'shelves')} had no name and got one, such as Shelf 1.`].filter(Boolean);
      const lines = !ready ? [] : replace ? [
        `Your cellar will have ${plural(s.newDrinks, 'drink')}, ${bottlesText(s.bottles)} and ${plural(s.locations, 'location')}.`,
        s.finished > 0 && `The finished list comes back with ${bottlesText(s.finished)}.`,
        'Ratings, notes and rating labels will be as they are in the file.',
        !empty && `Everything you have now is deleted: ${plural(drinks.length, 'drink')} and ${bottlesText(countOf(drinks.flatMap(inStockEntries)))}.`] : [
        s.newDrinks > 0 && (missing ? `${plural(s.newDrinks, 'drink comes', 'drinks come')} back${s.notes ? `, with ${s.newDrinks === 1 ? 'its' : 'their'} rating and notes` : ''}.` : `${plural(s.newDrinks, 'new drink')}.`),
        s.touched > 0 && `Added to ${plural(s.touched, 'drink')} you already have.${s.filled ? ` Blank details, such as region, are filled in on ${s.filled}.` : ''}`,
        s.bottles > 0 && `${bottlesText(s.bottles)}:`,
        ...s.places.map(x => [`${x.n} in ${x.name}${x.isNew ? (missing ? ', which comes back' : ', a new location') : ''}`]),
        s.unassigned > 0 && [`${s.unassigned} in Unassigned`],
        s.noPosition > 0 && `${bottlesText(s.noPosition)} will show "No position yet".`,
        s.finished > 0 && `${bottlesText(s.finished)} on your finished list.`,
        s.skippedSame > 0 && `${bottlesText(s.skippedSame)} not added, because you said they are the same ones.`,
        s.known > 0 && `${bottlesText(s.known)} not added, because you imported ${s.known === 1 ? 'it' : 'them'} before.`,
        other && ch.notes && s.notes > 0 && `Their ratings and notes on ${plural(s.notes, 'drink')}, in a separate box.`,
        s.notesTooLong > 0 && `Notes on ${plural(s.notesTooLong, 'drink')} are too long and are left out.`,
        !nothing && 'Nothing you have written, rated or set up changes.'];
      const what = replace ? 'Replace my cellar' : missing ? `Bring back ${plural(s ? s.newDrinks : 0, 'drink')}` : !s ? '' : [s.newDrinks && plural(s.newDrinks, 'drink'), s.bottles && bottlesText(s.bottles)].filter(Boolean).join(' and ') ? `Add ${[s.newDrinks && plural(s.newDrinks, 'drink'), s.bottles && bottlesText(s.bottles)].filter(Boolean).join(' and ')}` : 'Add to my drinks';
      const tick = c => (<label key={c.drink.id} style={{display:'flex',gap:'12px',alignItems:'center',minHeight:'48px',padding:'6px 0',borderBottom:'1px solid #160E08',cursor:'pointer'}}>
        <input type="checkbox" checked={isOn(c)} onChange={()=>set({ ticks: { ...ch.ticks, [c.drink.id]: !isOn(c) } })} style={{width:'20px',height:'20px',flexShrink:0,accentColor:'#C8922A'}}/>
        <span style={{minWidth:0}}><span style={{display:'block',fontSize:'13px',color:'#C0A890'}}>{drinkTitle(c.drink)}</span>
          <span style={{display:'block',fontSize:'12px',color:'#9A836C'}}>{[c.drink.producer, ch.bottles === false ? null : stockIn(c.drink).length ? bottlesText(countOf(stockIn(c.drink))) : !(mine && c.drink.stock.length) && 'No bottles', mine && c.drink.stock.some(e => e.status === 'finished') && `${countOf(c.drink.stock.filter(e => e.status === 'finished'))} finished`, c.mine && 'you have this drink'].filter(Boolean).join(' · ')}</span></span>
      </label>);
      const group = (title, list) => list.length > 0 && (<div style={{marginTop:'12px'}}>
        <div style={{display:'flex',alignItems:'center',gap:'8px',justifyContent:'space-between'}}><span style={{fontSize:'12px',color:'#A88C71'}}>{title} · {list.filter(isOn).length} of {list.length} ticked</span>
          <Btn onClick={()=>{ const all = list.every(isOn); set({ ticks: { ...ch.ticks, ...Object.fromEntries(list.map(c => [c.drink.id, !all])) } }); }}>{list.every(isOn) ? 'Untick all' : 'Tick all'}</Btn></div>
        {list.map(tick)}
      </div>);

      return (<div style={{flex:1,overflow:'auto'}}>
        <div style={{padding:'14px 18px 12px',borderBottom:'1px solid #160E08',display:'flex',alignItems:'center',gap:'12px'}}>
          <button onClick={onClose} aria-label="Back" style={{background:'none',border:'none',color:'#C8922A',fontSize:'20px',width:'44px',height:'44px',marginLeft:'-10px',lineHeight:1}}>←</button>
          <h1 style={{fontFamily:"'Playfair Display', serif",fontSize:'20px',fontWeight:'700',color:'#F0E6D3'}}>Import from a file</h1>
        </div>
        <fieldset disabled={busy} style={{border:0,margin:0,minWidth:0,padding:'16px 18px 150px',maxWidth:'580px'}}>
          <div style={card}>
            {!file ? <p style={{...p,marginBottom:'12px'}}>Pick a file that was saved with Download my data, by you or someone else. You see a summary first, and nothing changes until you confirm.</p>
              : <><div style={{fontSize:'14px',color:'#E8DCC8',fontWeight:'600'}}>{file.from ? `${file.from}'s file` : 'This file'}</div>
                <p style={{...p,margin:'3px 0 10px'}}>{plural(file.drinks.length, 'drink')}, {bottlesText(countOf(file.drinks.flatMap(stockIn)))}, {plural(file.locations.length, 'location')}{file.saved ? `. Saved ${niceDate(file.saved)}` : ''}</p>
                {tidy.map(t => <p key={t} style={{fontSize:'12px',color:'#E0A070',lineHeight:'1.5',marginBottom:'8px'}}>⚠ {t}</p>)}</>}
            <label style={{display:'inline-flex',alignItems:'center',minHeight:'44px',padding:'8px 16px',borderRadius:'5px',fontSize:'13px',cursor:'pointer',...(file?{border:'1px solid #3A2818',color:'#B09070'}:{background:'#C8922A',color:'#0C0806',fontWeight:'700'})}}>
              {file ? 'Choose another file' : 'Choose a file'}
              <input type="file" accept=".json,application/json" onChange={pick} aria-label="Choose a file" style={{position:'absolute',opacity:0,width:'1px',height:'1px',padding:0,border:0}}/>
            </label>
            {/* test files */}
            {err && <div role="alert" style={{...errText,marginTop:'10px'}}>{err}</div>}
          </div>

          {file && <Choice key={fileNo} label="Whose cellar is this?" value={ch.whose} onChange={v=>set({ ...START, whose: v })} options={[
            ['mine', 'Mine', file.cellar && file.cellar === user.id ? 'This file was saved from your cellar.' : 'A backup of my own cellar.'],
            ['other', "Someone else's", file.cellar && file.cellar !== user.id ? 'This file was saved from another account.' : 'Their drinks are added to mine.']]}/>}

          {file && mine && <Choice label="What do you want to do?" value={ch.how} onChange={v=>set({ how: v, ticks: {} })} options={[
            ['replace', 'Replace everything', 'Your cellar goes back to exactly what is in the file. What you have now is deleted.'],
            ['missing', 'Bring back missing drinks', 'Adds only drinks you no longer have, with their bottles, finished bottles, rating and notes. Everything else stays as it is.']]}/>}

          {file && other && <Choice label="Are you getting their bottles?" value={ch.bottles} onChange={v=>set({ bottles: v, ticks: {}, places: null, overlap: null })} options={[
            [true, 'Yes, their bottles are now in my cellar', null], [false, 'No, I just want their list of drinks', 'Drinks are added without bottles.']]}/>}

          {theirPlaces.length > 0 && <Choice label="Where do the bottles go?" value={ch.places} onChange={v=>set({ places: v })} options={[
            ['copy', 'Copy their locations', `Adds ${listNames(theirPlaces.map(x => x.l.name))} next to yours. Every bottle keeps its shelf.`],
            ['unassigned', 'Put them all in Unassigned', 'You place each bottle yourself afterwards.'],
            ['choose', 'Choose for each location', 'For example, when some of them are the same place as yours.']]}/>}
          {theirPlaces.length > 0 && ch.places === 'choose' && <div style={{...card,marginTop:'-12px'}}>
            {theirPlaces.map(({ l, n }) => (<div key={l.id} style={{marginBottom:'12px'}}><FField label={`${l.name} · ${bottlesText(n)}`}>
              <select value={ch.map[l.id] || 'new'} onChange={e=>set({ map: { ...ch.map, [l.id]: e.target.value } })}>
                <option value="new">Add as a new location</option>
                {locations.filter(x => !x.system).map(x => <option key={x.id} value={x.id}>Put in my {x.name}</option>)}
                <option value="unassigned">Put in Unassigned</option>
              </select></FField>
              {locations.find(x => x.id === ch.map[l.id])?.positionsPerRow > 0 && <p style={{fontSize:'12px',color:'#E8C170',lineHeight:'1.5',marginTop:'6px'}}>This one has numbered positions. Their bottles go to the shelf and show "No position yet". You pick each position after the import: open the drink and tap Move.</p>}</div>))}
            <p style={{fontSize:'12px',color:'#A3886E',lineHeight:'1.5'}}>In your own locations, bottles go to the shelf with the same name. If there is none, they go to Unassigned.</p>
          </div>}

          {needOverlap && <Choice label={`You both have ${s.overlap === 1 ? '1 of these drinks' : `${s.overlap} of these drinks`}. Are their bottles the same ones you have?`} value={ch.overlap} onChange={v=>set({ overlap: v })} options={[
            ['same', 'Yes, the same bottles', "They are not added, so nothing is counted twice."], ['extra', 'No, they are extra bottles', 'They are added to your drink.']]}/>}

          {choices.length > 0 && <div style={card}>
            <button type="button" onClick={()=>setShowList(!showList)} aria-expanded={showList} style={{display:'flex',justifyContent:'space-between',alignItems:'center',width:'100%',minHeight:'44px',background:'none',border:'none',padding:0,textAlign:'left',color:'#C0A890',fontSize:'13px',fontWeight:'600'}}>
              <span>Choose drinks · {on.length} of {choices.length} ticked</span><span style={{color:'#94816A'}}>{showList?'▲':'▼'}</span></button>
            {!showList && ch.bottles && choices.some(c => !c.on) && <p style={{fontSize:'12px',color:'#A3886E',lineHeight:'1.5'}}>Drinks they have no bottles of are not ticked.</p>}
            {showList && (ch.bottles ? <>{group('With bottles', choices.filter(c => c.on))}{group('Without bottles', choices.filter(c => !c.on))}</> : group('Drinks', choices))}
          </div>}

          {ready && <div style={{...card,borderColor:replace&&!empty?'#8B2020':'#C8922A55'}}>
            <h2 style={h}>{nothing ? 'Nothing to add' : 'What will happen'}</h2>
            {other && words > 0 && <label style={{display:'flex',gap:'12px',alignItems:'center',minHeight:'48px',cursor:'pointer',marginBottom:'6px'}}>
              <input type="checkbox" checked={ch.notes} onChange={()=>set({ notes: !ch.notes })} style={{width:'20px',height:'20px',flexShrink:0,accentColor:'#C8922A'}}/>
              <span style={{fontSize:'13px',color:'#C0A890',lineHeight:'1.5'}}>Include their ratings and notes, shown separately from mine</span></label>}
            {other && ch.notes && words > 0 && <div style={{margin:'0 0 12px 32px'}}><FField label="Whose notes are they?"><input value={ch.from ?? file.from} maxLength={80} placeholder="For example Dad" onChange={e=>set({ from: e.target.value })} style={{maxWidth:'240px'}}/></FField>
              <div style={{fontSize:'12px',color:'#A3886E',marginTop:'5px'}}>Shown on each drink as "{(ch.from ?? file.from).trim() ? `${(ch.from ?? file.from).trim()}'s notes` : 'Imported notes'}".</div></div>}
            {nothing && <p style={p}>{missing ? (choices.length ? 'Tick at least one drink.' : 'You still have every drink in this file.') : on.length ? 'You already have everything you ticked.' : 'Tick at least one drink.'}</p>}
            {!nothing || s.known || s.skippedSame ? lines.filter(Boolean).map((t, i) => Array.isArray(t) ? <p key={i} style={{...p,paddingLeft:'16px'}}>{t[0]}</p> : <p key={i} style={{...p,marginTop:i?'6px':0}}>{t}</p>) : null}
            {plan.error && <div role="alert" style={{...errText,marginTop:'10px'}}>{plan.error}</div>}
          </div>}

          {ready && !nothing && !plan.error && <div>
            {!empty && <div style={{marginBottom:'18px'}}>
              <h2 style={h}>First, save a copy of your cellar</h2>
              <p style={{...p,marginBottom:'10px'}}>If you change your mind, import the copy as Mine and choose Replace everything. Anything you add after this import would then be lost.</p>
              <Btn onClick={saveCopy} style={{minHeight:'44px',color:'#C0A890'}}>{copy ? 'Save it again' : 'Save a copy'}</Btn>
              {copy && <p role="status" style={{...p,color:'#C4DCA0',marginTop:'8px'}}>Check that {copy} is in your downloads before you go on.</p>}
            </div>}
            {replace && !empty && copy && <FField label="Type REPLACE to confirm"><input value={phrase} onChange={e=>setPhrase(e.target.value)} placeholder="REPLACE" autoCapitalize="characters" autoComplete="off" style={{maxWidth:'220px'}}/></FField>}
            <div style={{display:'flex',gap:'8px',flexWrap:'wrap',marginTop:'14px'}}>
              <Btn onClick={go} disabled={!canGo} variant={replace && !empty ? 'danger' : 'primary'} style={{fontSize:'13px',padding:'11px 20px',minHeight:'48px',opacity:canGo||busy?1:.45}}>{busy ? 'Importing…' : what}</Btn>
              <Btn onClick={onClose} style={{fontSize:'13px',padding:'11px 20px',minHeight:'48px'}}>Cancel</Btn>
            </div>
          </div>}
        </fieldset>
      </div>);
    }

    // Someone else's rating and notes on a drink, never mixed with the person's own.
    const NotesCtx = createContext(null);
    function ImportedNotes({ drink }) {
      const remove = useContext(NotesCtx), [ask, setAsk] = useState(null);
      return (drink.importedNotes || []).map((n, i) => (<DSection key={i} title={n.from ? `${n.from}'s notes` : 'Imported notes'}>
        <div style={{border:'1px solid #1C1208',borderRadius:'6px',padding:'12px 14px',background:'#0F0906'}}>
          {n.rating != null && <div style={{fontSize:'13px',color:'#C0A890',marginBottom:'6px'}}>Rated {n.rating}{n.reviewDate ? ` on ${niceDate(n.reviewDate)}` : ''}</div>}
          {n.review && <div style={{fontSize:'12px',color:'#9A7D65',lineHeight:'1.65',fontStyle:'italic',marginBottom:'6px'}}>"{n.review}"</div>}
          {NOTE_KEYS.map(k => <DRow key={k} label={cap(k)} value={n.tastingNotes?.[k]}/>)}
          <div style={{fontSize:'12px',color:'#94816A',margin:'6px 0'}}>Imported {niceDate(n.date)}</div>
          {ask === i ? <Ask title="Remove these notes?" text="Your own rating and notes are not affected." yes="Remove notes" danger onYes={()=>{setAsk(null);remove(drink.id, i);}} onNo={()=>setAsk(null)}/>
            : <Btn onClick={()=>setAsk(i)} style={{minHeight:'44px'}}>Remove these notes</Btn>}
        </div>
      </DSection>));
    }

"""

def apply(src):
    src = rep(src, "      op(name, body) { return api('POST', '/ops/' + name, body || {}); },\n", "      op(name, body) { return api('POST', '/ops/' + name, body || {}); },\n      importFile(body) { return api('POST', '/ops/import', body); },\n")
    src = rep(src, "path === '/lookup' ? 60000 : 25000", "path === '/lookup' || path === '/ops/import' ? 60000 : 25000")
    # joinStock is shared by the page's bottle actions and by the import
    a = src.index("      // Bottles on the same ordinary shelf, added the same day, are one line."); b = src.index("      async function addStock(", a)
    join = src[a:b]; src = src[:a] + src[b:]
    src = rep(src, "    // ─── Settings / Danger Zone ─", join.replace("\n      ", "\n    ").replace("      // Bottles", "    // Bottles", 1).rstrip() + "\n\n" + PLAN + VIEW + "    // ─── Settings / Danger Zone ─")
    # the entry in Settings
    src = rep(src, "function AccountBox({ user, onRename, onSignOut, onDelete, onExport }) {", "function AccountBox({ user, onRename, onSignOut, onDelete, onExport, onImport }) {")
    src = rep(src, "        try { await onExport(); setMsg('Your data was downloaded.'); }", "        try { setMsg(`Check that ${await onExport()} is in your downloads.`); }")
    src = rep(src, ">Download my data</Btn>\n", ">Download my data</Btn>\n            <Btn onClick={onImport} style={{fontSize:'12px',padding:'7px 14px'}}>Import from a file</Btn>\n")
    src = rep(src, "onSignOut, onDeleteAccount, onExport }) {\n      const scale", "onSignOut, onDeleteAccount, onExport, onImport }) {\n      const scale")
    src = rep(src, "onDelete={onDeleteAccount} onExport={onExport}/>", "onDelete={onDeleteAccount} onExport={onExport} onImport={onImport}/>")
    src = rep(src, "onDeleteAccount={deleteAccount} onExport={exportData}/>}\n", "onDeleteAccount={deleteAccount} onExport={exportData} onImport={()=>setView('import')}/>}\n              {view==='import'    && <ImportView user={user} drinks={drinks} locations={locations} onClose={()=>setView('settings')} onSaveCopy={()=>exportData('my-cellar-before-import-')} onImport={runImport}/>}\n")
    src = rep(src, "(item.id==='settings' && view==='settings')", "(item.id==='settings' && (view==='settings' || view==='import'))")
    src = rep(src, "(view === 'locations' ? 1 : 0) + (selected", "(view === 'locations' || view === 'import' ? 1 : 0) + (selected")
    src = rep(src, "else if (view === 'locations') setView('map'); else navTo('cellar'); };", "else if (view === 'locations') setView('map'); else if (view === 'import') setView('settings'); else navTo('cellar'); };")
    # the download: waits for running saves, says whose it is, and stays available long enough for a phone's own question
    src = rep(src, "      async function exportData() {\n        const r = await api", "      async function exportData(name = 'my-cellar-') {\n        await saveChain.current;\n        const r = await api")
    src = rep(src, "format: 1, cellar: user.id, exportedAt", "format: 1, cellar: user.id, from: user.name || '', exportedAt")
    src = rep(src, "a.download = 'my-cellar-' + today() + '.json';\n", "a.download = (typeof name === 'string' ? name : 'my-cellar-') + today() + '.json';\n")
    src = rep(src, "a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);\n", "a.remove(); setTimeout(() => URL.revokeObjectURL(url), 60000);\n        return a.download;\n")
    src = rep(src, "      async function deleteAccount() {\n", r"""      // Imports a file in one request. `make` works out the result again from the newest data; if that differs from the summary on the screen
      // (`seen`), or the server says the cellar changed meanwhile, nothing is saved and the new summary shows. Returns true when it is in.
      const runImport = (make, seen, { replace, missing }) => enqueue(async () => {
        const have = drinksRef.current.map(d => [d.id, d._v]), changed = 'Your cellar changed since the summary, so nothing was imported. Check the summary again.';
        const p = make({ drinks: drinksRef.current, locations: locationsRef.current });
        if (p.error || JSON.stringify(p.sum) !== seen) { setAppError(p.error || changed); return false; }
        try { await store.importFile({ replace: p.replace, items: p.items, locations: p.locations, ...(p.replace ? { scale: p.scale } : {}), have, settingsVersion: settingsVer.current }); }
        catch (e) {
          if (e instanceof ApiError && e.status === 409) { if (await reload()) setAppError(changed); return false; }
          if (!(e instanceof ApiError && (e.status === 0 || e.status >= 500))) { setAppError(e instanceof ApiError && e.status === 401 ? e.message : 'Nothing was imported. The server did not accept this file.'); return false; }
          // No answer. It is saved completely or not at all, so look which of the two it was.
          if (!(await reload())) { setAppError('The connection was lost, so it is not clear whether the import worked. Refresh the page to see.'); return false; }
          const now = new Map(drinksRef.current.map(d => [d.id, d._v])), was = new Map(have);
          const moved = now.size !== was.size || [...now].some(([id, v]) => was.get(id) !== v);
          if (!(moved && p.items.every(i => now.has(i.drink.id) && now.get(i.drink.id) !== was.get(i.drink.id)) && (!p.replace || now.size === p.items.length))) { setAppError('Nothing was imported. Check your connection and try again.'); return false; }
          return finishImport(p, missing);
        }
        await reload(); return finishImport(p, missing);
      });
      function finishImport(p, missing) {
        setSelected(null); setView('tastings');
        const what = [p.sum.newDrinks > 0 && plural(p.sum.newDrinks, 'drink'), p.sum.bottles > 0 && bottlesText(p.sum.bottles)].filter(Boolean).join(' and ');
        setNotice({ text: p.replace ? 'Your cellar was replaced with the file' : what ? `${what} ${missing ? 'brought back' : 'added'}` : 'Import finished' });
        return true;
      }
      const removeImportedNotes = async (id, i) => showSaved(await changeDrink(id, d => { const { importedNotes = [], ...rest } = d; const left = importedNotes.filter((_, k) => k !== i); return left.length ? { ...rest, importedNotes: left } : rest; }));
      async function deleteAccount() {
""")
    src = rep(src, "        {drink.price != null && drink.price !== '' && <div style={{fontSize:'12px',color:'#A3886E',marginTop:'8px'}}>", "        <LockWhileSaving><ImportedNotes drink={drink}/></LockWhileSaving>\n        {drink.price != null && drink.price !== '' && <div style={{fontSize:'12px',color:'#A3886E',marginTop:'8px'}}>")
    src = rep(src, "<SavingCtx.Provider value={saving>0}>", "<SavingCtx.Provider value={saving>0}><NotesCtx.Provider value={removeImportedNotes}>")
    src = rep(src, "      </SavingCtx.Provider></LocCtx.Provider>", "      </NotesCtx.Provider></SavingCtx.Provider></LocCtx.Provider>")
    # words
    src = rep(src, "        ['No bottles', 'All drinks, marked No bottles. Search in Cellar also finds it.']]],\n", """        ['No bottles', 'All drinks, marked No bottles. Search in Cellar also finds it.']]],
      ['Backups and other people\\'s cellars', [
        ['Download my data', 'In Settings. Saves everything as a file: drinks, bottles, ratings, notes, finished list, locations and rating labels.'],
        ['Import from a file', 'In Settings. Goes back to your own backup, or adds someone else\\'s drinks to yours. You see a summary first. Their ratings and notes never mix with yours.']]],
""")
    return src
