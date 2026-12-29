"""Fixes from the code audit and the UX audit of 29 Dec 2026, page-only. Applied by build-web.py after states_patch.py.
 Data: shelves are renamed, moved and deleted as separate actions (before, the page guessed from list order and put bottles on the wrong
 shelf); a form save never touches the bottle list; one id per form, so a repeat cannot add a drink twice; a numbered position holds one bottle, chosen by tapping free positions;
 nothing moves to Unassigned without asking; shelf changes are saved in small batches and can be finished with Try again.
 Screens: "Saving..." and locked buttons while a save runs; a late save never changes the open screen; unsaved forms ask before closing;
 search ignores accents and matches each word; Add rating on the drink page; larger text and buttons; one word per thing; a guide in Settings."""
import re

def rep(src, old, new, n=1):
    assert src.count(old) == n, (src.count(old), old[:110])
    return src.replace(old, new)
def between(src, start, end, new):
    assert src.count(start) == 1, (src.count(start), start[:90])
    a = src.index(start); b = src.index(end, a + 1)
    return src[:a] + new + src[b:]

UI = r"""    // True while a save is running: the drink page and the locations page lock their buttons, so nothing is done twice.
    const SavingCtx = createContext(false);
    function LockWhileSaving({ children }) {
      const saving = useContext(SavingCtx);
      return <fieldset disabled={saving} style={{border:0,padding:0,margin:0,minWidth:0,opacity:saving?0.55:1,transition:'opacity .15s .25s'}}>{children}</fieldset>;
    }
    // The second click of a double click never confirms anything.
    const once = fn => e => { if (e && e.detail > 1) return; fn(); };
    const errText = {fontSize:'12px',color:'#E88080',lineHeight:'1.5'};
    // A question shown inside the page. Used instead of the browser's own pop-ups.
    function Ask({ title, text, yes, danger, onYes, onNo, no='Cancel' }) {
      return (<InlineBox title={title}>
        <div style={askText}>{text}</div>
        <div style={{display:'flex',gap:'8px',flexWrap:'wrap'}}>
          <Btn onClick={once(onYes)} variant={danger?'danger':'primary'} style={askBtn}>{yes}</Btn>
          <Btn onClick={onNo} style={askBtn}>{no}</Btn>
        </div>
      </InlineBox>);
    }
    // A numbered position holds exactly ONE bottle. You tap the positions, and each one you tap is one bottle.
    // `max`: how many may be picked (moving 2 bottles: at most 2). Taken positions cannot be tapped.
    function PositionPicker({ loc, shelf, picked, onChange, isTaken, max }) {
      const all = Array.from({length:loc.positionsPerRow},(_,i)=>i+1), free = all.filter(p => !isTaken(`${loc.id}:${shelf}:${p}`));
      const tap = p => onChange(picked.includes(p) ? picked.filter(x => x !== p) : max === 1 ? [p] : picked.length < max ? [...picked, p].sort((a,b)=>a-b) : picked);
      return (<div>
        <div style={{fontSize:'10px',color:'#A88C71',textTransform:'uppercase',letterSpacing:'.09em',fontWeight:'600',marginBottom:'6px'}}>Positions</div>
        <div style={{fontSize:'12px',color:'#A3886E',marginBottom:'8px',lineHeight:'1.5'}}>{!free.length ? 'This shelf is full. Pick another shelf.' : max === 1 ? 'Tap a free position.' : 'Tap a free position for each bottle.'}</div>
        <div role="group" aria-label="Positions" style={{display:'grid',gridTemplateColumns:'repeat(auto-fill, minmax(44px, 1fr))',gap:'6px'}}>
          {all.map(p => { const on = picked.includes(p), t = !free.includes(p);
            return <button key={p} type="button" disabled={t} aria-pressed={on} aria-label={`Position ${p}${t?', taken':''}`} onClick={()=>tap(p)}
              style={{minHeight:'44px',borderRadius:'6px',fontSize:'14px',fontWeight:on?'700':'400',border:`1px solid ${on?'#C8922A':'#2A1E16'}`,background:on?'#C8922A':t?'transparent':'#160E08',color:on?'#0C0806':t?'#5A4838':'#C0A890',textDecoration:t?'line-through':'none',cursor:t?'not-allowed':'pointer'}}>{p}</button>; })}
        </div>
        {picked.length > 0 && <div style={{fontSize:'12px',color:'#C8922A',marginTop:'8px'}}>{picked.length === 1 ? `1 bottle, in position ${picked[0]}` : `${picked.length} bottles, in positions ${picked.join(', ')}`}</div>}
      </div>);
    }

"""

LOCATIONS = r"""    // ─── Locations ─────────────────────────────────────────────────────────
    // Every change is one named action (see changeLocations in App). The page never works out what happened by comparing lists.
    function ManageLocationsView({ onClose, drinks, onChange }) {
      const locations = useLocations();
      const [newName, setNewName] = useState('');
      const [err, setErr] = useState('');
      const inStock = drinks.flatMap(inStockEntries);
      async function addLocation() {
        const name = newName.trim();
        if (!name) { setErr('Enter a name.'); return; }
        if (locations.some(l => l.name.toLowerCase() === name.toLowerCase())) { setErr(`You already have a location called ${name}.`); return; }
        setErr('');
        if (await onChange({ type:'add-location', name })) setNewName('');
      }
      return (<div style={{height:'100%',display:'flex',flexDirection:'column',overflow:'hidden'}}>
        <div style={{padding:'10px 18px',borderBottom:'1px solid #160E08',display:'flex',alignItems:'center',justifyContent:'space-between',background:'#0A0604',flexShrink:0}}>
          <h1 style={{fontFamily:"'Playfair Display', serif",fontSize:'19px',fontWeight:'700',color:'#F0E6D3'}}>Locations</h1>
          <button onClick={onClose} aria-label="Close" style={{background:'none',border:'none',color:'#9A836C',fontSize:'18px',width:'44px',height:'44px'}}>✕</button>
        </div>
        <div style={{flex:1,overflow:'auto',padding:'16px 18px 60px'}}><LockWhileSaving>
          <p style={{fontSize:'12px',color:'#A88C71',marginBottom:'18px',lineHeight:'1.6'}}>A location is a place such as a fridge or a rack. Each one has shelves. Tap a name to change it.</p>
          {locations.filter(l => !l.system).map(loc => <LocationEditor key={loc.id} loc={loc} others={locations.filter(l=>l.id!==loc.id)} entries={inStock.filter(s=>s.location===loc.id)} onChange={onChange}/>)}
          <div style={{marginTop:'8px',padding:'16px',background:'#0E0A07',borderRadius:'8px',border:'1px solid #1A1008'}}>
            <div style={{fontSize:'10px',color:'#A3886E',textTransform:'uppercase',letterSpacing:'.09em',fontWeight:'600',marginBottom:'10px'}}>Add a location</div>
            <div style={{display:'flex',gap:'8px'}}>
              <input value={newName} aria-label="New location name" onChange={e=>{setNewName(e.target.value);setErr('');}} placeholder="e.g. Guest room rack" onKeyDown={e=>e.key==='Enter'&&addLocation()}/>
              <Btn onClick={once(addLocation)} variant="primary" style={{whiteSpace:'nowrap',flexShrink:0,padding:'9px 16px'}}>Add</Btn>
            </div>
            {err && <div style={{...errText,marginTop:'8px'}}>{err}</div>}
          </div>
        </LockWhileSaving></div>
      </div>);
    }

    function LocationEditor({ loc, others, entries, onChange }) {
      const [name,      setName]      = useState(loc.name);
      const [slots,     setSlots]     = useState(loc.slots);
      const [positions, setPositions] = useState(loc.positionsPerRow ?? '');
      const [ask,       setAsk]       = useState(null);   // { title, text, yes, op }
      const [err,       setErr]       = useState('');
      const reset = () => { setName(loc.name); setSlots(loc.slots); setPositions(loc.positionsPerRow ?? ''); };
      useEffect(reset, [loc.name, loc.slots.join('||'), loc.positionsPerRow]);
      const total = countOf(entries), onShelf = s => countOf(entries.filter(e => e.sublocation === s));
      const theyMove = n => `${n === 1 ? 'Its 1 bottle' : `Its ${n} bottles`} will move to Unassigned.`;
      async function run(op) { setAsk(null); setErr(''); if (!(await onChange({ id: loc.id, ...op }))) reset(); }
      function saveName() {
        const n = name.trim();
        if (n === loc.name) { setName(n); return; }
        if (!n) { setErr('A location needs a name.'); reset(); return; }
        if (others.some(l => l.name.toLowerCase() === n.toLowerCase())) { setErr(`You already have a location called ${n}.`); reset(); return; }
        run({ type:'rename-location', name: n });
      }
      function saveShelf(i) {
        const from = loc.slots[i], to = (slots[i] || '').trim();
        if (to === from) { setSlots(loc.slots); return; }
        if (!to) { setErr('A shelf needs a name.'); reset(); return; }
        if (loc.slots.some((s, k) => k !== i && s.toLowerCase() === to.toLowerCase())) { setErr(`${loc.name} already has a shelf called ${to}.`); reset(); return; }
        run({ type:'rename-shelf', from, to });
      }
      function deleteShelf(s) {
        const n = onShelf(s), op = { type:'delete-shelf', shelf: s };
        setAsk({ title:'Delete this shelf?', text:`This deletes ${s}. ${n ? theyMove(n) : 'It has no bottles.'}`, yes:'Delete shelf', op });
      }
      function savePositions() {
        const now = loc.positionsPerRow ?? null, raw = String(positions).trim(), next = raw === '' ? null : Number(raw);
        if (next === now) return;
        if (next !== null && (!Number.isInteger(next) || next < 1 || next > 50)) { setErr('Positions per shelf must be a whole number from 1 to 50.'); reset(); return; }
        const op = { type:'positions', count: next };
        const numbered = countOf(entries.filter(e => e.position != null)), over = next === null ? 0 : countOf(entries.filter(e => e.position > next));
        if (next === null && numbered) setAsk({ title:'Stop using numbered positions?', text:`${numbered === 1 ? 'Its 1 bottle stays on its shelf but loses its' : `The ${numbered} bottles stay on their shelves but lose their`} position number.`, yes:'Stop using them', op });
        else if (over) setAsk({ title:'Use fewer positions?', text:`${over === 1 ? '1 bottle is' : `${over} bottles are`} in positions above ${next}. Move ${over === 1 ? 'it' : 'them'} to Unassigned?`, yes:`Move ${bottlesText(over)}`, op });
        else run(op);
      }
      const sq = {background:'none',border:'1px solid #2A1E16',color:'#A3886E',width:'40px',height:'40px',borderRadius:'5px',fontSize:'12px',lineHeight:1,padding:0,flexShrink:0};
      return (<div style={{background:'#110B09',border:'1px solid #1A1008',borderRadius:'10px',marginBottom:'12px',overflow:'hidden'}}>
        <div style={{padding:'13px 14px',borderBottom:'1px solid #160E08',display:'flex',alignItems:'center',gap:'10px'}}>
          <input value={name} aria-label="Location name" onChange={e=>setName(e.target.value)} onBlur={saveName}
            style={{flex:1,fontFamily:"'Playfair Display', serif",fontSize:'15px',color:'#C8922A',background:'transparent',border:'none',borderBottom:'1px solid #2A1A10',borderRadius:0,padding:'8px 4px',width:'auto',minWidth:0}}/>
          <span style={{fontSize:'11px',color:'#A3886E',whiteSpace:'nowrap',flexShrink:0}}>{bottlesText(total)}</span>
          <Btn onClick={()=>setAsk({ title:'Delete this location?', text:`This deletes ${loc.name} and its shelves. ${total ? theyMove(total) : 'It has no bottles.'}`, yes:'Delete location', op:{ type:'delete-location' } })} style={{flexShrink:0}}>Delete</Btn>
        </div>
        <div style={{padding:'12px 14px'}}>
          {ask && <Ask title={ask.title} text={ask.text} yes={ask.yes} danger onYes={()=>run(ask.op)} onNo={()=>{setAsk(null);reset();}}/>}
          {err && <div style={{...errText,marginBottom:'10px'}}>{err}</div>}
          <div style={{fontSize:'9px',color:'#A3886E',textTransform:'uppercase',letterSpacing:'.08em',marginBottom:'9px'}}>Shelves</div>
          {slots.map((slot,i) => (
            <div key={i} style={{display:'flex',alignItems:'center',gap:'6px',marginBottom:'7px'}}>
              <input value={slot} aria-label="Shelf name" onChange={e=>{const s=[...slots];s[i]=e.target.value;setSlots(s);}} onBlur={()=>saveShelf(i)} style={{flex:1,minWidth:0,fontSize:'12px',padding:'9px 10px'}}/>
              <button onClick={()=>run({ type:'move-shelf', shelf: loc.slots[i], by:-1 })} disabled={i===0} aria-label={`Move ${loc.slots[i]} up`} style={{...sq,opacity:i===0?0.35:1}}>▲</button>
              <button onClick={()=>run({ type:'move-shelf', shelf: loc.slots[i], by:1 })} disabled={i===slots.length-1} aria-label={`Move ${loc.slots[i]} down`} style={{...sq,opacity:i===slots.length-1?0.35:1}}>▼</button>
              <button onClick={()=>deleteShelf(loc.slots[i])} aria-label={`Delete ${loc.slots[i]}`} style={sq}>✕</button>
            </div>
          ))}
          <button onClick={once(()=>run({ type:'add-shelf' }))} style={{marginTop:'4px',background:'none',border:'1px dashed #2A1E16',color:'#9A836C',padding:'7px 14px',minHeight:'44px',borderRadius:'5px',fontSize:'11px',width:'100%'}}>+ Add shelf</button>
          <div style={{marginTop:'14px',paddingTop:'12px',borderTop:'1px solid #160E08'}}>
            <div style={{fontSize:'9px',color:'#A3886E',textTransform:'uppercase',letterSpacing:'.08em',marginBottom:'6px'}}>Positions per shelf</div>
            <input type="number" aria-label="Positions per shelf" value={positions} min="1" max="50" placeholder="None" onChange={e=>setPositions(e.target.value)} onBlur={savePositions} style={{maxWidth:'160px'}}/>
            <div style={{fontSize:'10px',color:'#94816A',marginTop:'5px',lineHeight:'1.5'}}>Only for racks with numbered positions. Leave empty for ordinary shelves.</div>
          </div>
        </div>
      </div>);
    }

"""

GUIDE = r"""    // ─── Guide (in Settings, closed until tapped) ──────────────────────────
    const GUIDE = [
      ['Drinks and bottles', [
        ['', 'A drink is the record, such as Penfolds Grange 2020. It has one rating, one review and one set of tasting notes.'],
        ['', 'Bottles are what you own of it. One drink can have several bottles, in different places. When the bottles are gone, the drink and its notes stay.']]],
      ['The four tabs', [
        ['Cellar', 'The drinks you have bottles of now. Search also finds drinks you have no bottles of, and lists them separately.'],
        ['Map', 'Where your bottles are, shelf by shelf. Tap Locations to add, rename or delete locations and shelves.'],
        ['All drinks', 'Every drink you have saved, with or without bottles, best rated first. Use In cellar or Finished to see fewer.'],
        ['Add', 'Save a new drink. You can put bottles in your cellar at the same time, or save just the drink.']]],
      ['On a drink\'s page', [
        ['Move', 'Puts bottles in another place.'],
        ['Mark finished', 'For bottles you drank. They leave your cellar and are listed under Finished with the date. Put back reverses it.'],
        ['Remove', 'Takes bottles out of your cellar without listing them as finished. For mistakes, gifts or breakages.'],
        ['Add bottles', 'For when you buy more of the same drink.'],
        ['Edit', 'Changes the details, rating and notes.'],
        ['Delete', 'Deletes the drink with its bottles, rating, notes and finished list.']]],
      ['Locations, shelves and positions', [
        ['', 'A location has shelves, and a shelf holds any number of bottles. A rack can also have numbered positions. One position holds one bottle. On ordinary shelves, a number on the map shows how many bottles of a drink are there.'],
        ['Unassigned', 'Holds bottles that have no place yet, for example after you delete their shelf. Tap Move to give them one.']]],
      ['Where a drink shows up', [
        ['You have bottles', 'Cellar, Map and All drinks.'],
        ['You finished them all', 'All drinks, marked finished. Search in Cellar also finds it.'],
        ['No bottles', 'All drinks, marked No bottles. Search in Cellar also finds it.']]],
    ];
    function GuideBox({ open, onToggle }) {
      return (<div style={{marginBottom:'20px',border:'1px solid #1C1208',borderRadius:'8px',background:'#0F0906',overflow:'hidden'}}>
        <button onClick={onToggle} aria-expanded={open} style={{width:'100%',minHeight:'48px',display:'flex',alignItems:'center',justifyContent:'space-between',padding:'12px 16px',background:'none',border:'none',textAlign:'left',color:'#C0A890',fontSize:'13px',fontWeight:'600'}}>
          <span>How My Cellar works</span><span style={{color:'#94816A'}}>{open?'▲':'▼'}</span>
        </button>
        {open && <div style={{padding:'0 16px 16px'}}>{GUIDE.map(([title, rows]) => (
          <div key={title} style={{marginTop:'14px'}}>
            <div style={{fontFamily:"'Playfair Display', serif",fontSize:'15px',fontWeight:'600',color:'#C8922A',marginBottom:'6px'}}>{title}</div>
            {rows.map(([term, text], i) => <p key={i} style={{fontSize:'13px',color:'#B8A088',lineHeight:'1.6',marginBottom:'7px'}}>{term && <strong style={{color:'#E8DCC8',fontWeight:'600'}}>{term}: </strong>}{text}</p>)}
          </div>))}</div>}
      </div>);
    }

"""

LOC_OPS = r"""      // Location and shelf changes. One at a time, in the same queue as the bottle saves, always starting from the newest data.
      // Taking a place away moves its bottles FIRST; a rename saves the new name first. Running the same change again finishes whatever is left,
      // so Try again after a failure is always safe. Returns true when everything is saved.
      const locationsRef = useRef(DEFAULT_LOCATIONS);
      function setLocationsNow(l) { locationsRef.current = l; setLocations(l); }
      function changeLocations(op) {
        return enqueue(async () => {
          const un = s => ({ ...s, location:'unassigned', sublocation:UNASSIGNED_SHELF, position:null });
          const here = s => s.location === op.id, live = s => s.status === 'in_stock';
          const edit = f => locationsRef.current.map(l => l.id === op.id ? { ...l, ...f(l) } : l);
          let next = locationsRef.current, stock = null, bottlesFirst = true;
          if (op.type === 'add-location') next = [...next.filter(l => !l.system), { id:uid(), name:op.name, slots:['Shelf 1'], positionsPerRow:null }, ...next.filter(l => l.system)];
          if (op.type === 'rename-location') next = edit(() => ({ name: op.name }));
          if (op.type === 'delete-location') { next = next.filter(l => l.id !== op.id); stock = s => here(s) && live(s) ? un(s) : s; }
          if (op.type === 'add-shelf') next = edit(l => { let n = l.slots.length + 1; while (l.slots.includes(`Shelf ${n}`)) n++; return { slots: [...l.slots, `Shelf ${n}`] }; });
          if (op.type === 'move-shelf') next = edit(l => { const s = [...l.slots], i = s.indexOf(op.shelf), j = i + op.by; if (i >= 0 && j >= 0 && j < s.length) [s[i], s[j]] = [s[j], s[i]]; return { slots: s }; });
          if (op.type === 'delete-shelf') { next = edit(l => ({ slots: l.slots.filter(s => s !== op.shelf) })); stock = s => here(s) && live(s) && s.sublocation === op.shelf ? un(s) : s; }
          if (op.type === 'rename-shelf') { next = edit(l => ({ slots: l.slots.map(s => s === op.from ? op.to : s) })); stock = s => here(s) && s.sublocation === op.from ? { ...s, sublocation: op.to } : s; bottlesFirst = false; }
          if (op.type === 'positions') { next = edit(() => ({ positionsPerRow: op.count })); stock = s => !(here(s) && live(s) && s.position != null) ? s : op.count === null ? { ...s, position: null } : s.position > op.count ? un(s) : s; }
          const saveBottles = async () => {
            if (!stock) return;
            const changed = drinksRef.current.map(d => { const st = (d.stock || []).map(stock); return st.some((s, i) => s !== d.stock[i]) ? { ...d, stock: st } : null; }).filter(Boolean);
            await store.upsertMany(changed, done => { const m = new Map(done.map(d => [d.id, d])); setDrinksNow(prev => prev.map(d => m.get(d.id) || d)); });
          };
          const saveList = async () => {
            if (JSON.stringify(next) === JSON.stringify(locationsRef.current)) return;
            await settingsChain.current;
            settingsVer.current = await store.saveSettings({ locations: next.filter(l => !l.system) }, settingsVer.current);
            setLocationsNow(next);
          };
          try { if (bottlesFirst) { await saveBottles(); await saveList(); } else { await saveList(); await saveBottles(); } return true; }
          catch (e) {
            if (e instanceof ApiError && e.status === 409) await fail(e);
            else setAppError({ text: 'That change was not fully saved. Check your connection.', retry: () => changeLocations(op) });
            return false;
          }
        });
      }
"""

def apply(src):
    src = rep(src, "'Needs Reassignment'", "'No shelf yet'", src.count("'Needs Reassignment'"))
    # ── saving ──
    src = between(src, "      // Atomic per request of up to 50 drinks.\n", "      async remove(d) {", r"""      // Sent in requests of up to 50 drinks and 80,000 characters (the server takes 100,000). Each request is all or nothing; onSaved is told after each.
      async upsertMany(ds, onSaved) {
        const out = [];
        for (let i = 0; i < ds.length;) {
          const chunk = [], items = []; let size = 0;
          while (i < ds.length && chunk.length < 50) {
            const item = { drink: toApiDrink(ds[i]), version: ds[i]._v ?? null }, n = JSON.stringify(item).length;
            if (chunk.length && size + n > 80000) break;
            chunk.push(ds[i++]); items.push(item); size += n;
          }
          const r = await api('POST', '/drinks/bulk', { items });
          const vm = new Map(r.versions.map(v => [v.id, v.version]));
          const done = chunk.map(d => ({ ...d, _v: vm.get(d.id) }));
          out.push(...done); if (onSaved) onSaved(done);
        }
        return out;
      },
""")
    src = rep(src, "    // Unassigned has one shelf, so bottles", "    const UNASSIGNED_SHELF = 'No shelf yet';\n    // Unassigned has one shelf, so bottles")
    src = rep(src, "      function enqueue(task) { const run = saveChain.current.then(task, task); saveChain.current = run.catch(() => {}); return run; }\n",
      "      const [saving, setSaving] = useState(0);\n      function enqueue(task) {\n        setSaving(n => n + 1);\n        const run = saveChain.current.then(task, task); saveChain.current = run.catch(() => {});\n        const done = () => setSaving(n => n - 1); run.then(done, done);\n        return run;\n      }\n")
    src = rep(src, "        setLocations(settings.locations ? [", "        setLocationsNow(settings.locations ? [")
    src = rep(src, "        try { applyCellar(await store.load()); setSelected(null); }\n", "        try { applyCellar(await store.load()); setSelected(s => s ? drinksRef.current.find(d => d.id === s.id) || null : null); }\n")
    src = rep(src, "          setAppError('This was changed on another device or tab. Your cellar has been reloaded, please try again.');\n          setEditing(null); setView('cellar');\n          await reload();\n", "          await reload();   // the open screen, or a form being filled in, stays as it is\n          setAppError('This was changed on another device or tab, so your change was not saved. The newest version is now showing. Please try again.');\n")
    src = rep(src, "        try {\n          const saved = await store.upsert(toSave);\n", "        // A new drink whose first save did arrive although the reply was lost: carry on from that copy instead of adding a second one.\n        if (!cur && updated._v == null && resend.current === updated.id) { await reload(); const mine = drinksRef.current.find(d => d.id === updated.id); if (mine) toSave = { ...updated, _v: mine._v }; }\n        try {\n          const saved = await store.upsert(toSave);\n          resend.current = null;\n")
    src = rep(src, "          if (keepForm && e instanceof ApiError && e.status === 409) {", "          if (keepForm && updated._v == null) resend.current = updated.id;\n          if (keepForm && e instanceof ApiError && e.status === 409) {")
    src = rep(src, "      const conflictId = useRef(null);\n", "      const conflictId = useRef(null);\n      const resend = useRef(null);      // id of a new drink whose save failed\n      const [notice, setNotice] = useState(null);\n")
    src = between(src, "      async function saveDrink(drink) {", "      const removeDrink = id =>", r"""      // A form saves details, rating and notes only. For an existing drink the bottle list is always the newest one, so it can never undo a bottle change.
      async function saveDrink(drink) {
        const no = formNo.current, isEdit = !!editing;
        const saved = await enqueue(() => { const cur = drinksRef.current.find(d => d.id === drink.id); return persistNow(isEdit && cur ? { ...drink, stock: cur.stock } : drink, true); });
        if (!saved) return;
        setNotice({ text: isEdit ? 'Saved' : `${saved.name} added`, open: isEdit ? null : saved.id });
        if (formNo.current !== no) { showSaved(saved); return; }   // this form was closed in the meantime
        formDirty.current = false;
        if (isEdit) { setSelected(s => s ? saved : null); closeForm(); }   // back to where Edit was tapped
        else { setSelected(null); setEditing(null); setView(isInCellar(saved) ? 'cellar' : 'tastings'); }   // a new drink: go where it can be seen
      }
      // Updates the open drink page after a save, only if that drink is still the open one.
      const showSaved = saved => { if (saved) setSelected(s => s && s.id === saved.id ? saved : s); return saved; };
""")
    src = rep(src, "          setDrinksNow(prev => prev.filter(x => x.id !== id));\n          setSelected(null);\n", "          setDrinksNow(prev => prev.filter(x => x.id !== id));\n          setSelected(s => s && s.id === id ? null : s);\n          if (d) setNotice({ text: `${d.name} deleted` });\n")
    src = between(src, "      async function addStock(drinkId, entry) {", "      async function finishStock(", r"""      // Is a numbered position free right now? Checked again at the moment of saving, against the newest data.
      const positionFree = (p, exceptStock) => p.position == null || !drinksRef.current.some(d => inStockEntries(d).some(s => s.id !== exceptStock && s.location === p.location && s.sublocation === p.sublocation && s.position === p.position));
      const sayTaken = p => { setAppError(`Position ${p.position} was just taken. Pick another.`); return null; };
      // Bottles on the same ordinary shelf, added the same day, are one line.
      const joinStock = (stock, entry) => {
        const twin = entry.position == null && stock.find(s => s.id !== entry.id && s.status==='in_stock' && s.position==null && s.location===entry.location && s.sublocation===entry.sublocation && s.dateAdded===entry.dateAdded);
        return twin ? stock.map(s => s.id===twin.id ? {...s, quantity:s.quantity+entry.quantity} : s) : [...stock, entry];
      };
      async function addStock(drinkId, entries) {
        const saved = await changeDrink(drinkId, drink => {
          const bad = entries.find(e => !positionFree(e)); if (bad) return sayTaken(bad);
          return {...drink, stock: entries.reduce(joinStock, drink.stock||[])};
        });
        return showSaved(saved);
      }
""")
    src = between(src, "      // Move: supports partial quantity.", "      // Settings saves go through one queue", r"""      // Moves some or all bottles of one entry to one or more places ({location, sublocation, position, quantity}). Dates added are kept.
      async function moveStock(drinkId, stockId, places) {
        const saved = await changeDrink(drinkId, drink => {
          const entry = (drink.stock||[]).find(s=>s.id===stockId);
          if (!entry || countOf(places) > entry.quantity) return null;
          const bad = places.find(p => !positionFree(p, stockId)); if (bad) return sayTaken(bad);
          const left = entry.quantity - countOf(places);
          const rest = left ? drink.stock.map(s=>s.id===stockId?{...s,quantity:left}:s) : drink.stock.filter(s=>s.id!==stockId);
          return {...drink, stock: places.map((p,i)=>({...entry, ...p, id: !left && i===0 ? stockId : uid()})).reduce(joinStock, rest)};
        });
        return showSaved(saved);
      }

""")
    src = rep(src, "      const occupiedPositions = useMemo(() => new Set(\n        drinks.flatMap(d => d.stock||[])\n          .filter(s => s.status==='in_stock' && s.position!=null)\n          .map(s => `${s.location}:${s.sublocation}:${s.position}`)\n      ), [drinks]);", "      // Position -> number of bottles in it (1, unless older data has more).\n      const occupiedPositions = useMemo(() => {\n        const m = new Map();\n        for (const s of drinks.flatMap(inStockEntries)) if (s.position != null) { const k = `${s.location}:${s.sublocation}:${s.position}`; m.set(k, (m.get(k) || 0) + s.quantity); }\n        return m;\n      }, [drinks]);")
    src = rep(src, "        if (saved) setSelected(saved);\n", "        return showSaved(saved);\n", 3)
    src = rep(src, "const back = {...entry, ...putBackPlace(entry, locations, taken)", "const back = {...entry, ...putBackPlace(entry, locationsRef.current, taken)")
    src = rep(src, "        && (entry.position == null || (entry.position <=", "        && (entry.position == null || (entry.quantity === 1 && entry.position <=")
    # locations
    src = rep(src, "      const locationsRef", "", 0)
    src = rep(src, "      function updateLocations(nl) { setLocations(nl); saveSettings({ locations: nl.filter(l => !l.system) }); }\n", "")
    src = between(src, "      // Batch-save multiple drinks (used when migrating", "      // The bulk operations run on the server", "")
    src = rep(src, "      function applyCellar({ drinks, settings }) {", LOC_OPS + "      function applyCellar({ drinks, settings }) {")
    src = rep(src, "drinks={drinks} onUpdateLocations={updateLocations} onSaveDrinks={saveDrinks}/>", "drinks={drinks} onChange={changeLocations}/>")
    src = between(src, "    // ─── Manage Locations ─", "    // ─── Add / Edit Drink ─", LOCATIONS)
    # bulk actions in the same queue
    src = rep(src, "      async function handleDangerOp(id) {\n        try {", "      const handleDangerOp = id => enqueue(async () => {\n        try {")
    src = rep(src, "          if (id === 'factory') updateScale(DEFAULT_SCALE);\n          setView('cellar');\n        } catch(e) { await fail(e, 'Operation failed. Please try again.'); }\n      }\n", "          if (id === 'factory') updateScale(DEFAULT_SCALE);\n          setSelected(null); setView('cellar');\n          setNotice({ text: 'Done' });\n        } catch(e) { await fail(e, 'That did not work. Please try again.'); }\n      });\n")
    # backup: the places and labels on screen, also when they were never changed
    src = rep(src, "locations: (r.settings.locations || []), scale: r.settings.scale || null };", "locations: (r.settings.locations || DEFAULT_LOCATIONS).filter(l => !l.system), scale: r.settings.scale || DEFAULT_SCALE };")

    # ── leaving a form, messages ──
    src = between(src, "      const openForm = () => setBackView(", "      const baseView = view", r"""      const openForm = () => { formNo.current++; formDirty.current = false; setBackView(b => view === 'add' ? b : ['cellar','map','tastings'].includes(view) ? view : 'cellar'); };
      const formNo = useRef(0), formDirty = useRef(false);
      const [askLeave, setAskLeave] = useState(null);   // { go } while asking about unsaved text
      const leaveForm = go => { if (view === 'add' && formDirty.current) setAskLeave({ go }); else go(); };
      function closeForm()  { setEditing(null); setView(backView); }
      const cancelForm = () => leaveForm(closeForm);
      function navTo(v)     { leaveForm(() => { setView(v); setSelected(null); setEditing(null); }); }
      function startAdd()   { if (view === 'add' && !editing) return; leaveForm(() => { openForm(); setEditing(null); setView('add'); setSelected(null); }); }
      function startEdit(d, tab) { openForm(); setEditTab(tab || 'details'); setEditing(d); setView('add'); }
      const [guideOpen, setGuideOpen] = useState(false);
      const showGuide = () => { setGuideOpen(true); navTo('settings'); };
      // Closing or refreshing the browser page with unsaved text, or during a save: the browser asks first.
      const busyRef = useRef(false); busyRef.current = saving > 0;
      useEffect(() => {
        const onLeave = e => { if (formDirty.current || busyRef.current) { e.preventDefault(); e.returnValue = ''; } };
        // Someone else signed in on another tab of this browser: this tab must not go on with their sign-in.
        const onStore = e => { if (e.key !== SESSION_KEY && e.key !== null) return; const s = session.get(); if (!s || s.user?.id !== user.id) { formDirty.current = false; busyRef.current = false; window.location.reload(); } };
        window.addEventListener('beforeunload', onLeave); window.addEventListener('storage', onStore);
        return () => { window.removeEventListener('beforeunload', onLeave); window.removeEventListener('storage', onStore); };
      }, []);
""")
    src = rep(src, "closeTop.current = () => { if (view === 'add') closeForm();", "closeTop.current = () => { if (askLeave) setAskLeave(null); else if (view === 'add') cancelForm();")
    src = rep(src, "onSave={saveDrink} onCancel={closeForm}/>", "onSave={saveDrink} onCancel={cancelForm} onDirty={d=>{formDirty.current=d;}} occupiedPositions={occupiedPositions}/>")
    src = rep(src, "    // ─── App ───────────────────────────────────────────────────────────────\n    function ErrorToast", r"""    // ─── Messages at the bottom of the screen ──────────────────────────────
    const toastBox = {position:'fixed',bottom:'84px',left:'50%',transform:'translateX(-50%)',borderRadius:'8px',fontSize:'13px',zIndex:9999,display:'flex',gap:'10px',alignItems:'center',maxWidth:'calc(100vw - 40px)',boxShadow:'0 4px 20px #00000080'};
    function SavingNote() {   // only for saves that take longer than a moment
      const [show, setShow] = useState(false);
      useEffect(() => { const t = setTimeout(() => setShow(true), 400); return () => clearTimeout(t); }, []);
      return show ? <div role="status" style={{...toastBox,background:'#1C1208',border:'1px solid #C8922A',color:'#E8C170',padding:'10px 18px'}}>Saving…</div> : null;
    }
    function NoticeToast({ notice, onOpen, onDone }) {
      useEffect(() => { const t = setTimeout(onDone, 5000); return () => clearTimeout(t); }, [notice]);
      return (<div role="status" style={{...toastBox,background:'#14200E',border:'1px solid #4A6A2A',color:'#C4DCA0',padding:'6px 8px 6px 16px'}}>
        <span style={{padding:'6px 0'}}>{notice.text}</span>
        {notice.open && <Btn onClick={()=>onOpen(notice.open)} style={{fontSize:'12px',color:'#C4DCA0',border:'1px solid #4A6A2A'}}>Open</Btn>}
        <button onClick={onDone} aria-label="Close message" style={{background:'none',border:'none',color:'#C4DCA0',fontSize:'14px',width:'36px',height:'36px'}}>✕</button>
      </div>);
    }
    function ErrorToast""")
    src = rep(src, "    function ErrorToast({ message, onDismiss }) {\n      return (", "    function ErrorToast({ message, onDismiss }) {\n      const { text, retry } = typeof message === 'string' ? { text: message } : message;\n      return (")
    src = rep(src, "<span style={{flex:1}}>⚠ {message}</span>\n", "<span style={{flex:1}}>⚠ {text}</span>\n          {retry && <Btn onClick={()=>{onDismiss();retry();}} variant=\"danger\">Try again</Btn>}\n")
    src = rep(src, "<button onClick={onDismiss} style={{background:'none',border:'none',color:'#E88080',fontSize:'15px',cursor:'pointer',padding:'0 2px',lineHeight:1}}>", "<button onClick={onDismiss} aria-label=\"Close message\" style={{background:'none',border:'none',color:'#E88080',fontSize:'15px',cursor:'pointer',width:'36px',height:'36px',flexShrink:0,lineHeight:1}}>")
    src = re.sub(r"setAppError\(m => \(m && m\.indexOf\(", "setAppError(m => (typeof m === 'string' && m.indexOf(", src)
    src = rep(src, "          {appError && <ErrorToast", r"""          {askLeave && <div style={{position:'fixed',inset:0,zIndex:10000,background:'#000000B0',display:'flex',alignItems:'center',justifyContent:'center',padding:'20px'}}>
            <div role="dialog" aria-modal="true" style={{maxWidth:'340px',width:'100%'}}><Ask title="Leave without saving?" text="What you typed will be lost." yes="Leave" danger no="Keep editing" onYes={()=>{const g=askLeave.go;formDirty.current=false;setAskLeave(null);g();}} onNo={()=>setAskLeave(null)}/></div>
          </div>}
          {saving > 0 && !appError && <SavingNote/>}
          {notice && !appError && saving === 0 && <NoticeToast notice={notice} onDone={()=>setNotice(null)} onOpen={id=>{const d=drinksRef.current.find(x=>x.id===id);setNotice(null);if(d)leaveForm(()=>{setEditing(null);setView(isInCellar(d)?'cellar':'tastings');setSelected(d);});}}/>}
          {appError && <ErrorToast""")
    src = rep(src, "<ScaleCtx.Provider value={scale}><LocCtx.Provider value={locations}>", "<ScaleCtx.Provider value={scale}><LocCtx.Provider value={locations}><SavingCtx.Provider value={saving>0}>")
    src = rep(src, "</LocCtx.Provider></ScaleCtx.Provider>", "</SavingCtx.Provider></LocCtx.Provider></ScaleCtx.Provider>")

    # ── shared pieces ──
    src = rep(src, "    // ─── Mini stock-entry form", UI + "    // ─── Mini stock-entry form")
    src = rep(src, "style={{padding:'6px 13px',borderRadius:'5px',fontSize:'12px',...v[variant]", "style={{padding:'8px 14px',minHeight:'40px',borderRadius:'5px',fontSize:'12px',...v[variant]")
    src = rep(src, "style={{padding:'5px 12px',borderRadius:'14px',fontSize:'11px',textTransform:'capitalize'", "style={{padding:'8px 14px',minHeight:'38px',borderRadius:'19px',fontSize:'12px',textTransform:'capitalize'")
    src = rep(src, "color:active?color:'#9E8771'}}>{children}</button>;", "color:active?'#F0E6D3':'#9E8771',fontWeight:active?'600':'400'}}>{children}</button>;")
    src = rep(src, "              style={{padding:'5px 11px',borderRadius:'14px',fontSize:'11px',whiteSpace:'nowrap',flexShrink:0,border:active", "              style={{padding:'6px 12px',minHeight:'36px',borderRadius:'18px',fontSize:'12px',whiteSpace:'nowrap',flexShrink:0,border:active")

    # ── add bottles / move ──
    src = between(src, "      function submit() {\n        if (selLoc?.positionsPerRow && !pos) {", "      return (<div style={{background:'#0C0806',border:'1px solid #2A1E16',borderRadius:'8px',padding:'14px'", r"""      const [err, setErr] = useState('');
      const [picked, setPicked] = useState([]);
      const taken = k => !!occupiedPositions?.has(k), numbered = !!selLoc?.positionsPerRow;
      function submit() {
        const n = Number(qty), entry = (position, quantity) => ({ id:uid(), location:loc, sublocation:sub, position, quantity, dateAdded:today(), status:'in_stock', dateFinished:null });
        if (numbered && !picked.length) { setErr('Tap a position for each bottle.'); return; }
        if (!numbered && (!Number.isInteger(n) || n < 1)) { setErr('Enter how many bottles: a whole number, 1 or more.'); return; }
        onAdd(numbered ? picked.map(p => entry(p, 1)) : [entry(null, n)]);
      }

""")
    src = rep(src, ">Add Location</div>", ">Add bottles</div>")
    src = rep(src, "label=\"Row / Shelf\"", "label=\"Shelf\"", 2)
    src = between(src, "            {selLoc?.positionsPerRow && (\n              <FField label=\"Position\" hint={!pos?", "            <FField label=\"Qty\">", "            {!numbered && ")
    src = rep(src, "min=\"1\"/>\n            </FField>\n          </FRow>\n", "min=\"1\"/>\n            </FField>}\n          </FRow>\n          {numbered && <PositionPicker loc={selLoc} shelf={sub} picked={picked} max={99} isTaken={taken} onChange={p=>{setPicked(p);setErr('');}}/>}\n")
    src = rep(src, "      const [pos,    setPos]    = useState('');\n      const [qty,", "      const [qty,")
    src = rep(src, "        setSub(locations.find(l=>l.id===id)?.slots[0] || '');\n        setPos('');\n      }\n      const [err", "        setSub(locations.find(l=>l.id===id)?.slots[0] || '');\n        setPicked([]); setErr('');\n      }\n      const [err")
    src = rep(src, "<select value={sub} onChange={e=>{setSub(e.target.value);setPos('');}}>", "<select value={sub} onChange={e=>{setSub(e.target.value);setPicked([]);setErr('');}}>")
    src = rep(src, "label=\"Qty\"", "label=\"How many?\"")
    src = rep(src, "          <div style={{display:'flex',gap:'8px',marginTop:'4px'}}>\n            <Btn onClick={submit} variant=\"primary\">Add</Btn>", "          {err && <div style={errText}>{err}</div>}\n          <div style={{display:'flex',gap:'8px',marginTop:'4px'}}>\n            <Btn onClick={once(submit)} variant=\"primary\">Add</Btn>")
    src = rep(src, "                + Add Another Location", "                + Add bottles")
    src = rep(src, "              + Add to Cellar", "              + Add bottles")
    src = rep(src, "    // A position slot holds 1 bottle: moving to a position rack caps qty at 1.\n", "    // A numbered position holds one bottle, so moving to a rack means picking a position per bottle.\n")
    src = between(src, "      // Position racks hold 1 bottle per slot", "      function openMode(m) {", r"""      const numbered  = !!selLoc?.positionsPerRow;
      const [picked, setPicked] = useState([]);
      const [err, setErr] = useState('');
      const ownKey = `${entry.location}:${entry.sublocation}:${entry.position}`;
      const holding = entry.position != null ? occupiedPositions?.get(ownKey) || 0 : 0;   // bottles in this position; more than 1 only in older data

""")
    src = rep(src, "      const [pos, setPos] = useState(entry.position || '');\n", "")
    src = rep(src, "        setPos(entry.position || '');\n      }\n", "        setPicked([]); setErr('');\n      }\n")
    src = rep(src, "        setPos('');\n        setActionQty(entry.quantity); // reset qty; recalculated by maxMoveQty\n", "        setPicked([]); setErr('');\n        setActionQty(entry.quantity);\n")
    src = between(src, "      function confirmMove() {", "      if (mode === 'finish') return", r"""      function confirmMove() {
        if (numbered) {
          if (!picked.length) { setErr(entry.quantity > 1 ? 'Tap a position for each bottle you want to move.' : 'Tap a position.'); return; }
          onMove(drinkId, entry.id, picked.map(p => ({ location:loc, sublocation:sub, position:p, quantity:1 })));
        } else {
          if (loc===entry.location && sub===entry.sublocation && entry.position==null) { setMode(null); return; }
          onMove(drinkId, entry.id, [{ location:loc, sublocation:sub, position:null, quantity:Math.min(Math.max(1, actionQty), entry.quantity) }]);
        }
        setMode(null);
      }

""")
    src = rep(src, "<InlineBox title=\"Mark as finished\">\n", "<InlineBox title=\"Mark as finished\">\n        <div style={askText}>For bottles you drank. {actionQty===1?'It leaves':'They leave'} your cellar and {actionQty===1?'is':'are'} listed under Finished. You can put {actionQty===1?'it':'them'} back.</div>\n")
    src = rep(src, "<Btn onClick={confirmFinish} variant", "<Btn onClick={once(confirmFinish)} variant")
    src = rep(src, "<Btn onClick={()=>{setMode(null);onRemove(drinkId,entry.id,actionQty);}}", "<Btn onClick={once(()=>{setMode(null);onRemove(drinkId,entry.id,actionQty);})}")
    src = rep(src, "won't be marked as finished. The drink, rating and notes stay.</div>", "won't be listed as finished. The drink, rating and notes stay.</div>")
    src = rep(src, "<InlineBox title=\"Remove from your cellar\">", "<InlineBox title=\"Remove bottles\">")
    src = between(src, "        {entry.quantity > 1 && (\n          <div style={{display:'flex',alignItems:'center',gap:'10px'}}>", "        <select value={loc} onChange={e=>handleLocChange(e.target.value)} style={{fontSize:'12px'", "        {entry.quantity > 1 && !numbered && <QtyPicker value={actionQty} max={entry.quantity} onChange={setActionQty}/>}\n")
    src = rep(src, "<select value={loc} onChange={e=>handleLocChange(e.target.value)} style={{fontSize:'12px'", "<select value={loc} aria-label=\"Location\" onChange={e=>handleLocChange(e.target.value)} style={{fontSize:'12px'")
    src = rep(src, "<select value={sub} onChange={e=>{setSub(e.target.value);setPos('');}} style={{flex:1", "<select value={sub} aria-label=\"Shelf\" onChange={e=>{setSub(e.target.value);setPicked([]);setErr('');}} style={{flex:1")
    src = between(src, "          {selLoc?.positionsPerRow && (\n            <select value={pos} onChange={e=>setPos(e.target.value)} style={{width:'90px'", "        </div>\n        <div style={{display:'flex',gap:'8px'}}>\n          <Btn onClick={confirmMove}", "")
    src = rep(src, "        <div style={{display:'flex',gap:'8px'}}>\n          <Btn onClick={confirmMove} variant=\"primary\" style={{fontSize:'11px',padding:'6px 14px'}}>Move here</Btn>\n          <Btn onClick={()=>setMode(null)} style={{fontSize:'11px',padding:'6px 14px'}}>Cancel</Btn>", "        {numbered && <PositionPicker loc={selLoc} shelf={sub} picked={picked} max={entry.quantity} isTaken={k => k===ownKey ? holding < 2 : !!occupiedPositions?.has(k)} onChange={p=>{setPicked(p);setErr('');}}/>}\n        {err && <div style={errText}>{err}</div>}\n        <div style={{display:'flex',gap:'8px'}}>\n          <Btn onClick={once(confirmMove)} variant=\"primary\" style={askBtn}>Move here</Btn>\n          <Btn onClick={()=>setMode(null)} style={askBtn}>Cancel</Btn>")
    src = rep(src, "<InlineBox title=\"Move to…\">", "<InlineBox title=\"Move bottles\">")
    src = rep(src, "              {' · '}{entry.quantity} {entry.quantity===1?'bottle':'bottles'}\n", "              {' · '}{bottlesText(entry.quantity)}{entry.dateAdded ? ` · added ${niceDate(entry.dateAdded)}` : ''}\n")
    src = rep(src, "⚠ Location no longer valid — please move", "⚠ This place no longer exists. Tap Move to pick another.")

    src = rep(src, "            <div style={{fontSize:'12px',color:isStale?'#C8602A':'#C0A890'}}>{locName(entry.location)}</div>", "            {!isStale && holding > 1 && <div style={{fontSize:'11px',color:'#E08050',marginBottom:'3px',fontWeight:'600'}}>⚠ Position {entry.position} holds {holding} bottles. Tap Move to spread them out.</div>}\n            <div style={{fontSize:'12px',color:isStale?'#C8602A':'#C0A890'}}>{locName(entry.location)}</div>")
    # ── drink page ──
    src = rep(src, "        {/* In Cellar */}\n", "        {!askRating && <div style={{margin:'-4px 0 18px'}}><Btn onClick={()=>onEdit(drink,'review')}>{drink.rating!=null ? 'Edit rating and notes' : 'Add rating'}</Btn></div>}\n        <LockWhileSaving>\n        {/* In Cellar */}\n")
    src = rep(src, "        {/* Wine / Whiskey details */}", "        </LockWhileSaving>\n        {/* Wine / Whiskey details */}")
    src = rep(src, "onFinish={(...a)=>{setAskRating(true);onFinishStock(...a);}}", "onFinish={async (...a)=>{ if (await onFinishStock(...a)) setAskRating(true); }}")
    src = rep(src, "            <Btn onClick={()=>{setConfirmDel(false);onDelete(drink.id);}}", "            <Btn onClick={once(()=>{setConfirmDel(false);onDelete(drink.id);})}")
    src = rep(src, "<Btn onClick={()=>{setAsk(false);onPutBack(entry.id);}}", "<Btn onClick={once(()=>{setAsk(false);onPutBack(entry.id);})}")
    src = rep(src, ">No bottles in your cellar</div>\n            <button", ">No bottles in your cellar. This drink stays under All drinks.</div>\n            <button")
    src = rep(src, "        {/* Rating */}\n", "        {/* Rating */}\n")
    src = rep(src, "letterSpacing:'.08em'}}>My Score</div>\n                  {drink.reviewDate && <div style={{fontSize:'11px',color:'#9C856E',marginTop:'2px'}}>{drink.reviewDate}</div>}", "letterSpacing:'.08em'}}>My rating</div>\n                  {drink.reviewDate && <div style={{fontSize:'11px',color:'#9C856E',marginTop:'2px'}}>{niceDate(drink.reviewDate)}</div>}")
    src = rep(src, "letterSpacing:'.08em'}}>Expert</div>", "letterSpacing:'.08em'}}>Expert rating</div>")
    src = rep(src, "marginTop:'4px'}}>{drink.reviewDate}</div>}", "marginTop:'4px'}}>{niceDate(drink.reviewDate)}</div>}")
    src = rep(src, "title={total > 0 ? `In Your Cellar · ${total} bottle${total>1?'s':''}` : 'In Your Cellar'}", "title={total > 0 ? `In your cellar · ${bottlesText(total)}` : 'In your cellar'}")
    src = rep(src, "<button className=\"det-back\"  onClick={onClose} style={{background:'none',border:'none',color:'#C8922A',fontSize:'14px'}}>", "<button className=\"det-back\"  onClick={onClose} style={{background:'none',border:'none',color:'#C8922A',fontSize:'14px',minHeight:'44px',padding:'0 14px 0 0'}}>")
    src = rep(src, "<button className=\"det-close\" onClick={onClose} style={{background:'none',border:'none',color:'#9A836C',fontSize:'16px'}}>", "<button className=\"det-close\" aria-label=\"Close\" onClick={onClose} style={{background:'none',border:'none',color:'#9A836C',fontSize:'16px',width:'40px',height:'40px'}}>")
    src = rep(src, "borderRadius:'5px',fontSize:'11px',width:'100%'}}>\n                + Add bottles", "borderRadius:'5px',fontSize:'11px',width:'100%',minHeight:'44px'}}>\n                + Add bottles")
    src = rep(src, "borderRadius:'6px',fontSize:'12px',width:'100%'}}>\n              + Add bottles", "borderRadius:'6px',fontSize:'12px',width:'100%',minHeight:'44px'}}>\n              + Add bottles")

    # ── form ──
    src = rep(src, "function AddEditView({ drink, onSave, onCancel, startTab }) {", "function AddEditView({ drink, onSave, onCancel, startTab, onDirty, occupiedPositions }) {")
    src = rep(src, "      const [tab, setTab] = useState(startTab || 'details');\n", r"""      const [tab, setTab] = useState(startTab || 'details');
      // One id per form: pressing Add twice, or again after a lost reply, is still the same drink.
      const ids = useRef(null); if (!ids.current) ids.current = { drink: uid(), stock: uid(), start: JSON.stringify(form) };
      const [busy, setBusy] = useState(false), busyNow = useRef(false), gone = useRef(false);
      const [err, setErr] = useState('');
      const taken = k => !!occupiedPositions?.has(k);
      useEffect(() => { onDirty(JSON.stringify(form) !== ids.current.start); setErr(''); }, [form]);
      useEffect(() => { gone.current = false; return () => { gone.current = true; }; }, []);
""")
    src = between(src, "        if (!form.name.trim()) { alert(", "        const drinkData = {", r"""        if (busyNow.current) return;
        const stop = (m, t) => { setErr(m); if (t) setTab(t); };
        const num = (v, lo, hi, whole) => v === '' || v == null || (Number.isFinite(+v) && +v >= lo && +v <= hi && (!whole || Number.isInteger(+v)));
        if (!form.name.trim()) return stop('Enter a name.', 'details');
        if (!num(form.year, 1800, 2100, true)) return stop('Vintage must be a year, such as 2019.', 'details');
        if (!num(form.price, 0, 10000000)) return stop('Price must be 0 or more.', 'details');
        if (!num(form.ageStatement, 0, 200, true)) return stop('Age must be a whole number of years.', 'details');
        if (!num(form.abv, 0, 100)) return stop('ABV must be between 0 and 100.', 'details');
        if (form.addToStock && !isEdit) {
          const addLoc = locations.find(l => l.id === form.location);
          if (addLoc?.positionsPerRow ? !form.positions.length : (form.quantity === '' || !num(form.quantity, 1, 100000, true))) return stop(addLoc?.positionsPerRow ? 'Tap a position for each bottle.' : 'Enter how many bottles: a whole number, 1 or more.', 'details');
          const clash = addLoc?.positionsPerRow && form.positions.find(p => taken(`${form.location}:${form.sublocation}:${p}`));
          if (clash) return stop(`Position ${clash} is taken. Pick another.`, 'details');
        }
""")
    src = rep(src, "          id: drink?.id || uid(),\n", "          id: drink?.id || ids.current.drink,\n")
    src = between(src, "          stock: isEdit ? (drink.stock||[]) : (form.addToStock ? [{", "        };\n        onSave(drinkData);", r"""          stock: isEdit ? (drink.stock||[]) : !form.addToStock ? [] : (posCount ? form.positions : [null]).map((p, i) => ({
            id:ids.current.stock + i, location:form.location, sublocation:form.sublocation,
            position:p, quantity:p === null ? +form.quantity : 1,
            dateAdded:today(), status:'in_stock', dateFinished:null,
          })),
""")
    src = rep(src, "position:null, quantity:1,\n    };", "positions:[], quantity:1,\n    };")
    src = rep(src, "u.position    = null;", "u.positions   = [];"); src = rep(src, "||''; u.position=null; }", "||''; u.positions=[]; }"); src = rep(src, "{ u.position=null; }", "{ u.positions=[]; }")
    src = rep(src, "        onSave(drinkData);\n", "        busyNow.current = true; setBusy(true);\n        Promise.resolve(onSave(drinkData)).finally(() => { busyNow.current = false; if (!gone.current) setBusy(false); });\n")
    src = rep(src, "          <div style={{display:'flex',gap:'10px',marginTop:'22px'}}>\n            <Btn onClick={save} variant=\"primary\" style={{padding:'11px 26px',fontSize:'13px'}}>{isEdit?'Save Changes':'Add Drink'}</Btn>", "          {err && <div role=\"alert\" style={{...errText,marginTop:'18px'}}>{err}</div>}\n          <div style={{display:'flex',gap:'10px',marginTop:err?'10px':'22px'}}>\n            <Btn onClick={save} disabled={busy} variant=\"primary\" style={{padding:'11px 26px',fontSize:'13px',minHeight:'46px',opacity:busy?0.6:1}}>{busy?'Saving…':isEdit?'Save changes':'Add drink'}</Btn>")
    src = rep(src, "{isEdit?'Edit Drink':'Add Drink'}</h1>\n          <button onClick={onCancel} style={{background:'none',border:'none',color:'#9A836C',fontSize:'18px'}}>", "{isEdit?'Edit drink':'Add drink'}</h1>\n          <button onClick={onCancel} aria-label=\"Close\" style={{background:'none',border:'none',color:'#9A836C',fontSize:'18px',width:'44px',height:'44px'}}>")
    src = rep(src, "[['details','Details'],['review','Tasting & Review']]", "[['details','Details'],['review','Rating and notes']]")
    src = rep(src, "title=\"🍷 Wine Details\"", "title=\"🍷 Wine details\""); src = rep(src, "accentColor=\"#8B1A35\"", "accentColor=\"#C8922A\"")
    src = rep(src, "title=\"🥃 Whisky Details\"", "title=\"🥃 Whisky details\""); src = rep(src, "title=\"Wine Details\"", "title=\"Wine details\""); src = rep(src, "title=\"Whisky Details\"", "title=\"Whisky details\"")
    src = rep(src, "label=\"Grape Variety\"", "label=\"Grape\""); src = rep(src, "label=\"Appellation / AOC\"", "label=\"Appellation\""); src = rep(src, "label=\"Age Statement\"", "label=\"Age\"")
    src = rep(src, "label=\"Cask Type\"", "label=\"Cask\""); src = rep(src, "label=\"Mash Bill\"", "label=\"Mash bill\"", 2); src = rep(src, "label=\"ABV (%)\"", "label=\"ABV %\""); src = rep(src, "'NAS (No Age Statement)'", "'No age statement'")
    src = rep(src, "title=\"📍 In Your Cellar?\"", "title=\"📍 Bottles\""); src = rep(src, "'Yes — add to cellar now':'No — just logging a tasting'", "'I have bottles to add to my cellar':'No bottles. Save just the drink'")
    src = rep(src, "                <button onClick={()=>set('addToStock',!form.addToStock)}\n                  style={{width:'36px',height:'20px',borderRadius:'10px'", "                <button role=\"switch\" aria-checked={form.addToStock} aria-label=\"Add bottles to my cellar\" onClick={()=>set('addToStock',!form.addToStock)}\n                  style={{width:'36px',height:'20px',borderRadius:'10px'")
    src = between(src, "                  {posCount > 0 && (<FField label=\"Position\" hint=", "                  <FField label=\"Quantity\">", "                  {!posCount && ")
    src = rep(src, "onChange={e=>set('quantity',e.target.value)} min=\"1\"/></FField>\n                </FRow>\n", "onChange={e=>set('quantity',e.target.value)} min=\"1\"/></FField>}\n                </FRow>\n                {posCount > 0 && <PositionPicker loc={selLoc} shelf={form.sublocation} picked={form.positions} max={99} isTaken={taken} onChange={p=>set('positions',p)}/>}\n")
    src = rep(src, "label=\"Quantity\"", "label=\"How many?\"")
    src = rep(src, "              {form.addToStock && (<div style={{display:'flex',flexDirection:'column',gap:'11px'}}>\n", "              {form.addToStock && (<div style={{display:'flex',flexDirection:'column',gap:'11px'}}>\n                {locations.every(l=>l.system) && <div style={askText}>You have no locations yet, so bottles go to Unassigned. Add locations under Map, then Locations.</div>}\n")
    src = rep(src, "<Box title=\"Rating\">", "<Box title=\"My rating\">"); src = rep(src, "title=\"Expert Rating\"", "title=\"Expert rating\"")
    src = rep(src, "marginTop:'8px',background:'none',border:'none',color:'#94816A',fontSize:'11px',padding:0}}>Remove rating", "marginTop:'4px',background:'none',border:'none',color:'#A3886E',fontSize:'12px',padding:0,minHeight:'40px'}}>Clear rating")
    src = rep(src, "marginTop:'8px',background:'none',border:'none',color:'#94816A',fontSize:'11px',padding:0}}>Remove expert rating", "marginTop:'4px',background:'none',border:'none',color:'#A3886E',fontSize:'12px',padding:0,minHeight:'40px'}}>Clear expert rating")
    src = rep(src, "<span key={v} style={{fontSize:'9px',color:'#A3886E',background:'#160E08',borderRadius:'3px',padding:'2px 6px',whiteSpace:'nowrap',cursor:'pointer'}} onClick={()=>set('rating',v)}>{v} {l}</span>", "<button key={v} type=\"button\" style={{fontSize:'12px',color:'#C0A890',background:'#160E08',border:'1px solid #2A1E16',borderRadius:'5px',padding:'0 10px',minHeight:'40px',whiteSpace:'nowrap'}} onClick={()=>set('rating',v)}>{v} {l}</button>")
    src = rep(src, "<span key={v} style={{fontSize:'9px',color:'#607EAA',background:'#080C18',borderRadius:'3px',padding:'2px 6px',whiteSpace:'nowrap',cursor:'pointer'}} onClick={()=>set('expertRating',v)}>{v} {l}</span>", "<button key={v} type=\"button\" style={{fontSize:'12px',color:'#8FAAD0',background:'#080C18',border:'1px solid #1E2A40',borderRadius:'5px',padding:'0 10px',minHeight:'40px',whiteSpace:'nowrap'}} onClick={()=>set('expertRating',v)}>{v} {l}</button>")
    src = rep(src, "<input type=\"number\" min=\"0\" max=\"100\" value={form.rating??''} placeholder=\"—\"", "<input type=\"number\" className=\"big-score\" aria-label=\"My rating\" min=\"0\" max=\"100\" value={form.rating??''} placeholder=\"—\"")
    src = rep(src, "      input, textarea, select { font-size: 16px !important; }", "      input.big-score { font-size: 46px !important; }\n      input:not(.big-score), textarea, select { font-size: 16px !important; }")
    src = rep(src, "placeholder=\"Source — e.g. Wine Spectator, Robert Parker\"", "placeholder=\"Who rated it, e.g. Wine Spectator\"")
    src = rep(src, "label=\"Date Tasted\"", "label=\"Date tasted\""); src = rep(src, "label=\"Review / Notes\"", "label=\"Review\""); src = rep(src, "title=\"Tasting Notes\"", "title=\"Tasting notes\"", 2)

    # ── lists, search, names ──
    src = between(src, "    const matchesQuery = (d, query) => {", "    // '2026-12-29' ->", r"""    // Search ignores capitals and accents, and every word must match somewhere: name, producer, year, type, place and so on.
    const plain = s => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    const matchesQuery = (d, query, locations) => {
      const words = plain(query).split(/\s+/).filter(Boolean);
      if (!words.length) return true;
      const places = inStockEntries(d).flatMap(s => [locations.find(l => l.id === s.location)?.name, s.sublocation]);
      const text = plain([d.name, d.producer, d.type, ...(d.type === 'wine' ? [d.wineColor, d.grape, d.region, d.appellation, d.isNV ? 'nv' : d.year] : [d.whiskyStyle, d.whiskyRegion, d.caskType, d.isNAS ? 'nas' : d.ageStatement]), ...places].join(' '));
      return words.every(w => text.includes(w));
    };
""")
    src = rep(src, "return matchesQuery(d, query);\n", "return matchesQuery(d, query, locations);\n", 2)
    src = rep(src, "&& matchesQuery(d, query)).sort(", "&& matchesQuery(d, query, locations)).sort(")
    src = rep(src, "placeholder=\"Search…\"", "placeholder=\"Search…\" aria-label=\"Search\"", 2)
    src = rep(src, "['location','Storage']", "['location','Location']", 3)
    src = rep(src, "<button key={v} onClick={()=>setTypeFilter(v)}", "<button key={v} onClick={()=>handleTypeFilter(v)}")
    src = between(src, "      function handleTypeFilter(v) {", "      const cellarDrinks = drinks.filter(isInCellar);\n      const filtered", "      function handleTypeFilter(v) {\n        setTypeFilter(v);\n        if (!getSortOptions(v).some(([k]) => k === sortBy)) { setSortBy('name'); setSortDir('asc'); }   // that sort does not exist for this type\n      }\n\n")
    src = rep(src, "      const filtered = drinks.filter(d => {\n", "      function handleTypeFilter(v) {\n        setTypeFilter(v);\n        if (!getSortOptions(v).some(([k]) => k === sortBy)) { setSortBy('rating'); setSortDir('desc'); }\n      }\n      const filtered = drinks.filter(d => {\n")
    src = rep(src, "[['all','All drinks'],['in-stock','In cellar'],['finished','Finished']]", "[['all','Any'],['in-stock','In cellar'],['finished','Finished']]")
    src = rep(src, "'Add your first bottle to begin'", "'Add your first drink to begin'")
    src = rep(src, "under All drinks`}</div>\n              </div>", "under All drinks`}</div>\n                {!query.trim() && !cellarDrinks.length && <div style={{display:'flex',gap:'10px',justifyContent:'center',flexWrap:'wrap',marginTop:'18px'}}><Btn onClick={onAdd} variant=\"primary\" style={askBtn}>Add a drink</Btn><Btn onClick={onGuide} style={askBtn}>How it works</Btn></div>}\n              </div>")
    src = rep(src, "    function CellarView({ drinks, ", "    function CellarView({ onAdd, onGuide, drinks, "); src = rep(src, "<CellarView   {...sp}/>", "<CellarView   {...sp} onAdd={startAdd} onGuide={showGuide}/>")
    src = rep(src, "label:'My Cellar',  icon", "label:'Cellar',     icon"); src = rep(src, "label:'Cellar Map',  icon", "label:'Map',        icon")
    src = rep(src, "</span>Add Drink\n", "</span>Add drink\n"); src = rep(src, ">Cellar Map</h1>", ">Map</h1>"); src = rep(src, ">Est. Value</div>", ">Estimated value</div>")
    src = rep(src, "title=\"Cellar Management\"", "title=\"Settings\" aria-label=\"Settings\"", 2)
    src = rep(src, "color:'#94816A',fontSize:'20px',cursor:'pointer',padding:'4px',lineHeight:1,flexShrink:0}}", "color:'#A3886E',fontSize:'22px',cursor:'pointer',width:'44px',height:'44px',marginRight:'-10px',lineHeight:1,flexShrink:0}}")
    src = rep(src, "color:'#94816A',fontSize:'12px',cursor:'pointer',padding:'2px 4px'}}", "color:'#A3886E',fontSize:'18px',cursor:'pointer',width:'36px',height:'36px',lineHeight:1}}")
    src = rep(src, ">bottles</div>\n          </div>)}\n          <button", ">{totalBottles===1?'bottle':'bottles'}</div>\n          </div>)}\n          <button")
    src = rep(src, "{entries.reduce((s,e)=>s+e.quantity,0)} bottles</div>", "{bottlesText(countOf(entries))}</div>")
    src = rep(src, "marginTop:'3px',letterSpacing:'.1em',textTransform:'uppercase'}}>{inCellar.length} in cellar</div>", "marginTop:'3px',letterSpacing:'.06em',textTransform:'uppercase'}}>{inCellar.length} {inCellar.length===1?'drink':'drinks'}, {bottlesText(countOf(inCellar.flatMap(inStockEntries)))}</div>")
    src = rep(src, ">In Cellar</div>", ">In your cellar</div>")

    src = between(src, "    function PositionGrid({ positionsPerRow, entries, selected, onSelect }) {", "    // ─── Locations ─", r"""    function PositionGrid({ positionsPerRow, entries, selected, onSelect }) {
      const cols = Math.min(positionsPerRow, 16);
      const all = Array.from({length:positionsPerRow}, (_,i) => ({ pos:i+1, here:entries.filter(e=>e.position===i+1) }));
      const doubled = all.filter(x => countOf(x.here) > 1);
      return (<div>
        <div style={{display:'grid',gridTemplateColumns:`repeat(${cols}, minmax(0, 1fr))`,gap:'4px',background:'#0A0604',borderRadius:'5px',padding:'6px',border:'1px solid #160E08'}}>
          {all.map(({ pos, here }) => {
            const entry = here[0], isSel = here.some(e => selected?.id===e.drink.id), many = countOf(here) > 1;
            return (<div key={pos}
              onClick={entry?()=>onSelect(isSel?null:entry.drink):undefined}
              title={entry?`${here.map(e=>e.drink.name).join(', ')} \u2014 Position ${pos}`:`Position ${pos} \u2014 empty`}
              style={{display:'flex',flexDirection:'column',alignItems:'center',minHeight:'44px',justifyContent:'flex-end',cursor:entry?'pointer':'default',position:'relative',transform:isSel?'scale(1.1)':'scale(1)',transition:'transform 0.15s'}}>
              {entry ? <Bottle drink={entry.drink} size={30} colorOverride={isSel?'#C8922A':undefined}/> : <div style={{opacity:0.13}}><WineBottle color="#8A6A50" size={30}/></div>}
              <span style={{fontSize:'9px',color:many?'#E08050':entry?(isSel?'#C8922A':'#94816A'):'#6A5644',lineHeight:1,marginTop:'2px'}}>{pos}</span>
              {many && <span style={{position:'absolute',top:0,right:'-2px',fontSize:'9px',background:'#E08050',color:'#0C0806',borderRadius:'3px',padding:'0 3px',fontWeight:'700',lineHeight:'1.4'}}>!</span>}
            </div>);
          })}
        </div>
        {doubled.map(({ pos, here }) => (<div key={pos} style={{marginTop:'6px',padding:'8px 10px',borderRadius:'5px',border:'1px solid #E0805055',fontSize:'12px',color:'#E08050',lineHeight:'1.5'}}>
          ⚠ Position {pos} holds {countOf(here)} bottles. Open and move them:
          <div style={{display:'flex',gap:'6px',flexWrap:'wrap',marginTop:'6px'}}>{here.map(e => <Btn key={e.id} onClick={()=>onSelect(e.drink)}>{e.drink.name}{e.quantity>1?` (${e.quantity})`:''}</Btn>)}</div>
        </div>))}
      </div>);
    }

""")
    src = rep(src, "style={{padding:'4px 9px',borderRadius:'12px',fontSize:'10px',border:ratingMode===v", "style={{padding:'4px 12px',minHeight:'36px',borderRadius:'18px',fontSize:'12px',border:ratingMode===v")
    src = rep(src, "style={{padding:'5px 11px',borderRadius:'14px',fontSize:'11px',whiteSpace:'nowrap',border:stockFilter===v", "style={{padding:'6px 12px',minHeight:'36px',borderRadius:'18px',fontSize:'12px',whiteSpace:'nowrap',border:stockFilter===v")
    # ── settings ──
    src = rep(src, "    // ─── Settings / Danger Zone ─", GUIDE + "    // ─── Settings / Danger Zone ─")
    src = rep(src, ">Cellar Management</h1>\n              <p style={{color:'#A3886E',fontSize:'11px',marginTop:'2px'}}>Bulk operations on your data — read carefully</p>", ">Settings</h1>")
    src = rep(src, "<button onClick={onClose} style={{background:'none',border:'none',color:'#C8922A',fontSize:'18px',cursor:'pointer',padding:'0 4px',lineHeight:1}}>←</button>", "<button onClick={onClose} aria-label=\"Back\" style={{background:'none',border:'none',color:'#C8922A',fontSize:'20px',cursor:'pointer',width:'44px',height:'44px',marginLeft:'-10px',lineHeight:1}}>←</button>")
    src = rep(src, "    function SettingsView({ onClose,", "    function SettingsView({ guideOpen, onGuide, onClose,"); src = rep(src, "<SettingsView onClose=", "<SettingsView guideOpen={guideOpen} onGuide={()=>setGuideOpen(o=>!o)} onClose=")
    src = rep(src, "            <AccountBox user={user}", "            <GuideBox open={guideOpen} onToggle={onGuide}/>\n            <AccountBox user={user}")
    src = rep(src, ">Personal Rating Scale</div>", ">My rating labels</div>"); src = rep(src, ">Quick-select chips when rating a drink — your own benchmarks</div>", ">Your own names for scores. They appear as shortcuts when you rate a drink.</div>")
    src = rep(src, "                <button onClick={resetScale} style={{background:'none',border:'1px solid #2A1E16',color:'#9C856E',fontSize:'11px',padding:'4px 10px',borderRadius:'5px',cursor:'pointer'}}>Reset</button>\n              </div>\n", "                <Btn onClick={()=>JSON.stringify(scale)===JSON.stringify(DEFAULT_SCALE)?resetScale():setAskReset(true)}>Reset</Btn>\n              </div>\n              {askReset && <Ask title=\"Reset your rating labels?\" text=\"Your own labels will be replaced with the standard ones.\" yes=\"Reset labels\" danger onYes={()=>{setAskReset(false);resetScale();}} onNo={()=>setAskReset(false)}/>}\n")
    src = rep(src, "      const [active,  setActive]  = useState(null);\n", "      const [active,  setActive]  = useState(null);\n      const [askReset, setAskReset] = useState(false);\n")
    src = rep(src, "<button onClick={()=>removeChip(i)} style={{background:'none',border:'none',color:'#94816A',fontSize:'16px',cursor:'pointer',padding:'0 4px',lineHeight:1}}>×</button>", "<button onClick={()=>removeChip(i)} aria-label=\"Delete label\" style={{background:'none',border:'none',color:'#A3886E',fontSize:'16px',cursor:'pointer',width:'40px',height:'40px',flexShrink:0,lineHeight:1}}>✕</button>")
    src = rep(src, "placeholder=\"pts\"/>", "placeholder=\"Score\" aria-label=\"Score\"/>").replace("width:'52px',fontSize:'12px'", "width:'70px',fontSize:'12px'")
    src = rep(src, "fontSize:'11px',padding:'6px 14px',borderRadius:'5px',width:'100%',cursor:'pointer'}}>+ Add chip", "fontSize:'11px',padding:'6px 14px',minHeight:'44px',borderRadius:'5px',width:'100%',cursor:'pointer'}}>+ Add label")
    src = rep(src, "⚠ These operations cannot be undone. Each one requires you to type a confirmation phrase before it can run. Use Download my data above first if you might want a copy.", "⚠ These change your whole cellar and cannot be undone. Each one asks you to type a phrase first. Use Download my data above if you might want a copy.")
    src = rep(src, "placeholder=\"Display name\"", "placeholder=\"Your name\" aria-label=\"Your name\"")
    src = rep(src, "everything in your cellar: drinks, tasting notes, ratings, locations. There is no undo.", "everything in it: drinks, bottles, ratings, notes, finished lists and locations. It cannot be undone.")
    src = rep(src, "'Deleting...'", "'Deleting…'"); src = rep(src, "'Looking up...'", "'Looking up…'")
    a = src.index('const DANGER_OPS = ['); b = src.index('\n    ];', a); t = src[a:b]
    t = t.replace('ratings, tasting notes and finished list', 'ratings, notes and finished list').replace('Your rating scale', 'Your rating labels').replace('rating scale are kept', 'rating labels are kept').replace('Your rating labels goes back', 'Your rating labels go back').replace('Your rating labels is kept', 'Your rating labels are kept').replace('locations and shelves. Your', 'locations and shelves. Your').replace('a sample cellar layout', 'sample locations').replace('ratings, notes, finished list and locations\'', 'ratings, notes, finished list, locations and rating labels\'')
    src = src[:a] + t + src[b:]

    # ── keyboard, screen readers, tap areas ──
    src = rep(src, "    // ─── Shared UI ─", "    // Makes a tappable box work with the keyboard and screen readers too.\n    const press = fn => ({ role:'button', tabIndex:0, onClick:()=>fn(), onKeyDown:e=>{ if (e.target===e.currentTarget && (e.key==='Enter'||e.key===' ')) { e.preventDefault(); fn(); } } });\n\n    // ─── Shared UI ─")
    src = rep(src, "<div key={tab.id} onClick={tab.id==='add' ? onAdd : ()=>onNav(tab.id)}", "<div key={tab.id} {...press(tab.id==='add' ? onAdd : ()=>onNav(tab.id))} aria-current={active?'page':undefined}")
    src = rep(src, "<div key={item.id} onClick={()=>onNav(item.id)}", "<div key={item.id} {...press(()=>onNav(item.id))} aria-current={active?'page':undefined}")
    src = rep(src, "<div onClick={onAdd} style", "<div {...press(onAdd)} style")
    src = rep(src, "      return (<div onClick={onClick}\n", "      return (<div {...press(onClick)}\n")
    src = rep(src, "<div key={e.id} title={e.drink.name} onClick={()=>onSelect(isSel?null:e.drink)} style={{", "<div key={e.id} title={e.drink.name} aria-label={`${e.drink.name}, ${bottlesText(e.quantity)}`} {...press(()=>onSelect(isSel?null:e.drink))} style={{padding:'6px 9px',", 2)
    src = rep(src, "              onClick={entry?()=>onSelect(isSel?null:entry.drink):undefined}\n", "              {...(entry ? press(()=>onSelect(isSel?null:entry.drink)) : {})}\n")
    src = rep(src, "<div onClick={()=>setOpen(!open)} style", "<div {...press(()=>setOpen(!open))} aria-expanded={open} style")
    src = rep(src, "    function FField({ label, children, hint }) {\n      return (<div>\n        <label style", "    function FField({ label, children, hint }) {\n      const id = React.useId(), field = React.isValidElement(children) && ['input','select','textarea'].includes(children.type);\n      return (<div>\n        <label htmlFor={field?id:undefined} style")
    src = rep(src, "marginBottom:'5px'}}>{label}</label>\n        {children}\n", "marginBottom:'5px'}}>{label}</label>\n        {field ? React.cloneElement(children, { id }) : children}\n")
    src = rep(src, "    /* CSS media queries for layout", "    :focus-visible { outline: 2px solid #E8C170; outline-offset: 2px; }\n\n    /* CSS media queries for layout")
    src = rep(src, "      useEffect(() => {\n        const h = hist.current;\n        const onPop = e => {", "      const onEscape = useRef(() => {});\n      onEscape.current = () => { if (askLeave) setAskLeave(null); else if (selected && view !== 'add') setSelected(null); };\n      useEffect(() => { const k = e => { if (e.key === 'Escape') onEscape.current(); }; window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k); }, []);\n      useEffect(() => {\n        const h = hist.current;\n        const onPop = e => {")
    src = rep(src, "        } else setAppError(e instanceof ApiError && (e.code === 'network' || ERROR_TEXT[e.code]) ? e.message : fallback);", "        } else setAppError(e instanceof ApiError && e.code === 'network' ? 'Not saved. Check your connection and try again.' : e instanceof ApiError && ERROR_TEXT[e.code] ? e.message : fallback);")

    # ── text sizes: nothing below 9 px, body text 12 px ──
    src = re.sub(r"fontSize:'(7|8|9|10|11)px'", lambda m: "fontSize:'%spx'" % {'7':'9','8':'10','9':'11','10':'12','11':'12'}[m[1]], src)
    for old in ('window.confirm', 'alert(', 'Row / Shelf', 'chip"', 'Another Location', 'onUpdateLocations'): assert old not in src, old
    return src
