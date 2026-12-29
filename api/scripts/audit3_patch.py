"""Second round of audits, 29 Dec 2026. Applied by build-web.py after audit2_patch.py.
 Positions: picks are kept when switching shelf, with a running total; at most 48 per shelf; the server's position_taken is explained.
 An old "Not saved" goes away when the next save starts. Questions and errors in Locations appear under the control they belong to.
 One block per shelf for bottles in numbered positions. No lock on Locations. Rating button always there, "How was it?" at the top.
 Messages keep clear of buttons. A half-typed name is saved on leaving. A drink you already have is recognised. Search reads notes."""
import re
def rep(src, old, new, n=1):
    assert src.count(old) == n, (src.count(old), old[:110])
    return src.replace(old, new)
def between(src, start, end, new):
    assert src.count(start) == 1, (src.count(start), start[:90])
    a = src.index(start); b = src.index(end, a + 1)
    return src[:a] + new + src[b:]

PICKER = r"""    // A numbered position holds exactly ONE bottle. You tap the positions, and each one you tap is one bottle.
    // `picks` ([{shelf, position}]) covers all shelves of the location, so switching shelf keeps what was tapped.
    // `max`: how many may be picked when moving bottles; without it, as many as are free.
    const samePick = (a, b) => a.shelf === b.shelf && a.position === b.position;
    const picksText = picks => { const by = new Map(); for (const p of picks) by.set(p.shelf, [...(by.get(p.shelf) || []), p.position]); return [...by].map(([s, n]) => `${s} (${n.sort((a,b)=>a-b).join(', ')})`).join(', '); };
    function PositionPicker({ loc, shelf, picks, onChange, isTaken, max }) {
      const all = Array.from({length:loc.positionsPerRow},(_,i)=>i+1), free = all.filter(p => !isTaken(`${loc.id}:${shelf}:${p}`));
      const has = p => picks.some(x => samePick(x, { shelf, position:p })), full = !!max && picks.length >= max;
      const tap = p => { const me = { shelf, position:p }; onChange(has(p) ? picks.filter(x => !samePick(x, me)) : max === 1 ? [me] : full ? picks : [...picks, me]); };
      const left = max ? max - picks.length : 0;
      // A pick that was taken on another device meanwhile is dropped, so another can be tapped.
      const gone = picks.filter(p => isTaken(`${loc.id}:${p.shelf}:${p.position}`)).length;
      useEffect(() => { if (gone) onChange(picks.filter(p => !isTaken(`${loc.id}:${p.shelf}:${p.position}`))); }, [gone]);
      return (<div>
        <div style={{fontSize:'11px',color:'#A88C71',textTransform:'uppercase',letterSpacing:'.09em',fontWeight:'600',marginBottom:'6px'}}>Positions on {shelf}</div>
        <div style={{fontSize:'12px',color:'#A3886E',marginBottom:'8px',lineHeight:'1.5'}}>{!free.length ? 'This shelf is full. Pick another shelf.' : max === 1 ? 'Tap a free position.' : max ? `Tap up to ${max} positions, one for each bottle.` : 'Tap a free position for each bottle.'}</div>
        <div role="group" aria-label={`Positions on ${shelf}`} style={{display:'grid',gridTemplateColumns:'repeat(auto-fill, minmax(44px, 1fr))',gap:'6px'}}>
          {all.map(p => { const on = has(p), t = !free.includes(p), off = t || (full && !on && max > 1);
            return <button key={p} type="button" disabled={off} aria-pressed={on} aria-label={`Position ${p}${t?', taken':''}`} onClick={()=>tap(p)}
              style={{minHeight:'44px',borderRadius:'6px',fontSize:'14px',fontWeight:on?'700':'400',border:`1px solid ${on?'#C8922A':'#2A1E16'}`,background:on?'#C8922A':t?'transparent':'#160E08',color:on?'#0C0806':t?'#5A4838':off?'#7A6450':'#C0A890',textDecoration:t?'line-through':'none',cursor:off?'not-allowed':'pointer'}}>{p}</button>; })}
        </div>
        {picks.length > 0 && <div role="status" style={{fontSize:'13px',color:'#E8C170',marginTop:'10px',lineHeight:'1.5'}}>
          {max > 1 ? `${picks.length} of ${max} picked` : bottlesText(picks.length)}: {picksText(picks)}
          {max > 1 && left > 0 && <span style={{display:'block',color:'#A3886E'}}>The other {left === 1 ? 'one stays' : `${left} stay`} where {left === 1 ? 'it is' : 'they are'}.</span>}
        </div>}
      </div>);
    }

"""

ROW = r"""    // ─── Bottles of one drink in one place ─────────────────────────────────
    // Usually one stock entry. Bottles in numbered positions of the same shelf are shown together, and you tap which ones an action is for.
    const groupStock = stock => {
      const m = new Map();
      for (const s of stock) { const k = s.position == null ? s.id : `${s.location}|${s.sublocation}`; m.set(k, [...(m.get(k) || []), s]); }
      return [...m].map(([key, g]) => ({ key, entries: g.sort((a, b) => (a.position || 0) - (b.position || 0)) }));
    };
    const positionsText = list => { const p = [...new Set(list.map(s => s.position))].sort((a,b)=>a-b), out = []; for (let i = 0; i < p.length;) { let j = i; while (p[j+1] === p[j] + 1) j++; out.push(j - i > 1 ? `${p[i]} to ${p[j]}` : p.slice(i, j + 1).join(', ')); i = j + 1; } return `${p.length === 1 ? 'position' : 'positions'} ${out.join(', ')}`; };
    function StockRow({ entries, drinkId, onFinish, onRemove, onMove, occupiedPositions }) {
      const first = entries[0], many = entries.length > 1, total = countOf(entries);
      const [mode, setMode] = useState(null);   // null | 'finish' | 'move' | 'remove'
      const [qty,  setQty]  = useState(1);      // one entry: how many of its bottles
      const [ids,  setIds]  = useState([]);     // several entries: which ones
      const [loc,  setLoc]  = useState(first.location);
      const [sub,  setSub]  = useState(first.sublocation);
      const [picks, setPicks] = useState([]);
      const [err,  setErr]  = useState('');
      const locName = useLocName(), locations = useLocations();
      const selLoc = locations.find(l => l.id === loc), numbered = !!selLoc?.positionsPerRow;
      const chosen = many ? entries.filter(e => ids.includes(e.id)).map(e => ({ id:e.id, quantity:e.quantity })) : [{ id:first.id, quantity: mode==='move' && numbered ? first.quantity : Math.min(qty, first.quantity) }];
      const n = countOf(chosen);
      const keyOf = e => `${e.location}:${e.sublocation}:${e.position}`;
      const held = e => e.position != null ? occupiedPositions?.get(keyOf(e)) || 0 : 0;   // more than 1 only in old data
      const doubled = entries.find(e => held(e) > 1);
      function open(m) { setMode(m); setErr(''); setIds([]); setPicks([]); setQty(m === 'move' ? first.quantity : 1); setLoc(first.location); setSub(first.sublocation); }
      function pickLoc(id) { setLoc(id); setSub(locations.find(l=>l.id===id)?.slots[0] || ''); setPicks([]); setErr(''); }
      function go(act) { if (!n) { setErr('Tap the bottles first.'); return; } setMode(null); act(drinkId, chosen); }
      function move() {
        if (!n) { setErr('Tap the bottles first.'); return; }
        if (numbered && !picks.length) { setErr(n > 1 ? 'Tap a position for each bottle you want to move.' : 'Tap a position.'); return; }
        if (!numbered && !many && loc===first.location && sub===first.sublocation && first.position==null) { setMode(null); return; }
        setMode(null);
        onMove(drinkId, chosen, numbered ? picks.map(p => ({ location:loc, sublocation:p.shelf, position:p.position })) : [{ location:loc, sublocation:sub, position:null }]);
      }
      const which = many && (<div>
        <div style={{fontSize:'12px',color:'#A3886E',marginBottom:'8px'}}>Which bottles? Tap their positions.</div>
        <div role="group" aria-label="Which bottles" style={{display:'flex',flexWrap:'wrap',gap:'6px'}}>
          {entries.map(e => { const on = ids.includes(e.id); return <button key={e.id} type="button" aria-pressed={on} aria-label={`Bottle in position ${e.position}`} onClick={()=>{setIds(on?ids.filter(x=>x!==e.id):[...ids,e.id]);setPicks([]);setErr('');}}
            style={{minWidth:'44px',minHeight:'44px',borderRadius:'6px',fontSize:'14px',fontWeight:on?'700':'400',border:`1px solid ${on?'#C8922A':'#2A1E16'}`,background:on?'#C8922A':'#160E08',color:on?'#0C0806':'#C0A890'}}>{e.position}{e.quantity>1?` (${e.quantity})`:''}</button>; })}
          <Btn onClick={()=>{setIds(ids.length===entries.length?[]:entries.map(e=>e.id));setPicks([]);setErr('');}} style={{minHeight:'44px'}}>{ids.length===entries.length?'None':'All'}</Btn>
        </div>
      </div>);
      const howMany = !many && first.quantity > 1 && <QtyPicker value={qty} max={first.quantity} onChange={setQty}/>;
      const it = n === 1, foot = (yes, act, variant) => (<>
        {err && <div role="alert" style={errText}>{err}</div>}
        <div style={{display:'flex',gap:'8px',flexWrap:'wrap'}}><Btn onClick={once(act)} variant={variant} style={askBtn}>{yes}</Btn><Btn onClick={()=>setMode(null)} style={askBtn}>Cancel</Btn></div>
      </>);
      if (mode === 'finish') return (<InlineBox title="Mark as finished">
        <div style={askText}>For bottles you drank. They leave your cellar and are listed under Finished. You can put them back.</div>
        {which}{howMany}{foot(total > 1 && n ? `Mark ${n} finished` : 'Mark finished', ()=>go(onFinish), 'primary')}
      </InlineBox>);
      if (mode === 'remove') return (<InlineBox title="Remove bottles">
        <div style={askText}>For mistakes, gifts or breakages. Removed bottles are not listed as finished. The drink, rating and notes stay.</div>
        {which}{howMany}{foot(n ? `Remove ${bottlesText(n)}` : 'Remove', ()=>go(onRemove), 'danger')}
      </InlineBox>);
      if (mode === 'move') return (<InlineBox title="Move bottles">
        {which}{!numbered && howMany}
        <FField label="Move to"><select value={loc} onChange={e=>pickLoc(e.target.value)}>{locations.map(l=><option key={l.id} value={l.id}>{l.name}</option>)}</select></FField>
        <FField label="Shelf"><select value={sub} onChange={e=>{setSub(e.target.value);setErr('');}}>{(selLoc?.slots||[]).map(s=><option key={s} value={s}>{s}</option>)}</select></FField>
        {numbered && (n > 0
          ? <PositionPicker loc={selLoc} shelf={sub} picks={picks} max={n} onChange={p=>{setPicks(p);setErr('');}} isTaken={k => { const own = entries.find(e => keyOf(e) === k && chosen.some(c => c.id === e.id)); return own ? held(own) > own.quantity : !!occupiedPositions?.has(k); }}/>
          : <div style={askText}>Tap the bottles above first, then their new positions.</div>)}
        {foot('Move here', move, 'primary')}
      </InlineBox>);

      const place = locations.find(l => l.id === first.location);
      const isStale = !place || (!!place.slots?.length && !place.slots.includes(first.sublocation)) || (first.position != null && !!place.positionsPerRow && entries.some(e => e.position > place.positionsPerRow));
      const dates = [...new Set(entries.map(e => e.dateAdded).filter(Boolean))].sort();
      const warn = isStale ? 'This place no longer exists. Tap Move to pick another.' : doubled ? `Position ${doubled.position} holds ${held(doubled)} bottles. Tap Move to spread them out.` : place.positionsPerRow && first.position == null ? 'No position yet. Tap Move to pick one.' : null;
      return (<div style={{background:warn?'#1C0E06':'#160E08',borderRadius:'6px',padding:'10px 12px',marginBottom:'7px',border:warn?'1px solid #C8602A33':'none'}}>
        {warn && <div style={{fontSize:'12px',color:'#E08050',marginBottom:'4px',fontWeight:'600',lineHeight:'1.4'}}>⚠ {warn}</div>}
        <div style={{fontSize:'13px',color:'#C0A890'}}>{locName(first.location)}{first.sublocation ? `, ${first.sublocation}` : ''}</div>
        <div style={{fontSize:'12px',color:'#9C856E',marginTop:'2px',lineHeight:'1.5'}}>{bottlesText(total)}{first.position != null ? ` · ${positionsText(entries)}` : ''}{dates.length === 1 ? ` · added ${niceDate(dates[0])}` : dates.length > 1 ? ` · added ${niceDate(dates[0])} to ${niceDate(dates[dates.length-1])}` : ''}</div>
        <div style={{display:'flex',gap:'8px',marginTop:'10px',flexWrap:'wrap'}}>
          {[['move','Move'],['finish','Mark finished'],['remove','Remove']].map(([m,l])=>(
            <Btn key={m} onClick={()=>open(m)} style={{flex:'1 1 auto',padding:'8px 9px',minHeight:'44px',border:'1px solid #4A3020',color:m==='move'&&warn?'#E8A060':'#B09070',whiteSpace:'nowrap'}}>{l}</Btn>
          ))}
        </div>
      </div>);
    }

    // Finished bottles of the same day and place are one line.
    const groupFinished = list => { const m = new Map(); for (const s of list) { const k = `${s.dateFinished}|${s.location}|${s.sublocation}`; m.set(k, [...(m.get(k) || []), s]); } return [...m].map(([key, entries]) => ({ key, entries })); };
    function FinishedRow({ entries, onPutBack, occupiedPositions }) {
      const [ask, setAsk] = useState(false), [qty, setQty] = useState(1);
      const locName = useLocName(), locations = useLocations();
      const first = entries[0], total = countOf(entries), place = locName(first.location) + (first.sublocation ? `, ${first.sublocation}` : '');
      const numbered = entries.filter(e => e.position != null);
      const lost = takeUnits(entries, qty).some(u => putBackPlace(u.entry, u.quantity, locations, k => occupiedPositions?.has(k)).location !== first.location);
      if (ask) return (<InlineBox title="Put back in your cellar">
        {total > 1 && <QtyPicker value={qty} max={total} onChange={setQty}/>}
        <div style={askText}>{lost ? `The old place is gone or taken, so ${qty === 1 ? 'it' : 'some of them'} will go to Unassigned.` : `Put ${bottlesText(qty)} back in ${place}?`} {qty === 1 ? 'It' : 'They'} will no longer be listed as finished.</div>
        <div style={{display:'flex',gap:'8px'}}>
          <Btn onClick={once(()=>{setAsk(false);onPutBack(entries.map(e=>e.id),qty);})} variant="primary" style={askBtn}>Put back</Btn>
          <Btn onClick={()=>setAsk(false)} style={askBtn}>Cancel</Btn>
        </div>
      </InlineBox>);
      return (<div style={{display:'flex',alignItems:'center',justifyContent:'space-between',gap:'10px',marginBottom:'6px'}}>
        <div style={{minWidth:0}}>
          <div style={{fontSize:'13px',color:'#C0A890'}}>{niceDate(first.dateFinished)} · {bottlesText(total)}</div>
          <div style={{fontSize:'12px',color:'#9A836C',marginTop:'1px'}}>{place}{numbered.length === entries.length ? `, ${positionsText(entries)}` : ''}</div>
        </div>
        <Btn onClick={()=>{setQty(1);setAsk(true);}} style={{minHeight:'44px',flexShrink:0,color:'#B09070'}}>Put back</Btn>
      </div>);
    }

"""

EDITOR = r"""    function LocationEditor({ loc, others, entries, onChange, whenIdle, latest }) {
      const [name,      setName]      = useState(loc.name);
      const [slots,     setSlots]     = useState(loc.slots);
      const [positions, setPositions] = useState(loc.positionsPerRow ?? '');
      const [ask,       setAsk]       = useState(null);   // { at, title, text, yes, op }
      const [err,       setErr]       = useState(null);   // { at, text }: `at` is 'name', 'positions' or a shelf's place in the list
      const typing = useRef(null);   // the box being typed in: a save that finishes meanwhile leaves it alone
      const show = keep => { const l = latest(loc.id) || loc; if (keep !== 'name') setName(l.name); setSlots(p => l.slots.map((s, i) => keep === i && p[i] !== undefined ? p[i] : s)); if (keep !== 'positions') setPositions(l.positionsPerRow ?? ''); };
      const reset = () => show(null);
      const box = (at, save) => ({ onFocus: () => { typing.current = at; }, onBlur: () => { typing.current = null; save(); } });
      useEffect(() => show(typing.current), [loc.name, loc.slots.join('||'), loc.positionsPerRow]);
      const theyMove = n => `${n === 1 ? 'Its 1 bottle' : `Its ${n} bottles`} will move to Unassigned.`;
      const wrong = (at, text) => { setErr({ at, text }); reset(); };
      async function run(op) { setAsk(null); setErr(null); if (!(await onChange({ id: loc.id, ...op }))) reset(); }
      // A tap right after typing: the rename (sent when the box loses focus) is finished first, then the tap is carried out on the result.
      async function act(f) { await whenIdle(); const l = latest(loc.id); if (l) f(l); }
      function nameOp() { const n = name.trim(); return n && n !== loc.name && !others.some(l => l.name.toLowerCase() === n.toLowerCase()) ? { type:'rename-location', name: n } : null; }
      function shelfOp(i) { const from = loc.slots[i], to = (slots[i] || '').trim(); return from && to && to !== from && !loc.slots.some((s, k) => k !== i && s.toLowerCase() === to.toLowerCase()) ? { type:'rename-shelf', from, to } : null; }
      function saveName() {
        const n = name.trim(), op = nameOp();
        if (op) run(op); else if (!n) wrong('name', 'A location needs a name.'); else if (n !== loc.name) wrong('name', `You already have a location called ${n}.`); else setName(n);
      }
      function saveShelf(i) {
        const to = (slots[i] || '').trim(), op = shelfOp(i);
        if (op) run(op); else if (!to) wrong(i, 'A shelf needs a name.'); else if (to !== loc.slots[i]) wrong(i, `${loc.name} already has a shelf called ${to}.`); else setSlots(loc.slots);
      }
      function savePositions() {
        const now = loc.positionsPerRow ?? null, raw = String(positions).trim(), next = raw === '' ? null : Number(raw);
        if (next === now) return;
        if (next !== null && (!Number.isInteger(next) || next < 1 || next > MAX_POSITIONS)) { wrong('positions', `Positions per shelf must be a whole number from 1 to ${MAX_POSITIONS}.`); return; }
        const op = { type:'positions', count: next };
        const numbered = countOf(entries.filter(e => e.position != null)), over = next === null ? 0 : countOf(entries.filter(e => e.position > next));
        if (next === null && numbered) setAsk({ at:'positions', title:'Stop using numbered positions?', text:`${numbered === 1 ? 'Its 1 bottle stays on its shelf but loses its' : `The ${numbered} bottles stay on their shelves but lose their`} position number.`, yes:'Stop using them', op });
        else if (over) setAsk({ at:'positions', title:'Use fewer positions?', text:`${over === 1 ? '1 bottle is' : `${over} bottles are`} in positions above ${next}. Move ${over === 1 ? 'it' : 'them'} to Unassigned?`, yes:`Move ${bottlesText(over)}`, op });
        else run(op);
      }
      // A name still being typed when the screen closes (phone Back) is saved too.
      const leaving = useRef(null); leaving.current = () => { const ops = [nameOp(), ...slots.map((_, i) => shelfOp(i))].filter(Boolean); ops.forEach(op => onChange({ id: loc.id, ...op })); };
      useEffect(() => () => leaving.current(), []);
      const inStock = () => drinksIn(loc.id);
      const drinksIn = () => entries;
      const below = at => (<>
        {ask && ask.at === at && <div style={{margin:'8px 0'}}><Ask title={ask.title} text={ask.text} yes={ask.yes} danger onYes={()=>run(ask.op)} onNo={()=>{setAsk(null);reset();}}/></div>}
        {err && err.at === at && <div role="alert" style={{...errText,margin:'2px 0 10px'}}>{err.text}</div>}
      </>);
      const sq = {background:'none',border:'1px solid #2A1E16',color:'#A3886E',width:'44px',height:'44px',borderRadius:'5px',fontSize:'12px',lineHeight:1,padding:0,flexShrink:0};
      return (<div style={{background:'#110B09',border:'1px solid #1A1008',borderRadius:'10px',marginBottom:'12px',overflow:'hidden'}}>
        <div style={{padding:'13px 14px',borderBottom:'1px solid #160E08'}}>
          <div style={{display:'flex',alignItems:'center',gap:'10px'}}>
            <input value={name} aria-label="Location name" onChange={e=>setName(e.target.value)} {...box('name', saveName)}
              style={{flex:1,fontFamily:"'Playfair Display', serif",fontSize:'15px',color:'#C8922A',background:'transparent',border:'none',borderBottom:'1px solid #2A1A10',borderRadius:0,padding:'8px 4px',width:'auto',minWidth:0}}/>
            <span style={{fontSize:'12px',color:'#A3886E',whiteSpace:'nowrap',flexShrink:0}}>{bottlesText(countOf(entries))}</span>
            <Btn onClick={()=>act(l => { const n = countOf(entries); setErr(null); setAsk({ at:'name', title:'Delete this location?', text:`This deletes ${l.name} and its shelves. ${n ? theyMove(n) : 'It has no bottles.'}`, yes:'Delete location', op:{ type:'delete-location' } }); })} style={{flexShrink:0}}>Delete</Btn>
          </div>
          {below('name')}
        </div>
        <div style={{padding:'12px 14px'}}>
          <div style={{fontSize:'11px',color:'#A3886E',textTransform:'uppercase',letterSpacing:'.08em',marginBottom:'9px'}}>Shelves</div>
          {slots.map((slot,i) => (<div key={i}>
            <div style={{display:'flex',alignItems:'center',gap:'6px',marginBottom:'7px'}}>
              <input value={slot} aria-label="Shelf name" onChange={e=>{const s=[...slots];s[i]=e.target.value;setSlots(s);}} {...box(i, ()=>saveShelf(i))} style={{flex:1,minWidth:0,fontSize:'13px',padding:'9px 10px'}}/>
              <button onClick={()=>act(l => run({ type:'move-shelf', shelf: l.slots[i], by:-1 }))} disabled={i===0} aria-label={`Move ${loc.slots[i]} up`} style={{...sq,opacity:i===0?0.35:1}}>▲</button>
              <button onClick={()=>act(l => run({ type:'move-shelf', shelf: l.slots[i], by:1 }))} disabled={i===slots.length-1} aria-label={`Move ${loc.slots[i]} down`} style={{...sq,opacity:i===slots.length-1?0.35:1}}>▼</button>
              <button onClick={()=>act(l => { const s = l.slots[i]; if (!s) return; const n = l.count(s); setErr(null); setAsk({ at:i, title:'Delete this shelf?', text:`This deletes ${s}. ${n ? theyMove(n) : 'It has no bottles.'}`, yes:'Delete shelf', op:{ type:'delete-shelf', shelf: s } }); })} aria-label={`Delete ${loc.slots[i]}`} style={sq}>✕</button>
            </div>
            {below(i)}
          </div>))}
          <button onClick={()=>act(() => run({ type:'add-shelf' }))} style={{marginTop:'4px',background:'none',border:'1px dashed #2A1E16',color:'#9A836C',padding:'7px 14px',minHeight:'44px',borderRadius:'5px',fontSize:'12px',width:'100%'}}>+ Add shelf</button>
          <div style={{marginTop:'14px',paddingTop:'12px',borderTop:'1px solid #160E08'}}>
            <div style={{fontSize:'11px',color:'#A3886E',textTransform:'uppercase',letterSpacing:'.08em',marginBottom:'6px'}}>Positions per shelf</div>
            <input type="number" aria-label="Positions per shelf" value={positions} min="1" max={MAX_POSITIONS} placeholder="None" onChange={e=>setPositions(e.target.value)} {...box('positions', savePositions)} style={{maxWidth:'160px'}}/>
            <div style={{fontSize:'12px',color:'#94816A',margin:'5px 0',lineHeight:'1.5'}}>Only for racks with numbered positions, up to {MAX_POSITIONS}. Leave empty for ordinary shelves.</div>
            {below('positions')}
          </div>
        </div>
      </div>);
    }

"""

STOCK_OPS = r"""      // picks: [{ id, quantity }], the bottles an action is for. Each function is one save.
      const takeFrom = (stock, picks) => picks.reduce((st, p) => st.map(s => s.id !== p.id ? s : s.quantity > p.quantity ? { ...s, quantity: s.quantity - p.quantity } : null).filter(Boolean), stock);
      const picked = (drink, picks) => { const out = picks.map(p => ({ ...p, entry: (drink.stock||[]).find(s => s.id === p.id && s.status === 'in_stock') })); return out.length && out.every(p => p.entry && p.quantity >= 1 && p.quantity <= p.entry.quantity) ? out : null; };
      async function finishStock(drinkId, picks) {
        return showSaved(await changeDrink(drinkId, drink => {
          const ps = picked(drink, picks); if (!ps) return null;
          return { ...drink, stock: [...takeFrom(drink.stock, picks), ...ps.map(p => ({ ...p.entry, id: p.quantity === p.entry.quantity ? p.entry.id : uid(), quantity: p.quantity, status:'finished', dateFinished: today() }))] };
        }));
      }
      async function removeStock(drinkId, picks) {   // no finished record
        return showSaved(await changeDrink(drinkId, drink => picked(drink, picks) ? { ...drink, stock: takeFrom(drink.stock, picks) } : null));
      }
      // Undoes "finished" for some bottles. Each goes to its old place, or to Unassigned if that is gone or taken.
      async function putBack(drinkId, ids, qty) {
        return showSaved(await changeDrink(drinkId, drink => {
          const units = takeUnits((drink.stock||[]).filter(s => ids.includes(s.id) && s.status === 'finished'), qty); if (!units.length) return null;
          let stock = takeFrom(drink.stock, units.map(u => ({ id: u.entry.id, quantity: u.quantity })));
          const keys = new Set(drinksRef.current.flatMap(inStockEntries).filter(s => s.position != null).map(s => `${s.location}:${s.sublocation}:${s.position}`));
          for (const u of units) {
            const to = putBackPlace(u.entry, u.quantity, locationsRef.current, k => keys.has(k));
            if (to.position != null) keys.add(`${to.location}:${to.sublocation}:${to.position}`);
            stock = joinStock(stock, { ...u.entry, ...to, id: u.quantity === u.entry.quantity ? u.entry.id : uid(), quantity: u.quantity, status:'in_stock', dateFinished: null });
          }
          return { ...drink, stock };
        }));
      }
      // Moves bottles. An ordinary place takes them all; numbered positions take one bottle each, and bottles without a new position stay.
      async function moveStock(drinkId, picks, places) {
        return showSaved(await changeDrink(drinkId, drink => {
          const ps = picked(drink, picks); if (!ps) return null;
          const moving = places[0].position == null ? ps.map(p => ({ entry: p.entry, quantity: p.quantity, to: places[0] }))
            : ps.flatMap(p => Array.from({ length: p.quantity }, () => p.entry)).slice(0, places.length).map((entry, i) => ({ entry, quantity: 1, to: places[i] }));
          const out = new Map(); for (const m of moving) out.set(m.entry.id, (out.get(m.entry.id) || 0) + m.quantity);
          const rest = takeFrom(drink.stock, [...out].map(([id, quantity]) => ({ id, quantity })));
          const others = [...drinksRef.current.filter(d => d.id !== drinkId).flatMap(inStockEntries), ...rest.filter(s => s.status === 'in_stock')];
          const bad = moving.find(m => m.to.position != null && others.some(s => s.location === m.to.location && s.sublocation === m.to.sublocation && s.position === m.to.position)); if (bad) return sayTaken(bad.to);
          const used = new Set(rest.map(s => s.id));
          return { ...drink, stock: moving.map(m => { const id = used.has(m.entry.id) ? uid() : m.entry.id; used.add(id); return { ...m.entry, ...m.to, id, quantity: m.quantity }; }).reduce(joinStock, rest) };
        }));
      }

"""

def apply(src):
    # ── positions ──
    src = rep(src, "    const UNASSIGNED_SHELF = 'No shelf yet';\n", "    const UNASSIGNED_SHELF = 'No shelf yet';\n    const MAX_POSITIONS = 48;   // numbered positions per shelf\n")
    src = rep(src, "      conflict: 'This was changed on another device or tab.',\n", "      conflict: 'This was changed on another device or tab.',\n      position_taken: 'Not saved. That position already holds a bottle, and a position holds only one. Pick another.',\n")
    src = between(src, "    // A numbered position holds exactly ONE bottle.", "    // ─── Mini stock-entry form", PICKER)
    src = between(src, "    function putBackPlace(entry, locations, isTaken) {", "    }\n", r"""    function putBackPlace(entry, quantity, locations, isTaken) {
      const loc = locations.find(l => l.id === entry.location);
      const ok = loc && (!loc.slots?.length || loc.slots.includes(entry.sublocation))
        && (entry.position == null || (quantity === 1 && entry.position <= (loc.positionsPerRow || 0) && !isTaken(`${entry.location}:${entry.sublocation}:${entry.position}`)));
      return ok ? { location: entry.location, sublocation: entry.sublocation, position: entry.position } : { location: 'unassigned', sublocation: UNASSIGNED_SHELF, position: null };
""")
    src = rep(src, "    // Where a finished bottle goes when", "    // The first `qty` bottles of some entries, as [{ entry, quantity }].\n    function takeUnits(entries, qty) { const out = []; let left = qty; for (const entry of entries) { const q = Math.min(left, entry.quantity); if (q > 0) out.push({ entry, quantity: q }); left -= q; } return out; }\n    // Where a finished bottle goes when")
    src = between(src, "    // One finished entry on the drink page.\n", "    // ─── Drink Detail Panel ─", ROW)
    # add bottles
    src = rep(src, "        setPicked([]); setErr('');\n      }\n      const [err", "        setErr(picked.length ? `Your ${picked.length === 1 ? 'pick' : `${picked.length} picks`} in ${selLoc.name} ${picked.length === 1 ? 'was' : 'were'} cleared.` : ''); setPicked([]);\n      }\n      const [err")
    src = rep(src, "onAdd(numbered ? picked.map(p => entry(p, 1)) : [entry(null, n)]);", "onAdd(numbered ? picked.map(p => ({ ...entry(p.position, 1), sublocation: p.shelf })) : [entry(null, n)]);")
    src = rep(src, "<select value={sub} onChange={e=>{setSub(e.target.value);setPicked([]);setErr('');}}>", "<select value={sub} onChange={e=>{setSub(e.target.value);setErr('');}}>")
    src = rep(src, "<PositionPicker loc={selLoc} shelf={sub} picked={picked} max={99} isTaken={taken} onChange={p=>{setPicked(p);setErr('');}}/>", "<PositionPicker loc={selLoc} shelf={sub} picks={picked} isTaken={taken} onChange={p=>{setPicked(p);setErr('');}}/>")
    # add drink
    src = rep(src, "form.positions.find(p => taken(`${form.location}:${form.sublocation}:${p}`));\n          if (clash) return stop(`Position ${clash} is taken. Pick another.`, 'details');", "form.positions.find(p => taken(`${form.location}:${p.shelf}:${p.position}`));\n          if (clash) return stop(`Position ${clash.position} on ${clash.shelf} is taken. Pick another.`, 'details');")
    src = rep(src, "(posCount ? form.positions : [null]).map((p, i) => ({\n            id:ids.current.stock + i, location:form.location, sublocation:form.sublocation,\n            position:p, quantity:p === null ? +form.quantity : 1,", "(posCount ? form.positions : [null]).map((p, i) => ({\n            id:ids.current.stock + i, location:form.location, sublocation:p ? p.shelf : form.sublocation,\n            position:p ? p.position : null, quantity:p ? 1 : +form.quantity,")
    src = rep(src, "          if (key==='sublocation') { u.positions=[]; }\n", "")
    src = rep(src, "<PositionPicker loc={selLoc} shelf={form.sublocation} picked={form.positions} max={99} isTaken={taken} onChange={p=>set('positions',p)}/>", "<PositionPicker loc={selLoc} shelf={form.sublocation} picks={form.positions} isTaken={taken} onChange={p=>set('positions',p)}/>")
    src = rep(src, "<select value={form.location} onChange={e=>set('location',e.target.value)}>", "<select value={form.location} onChange={e=>{ const n=form.positions.length, was=selLoc?.name; set('location',e.target.value); setTimeout(()=>setErr(n ? `Your ${n===1?'pick':`${n} picks`} in ${was} ${n===1?'was':'were'} cleared.` : ''),0); }}>")
    # stock actions
    src = between(src, "      async function finishStock(drinkId, stockId, qty) {", "      // Settings saves go through one queue", STOCK_OPS)
    src = rep(src, "            {inStock.map(entry => (\n              <StockEntryRow key={entry.id} entry={entry} drinkId={drink.id}\n", "            {groupStock(inStock).map(g => (\n              <StockRow key={g.key} entries={g.entries} drinkId={drink.id}\n")
    src = between(src, "            {finished.map(e => <FinishedRow", "\n", "            {groupFinished(finished).map(g => <FinishedRow key={g.key} entries={g.entries} onPutBack={(ids,q)=>onPutBack(drink.id,ids,q)} occupiedPositions={occupiedPositions}/>)}")
    src = rep(src, "              {finished.map(e=>(<div key={e.id} style={{fontSize:'12px',color:'#9C856E',marginBottom:'3px'}}>{niceDate(e.dateFinished)} · {bottlesText(e.quantity)}</div>))}", "              {[...new Set(finished.map(e=>e.dateFinished))].map(d=>(<div key={d||'none'} style={{fontSize:'12px',color:'#9C856E',marginBottom:'3px'}}>{niceDate(d)} · {bottlesText(countOf(finished.filter(e=>e.dateFinished===d)))}</div>))}")
    # map: long shelves wrap in rows of 8 on a phone, 16 on a computer
    src = rep(src, "      const cols = Math.min(positionsPerRow, 16);\n      const all", "      const cols = window.innerWidth < 768 && positionsPerRow > 12 ? 8 : Math.min(positionsPerRow, 16);\n      const all")
    # server says the position is taken
    src = rep(src, "          if (keepForm && updated._v == null) resend.current = updated.id;\n", "          if (e instanceof ApiError && e.code === 'position_taken') { await reload(); setAppError(ERROR_TEXT.position_taken); return null; }   // another device was first\n          if (keepForm && updated._v == null) resend.current = updated.id;\n")
    src = rep(src, "        if (e instanceof ApiError && e.status === 409) {\n          await reload();", "        if (e instanceof ApiError && e.code === 'position_taken') { await reload(); setAppError(ERROR_TEXT.position_taken); }\n        else if (e instanceof ApiError && e.status === 409) {\n          await reload();")

    # ── messages ──
    src = rep(src, "        setSaving(n => n + 1);\n", "        setSaving(n => n + 1);\n        setAppError(m => typeof m === 'string' && m.indexOf('Settings are not saved yet') === 0 ? m : null);   // an old \"Not saved\" is about an earlier try\n")
    src = rep(src, "    const toastBox = {position:'fixed',bottom:'84px',left:'50%',transform:'translateX(-50%)',borderRadius", "    // Full width on a phone. On a form they sit at the top, so they never cover Save and Cancel.\n    const toastPlace = {position:'fixed',left:'16px',right:'16px',margin:'0 auto',width:'fit-content',maxWidth:'520px'};\n    const toastBox = {...toastPlace,bottom:'84px',borderRadius")
    src = rep(src, "alignItems:'center',maxWidth:'calc(100vw - 40px)',boxShadow:'0 4px 20px #00000080'};\n    function SavingNote", "alignItems:'center',boxShadow:'0 4px 20px #00000080'};\n    function SavingNote")
    src = rep(src, "        <div style={{position:'fixed',bottom:'80px',left:'50%',transform:'translateX(-50%)',\n", "        <div role=\"alert\" style={{...toastPlace,...(top?{top:'12px'}:{bottom:'84px'}),\n")
    src = rep(src, "    function ErrorToast({ message, onDismiss }) {", "    function ErrorToast({ message, onDismiss, top }) {")
    src = rep(src, "display:'flex',gap:'10px',alignItems:'center',maxWidth:'calc(100vw - 40px)',boxShadow:'0 4px 20px #00000080'}}>\n          <span", "display:'flex',gap:'10px',alignItems:'center',boxShadow:'0 4px 20px #00000080'}}>\n          <span")
    src = rep(src, "    function NoticeToast({ notice, onOpen, onDone }) {", "    function NoticeToast({ notice, onOpen, onDone, top }) {")
    src = rep(src, "return (<div role=\"status\" style={{...toastBox,background:'#14200E'", "return (<div role=\"status\" style={{...toastBox,...(top?{top:'12px',bottom:'auto'}:{}),background:'#14200E'")
    src = rep(src, "    function SavingNote() {", "    function SavingNote({ top }) {"); src = rep(src, "<div role=\"status\" style={{...toastBox,background:'#1C1208'", "<div role=\"status\" style={{...toastBox,...(top?{top:'12px',bottom:'auto'}:{}),background:'#1C1208'")
    src = rep(src, "<SavingNote/>", "<SavingNote top={view==='add'}/>"); src = rep(src, "<NoticeToast notice={notice} ", "<NoticeToast top={view==='add'} notice={notice} "); src = rep(src, "<ErrorToast message", "<ErrorToast top={view==='add'} message")
    # leave room below the last button of the scrolling pages, so a message never covers it
    src = rep(src, ".detail-panel { position: fixed; inset: 0; z-index: 200; width: 100%; border-left: none; overflow: auto; padding: 20px; }", ".detail-panel { position: fixed; inset: 0; z-index: 200; width: 100%; border-left: none; overflow: auto; padding: 20px 20px 150px; }")

    # ── questions ──
    src = rep(src, "    function Ask({ title, text, yes, danger, onYes, onNo, no='Cancel' }) {\n      return (<InlineBox title={title}>", "    function Ask({ title, text, yes, danger, onYes, onNo, no='Cancel' }) {\n      const box = useRef(null);\n      useEffect(() => { box.current?.scrollIntoView({ block:'nearest' }); }, []);   // never out of sight\n      return (<div ref={box} style={{scrollMargin:'16px'}}><InlineBox title={title}>")
    src = rep(src, "          <Btn onClick={onNo} style={askBtn}>{no}</Btn>\n        </div>\n      </InlineBox>);", "          <Btn onClick={onNo} style={askBtn}>{no}</Btn>\n        </div>\n      </InlineBox></div>);")
    src = rep(src, "<div role=\"dialog\" aria-modal=\"true\" style={{maxWidth:'340px',width:'100%'}}>", "<div role=\"dialog\" aria-modal=\"true\" aria-label=\"Leave without saving?\" ref={el=>{ if (el && !el.contains(document.activeElement)) el.querySelectorAll('button')[1]?.focus(); }} onKeyDown={e=>{ if (e.key!=='Tab') return; const b=[...e.currentTarget.querySelectorAll('button')], i=b.indexOf(document.activeElement); e.preventDefault(); b[(i+(e.shiftKey?-1:1)+b.length)%b.length].focus(); }} style={{maxWidth:'340px',width:'100%'}}>")

    # ── a drink you already have ──
    src = rep(src, "startTab, onDirty, occupiedPositions }) {", "startTab, onDirty, occupiedPositions, drinks, onAddTo }) {")
    src = rep(src, "      const [err, setErr] = useState('');\n      const taken = k => !!occupiedPositions?.has(k);\n      useEffect(() => { onDirty(", "      const [err, setErr] = useState('');\n      const [twin, setTwin] = useState(null);   // { drink, stock, data } while asking about a drink that already exists\n      const taken = k => !!occupiedPositions?.has(k);\n      useEffect(() => { setTwin(null); onDirty(")
    src = rep(src, "        busyNow.current = true; setBusy(true);\n        Promise.resolve(onSave(drinkData)).finally(", r"""        // A drink you already have gets the bottles added, and blanks filled in. It asks only when something you typed differs from what is saved.
        const twins = isEdit ? [] : drinks.filter(d => d.id !== drinkData.id && d.type === drinkData.type && plain(d.name).trim() === plain(drinkData.name).trim() && (d.year||null) === drinkData.year && (d.ageStatement||null) === drinkData.ageStatement
          && (!plain(d.producer).trim() || !plain(drinkData.producer).trim() || plain(d.producer).trim() === plain(drinkData.producer).trim())).map(d => ({ drink: d, ...compareDrink(d, drinkData) })).sort((x, y) => x.differs.length - y.differs.length);
        if (twins.length && !twins[0].differs.length) return send(drinkData, twins[0]);
        if (twins.length) { setTwin({ ...twins[0], data: drinkData }); return; }
        send(drinkData);
      }
      function send(data, to) {
        if (busyNow.current) return;
        busyNow.current = true; setBusy(true);
        Promise.resolve(to ? onAddTo(to.drink.id, data.stock, to.fill) : onSave(data)).finally(""")
    src = rep(src, "          {err && <div role=\"alert\" style={{...errText,marginTop:'18px'}}>{err}</div>}\n", r"""          {err && <div role="alert" style={{...errText,marginTop:'18px'}}>{err}</div>}
          {twin && <div style={{marginTop:'18px'}}><Ask title="You already have this drink" text={`${drinkTitle(twin.drink)} is already saved with a different ${twin.differs.join(' and ')}. ${twin.data.stock.length ? `If it is the same drink, the ${bottlesText(countOf(twin.data.stock))} will be added to it` : 'If it is the same drink, it will be opened'} and the ${twin.differs.join(' and ')} you typed here will not be kept.`}
            yes="Same drink" no="Save as a new drink" onYes={()=>send(twin.data, twin)} onNo={()=>{ const d = twin.data; setTwin(null); send(d); }}/></div>}
""")
    src = rep(src, "    // \"Look up details\": asks the Worker", r"""    // A drink being added, compared with a saved one: what differs (in words), and what can be filled in because the saved one has it blank.
    const drinkTitle = d => `${d.name}${d.year ? ` ${d.year}` : ''}`;
    const COMPARE = { producer:'producer', price:'price', wineColor:'colour', grape:'grape', region:'region', appellation:'appellation', whiskyStyle:'style', whiskyRegion:'region', abv:'ABV', caskType:'cask', mashBill:'mash bill', rating:'rating', review:'review', expertRating:'expert rating', expertSource:'expert source' };
    function compareDrink(saved, typed) {
      const differs = new Set(), fill = {}, blank = v => v == null || String(v).trim() === '';
      for (const [k, label] of Object.entries(COMPARE)) {
        if (blank(typed[k]) || typed[k] === EMPTY_FORM[k]) continue;   // nothing typed, or only the form's own starting value
        if (blank(saved[k])) fill[k] = typed[k]; else if (plain(saved[k]).trim() !== plain(typed[k]).trim()) differs.add(label);
      }
      const had = saved.tastingNotes || {}, notes = { ...had };
      for (const k of ['nose', 'palate', 'finish']) { const v = typed.tastingNotes?.[k]; if (blank(v)) continue; if (blank(had[k])) notes[k] = v; else if (plain(had[k]).trim() !== plain(v).trim()) differs.add('tasting notes'); }
      if (JSON.stringify(notes) !== JSON.stringify(had)) fill.tastingNotes = { nose:'', palate:'', finish:'', ...notes };
      if (!blank(typed.reviewDate) && blank(saved.reviewDate)) fill.reviewDate = typed.reviewDate;
      return { differs: [...differs], fill };
    }

    // "Look up details": asks the Worker""")
    src = rep(src, "occupiedPositions={occupiedPositions}/>}\n              {view==='settings'", "occupiedPositions={occupiedPositions} drinks={drinks} onAddTo={addToExisting}/>}\n              {view==='settings'")
    src = rep(src, "      // Updates the open drink page after a save, only if", r"""      async function addToExisting(id, entries, fill) {
        const no = formNo.current, n = countOf(entries);
        const saved = await changeDrink(id, drink => { const bad = entries.find(e => !positionFree(e)); if (bad) return sayTaken(bad); return n || Object.keys(fill).length ? { ...drink, ...fill, stock: entries.reduce(joinStock, drink.stock||[]) } : drink; });
        if (!saved) return;
        setNotice({ text: `You already had ${drinkTitle(saved)}.${n ? ` ${bottlesText(n)} added to it.` : ''}`, open: formNo.current !== no ? saved.id : null });
        if (formNo.current !== no) { showSaved(saved); return; }
        formNo.current++; formDirty.current = false; setAskLeave(null); setEditing(null); setView(isInCellar(saved) ? 'cellar' : 'tastings'); setSelected(saved);
      }
      // Updates the open drink page after a save, only if""")
    # ── saves (code audit) ──
    # a request that gets no answer gives up, so buttons never stay locked
    src = rep(src, "      let res;\n      try { res = await fetch(API_BASE + path, {", "      let res, data = null;\n      const stop = new AbortController(), timer = setTimeout(() => stop.abort(), path === '/lookup' ? 60000 : 25000);   // no answer: give up, so nothing stays locked\n      try { res = await fetch(API_BASE + path, { signal: stop.signal,")
    src = rep(src, "      catch { throw new ApiError(0, 'network', 'Could not reach the server. Check your connection.'); }\n      let data = null; try { data = await res.json(); } catch {}\n", "      catch { clearTimeout(timer); throw new ApiError(0, 'network', 'Could not reach the server. Check your connection.'); }\n      try { data = await res.json(); } catch { if (stop.signal.aborted) throw new ApiError(0, 'network', 'Could not reach the server. Check your connection.'); } finally { clearTimeout(timer); }\n")
    # one queue for everything; a location change that meets newer data runs again on it
    src = between(src, "      // Location and shelf changes. One at a time,", "      const locationsRef = useRef(DEFAULT_LOCATIONS);", """      // Location and shelf changes. One at a time, in the same queue as the bottle saves, always starting from the newest data.
      // Taking a place away moves its bottles FIRST; a rename saves the new name first. Every change can be run again on newer data and then only does
      // what is left (new names and places in the order are fixed on the first run, in `op`). So when something was changed elsewhere, or a reply was
      // lost, it reloads and runs again by itself. Returns true when everything is saved.
""")
    src = rep(src, "      function changeLocations(op) {\n        return enqueue(async () => {\n", "      const locationNo = useRef(0);\n      function changeLocations(op) {\n        const no = ++locationNo.current;\n        const run = async () => {\n")
    src = rep(src, "if (op.type === 'add-location') next = [...next.filter(l => !l.system), { id:uid(), name:op.name,", "if (op.type === 'add-location') { op.newId = op.newId || uid(); if (!next.some(l => l.id === op.newId)) next = [...next.filter(l => !l.system), { id:op.newId, name:op.name,")
    src = rep(src, "slots:['Shelf 1'], positionsPerRow:null }, ...next.filter(l => l.system)];\n          if (op.type === 'rename-location')", "slots:['Shelf 1'], positionsPerRow:null }, ...next.filter(l => l.system)]; }\n          if (op.type === 'rename-location')")
    src = rep(src, "next = edit(l => { let n = l.slots.length + 1; while (l.slots.includes(`Shelf ${n}`)) n++; return { slots: [...l.slots, `Shelf ${n}`] }; });", "next = edit(l => { if (!op.name) { let n = l.slots.length + 1; while (l.slots.includes(`Shelf ${n}`)) n++; op.name = `Shelf ${n}`; } return { slots: l.slots.includes(op.name) ? l.slots : [...l.slots, op.name] }; });")
    src = rep(src, "next = edit(l => { const s = [...l.slots], i = s.indexOf(op.shelf), j = i + op.by; if (i >= 0 && j >= 0 && j < s.length) [s[i], s[j]] = [s[j], s[i]]; return { slots: s }; });", "next = edit(l => { const i = l.slots.indexOf(op.shelf); if (op.to === undefined) op.to = Math.max(0, Math.min(l.slots.length - 1, i + op.by)); if (i < 0) return {}; const s = l.slots.filter(x => x !== op.shelf); s.splice(op.to, 0, op.shelf); return { slots: s }; });")
    src = rep(src, "stock = s => here(s) && s.sublocation === op.from ? { ...s, sublocation: op.to } : s; bottlesFirst = false; }", """bottlesFirst = false;
            // A position on the new shelf name can only be taken if a rename stopped half way earlier: that bottle goes to Unassigned instead of doubling up.
            const full = new Set(drinksRef.current.flatMap(inStockEntries).filter(s => here(s) && s.sublocation === op.to && s.position != null).map(s => s.position));
            stock = s => !(here(s) && s.sublocation === op.from) ? s : live(s) && full.has(s.position) ? un(s) : { ...s, sublocation: op.to }; }""")
    src = rep(src, "            await settingsChain.current;\n            settingsVer.current = await store.saveSettings({ locations", "            settingsVer.current = await store.saveSettings({ locations")
    src = rep(src, "          try { if (bottlesFirst) { await saveBottles(); await saveList(); } else { await saveList(); await saveBottles(); } return true; }\n          catch (e) {\n            if (e instanceof ApiError && e.status === 409) await fail(e);\n            else setAppError({ text: 'That change was not fully saved. Check your connection.', retry: () => changeLocations(op) });\n            return false;\n          }\n        });\n", """          if (bottlesFirst) { await saveBottles(); await saveList(); } else { await saveList(); await saveBottles(); }
        };
        return enqueue(async () => {
          for (let tries = 0; ; tries++) {
            try { await run(); return true; }
            catch (e) {
              if (e instanceof ApiError && e.status === 409 && tries < 3 && await reload()) continue;
              if (e instanceof ApiError && e.status === 409) await fail(e);
              // Try again is offered only while this is the latest location change, so it can never undo a newer one.
              else setAppError(locationNo.current === no ? { text: 'That change was not fully saved. Check your connection.', retry: () => changeLocations(op) } : 'An earlier change to your locations was not fully saved. Please check them.');
              return false;
            }
          }
        });
""")
    src = rep(src, "        try { applyCellar(await store.load()); setSelected(s => s ? drinksRef.current.find(d => d.id === s.id) || null : null); }\n        catch (e) { setAppError(", "        try { applyCellar(await store.load()); setSelected(s => s ? drinksRef.current.find(d => d.id === s.id) || null : null); return true; }\n        catch (e) { setAppError(")
    # rating labels: same queue, but a wait between tries holds nothing up
    src = rep(src, "      const settingsChain = useRef(Promise.resolve());\n", "")
    src = between(src, "      // Settings saves go through one queue", "      function updateScale(ns) {", """      // Rating labels are saved in the same queue as everything else, so each save uses the version the last one returned. A network error or a 5xx is
      // tried again after 5, 15 and 60 seconds (say it is not saved yet). The waiting is outside the queue: it holds up nothing else.
      const scaleNo = useRef(0);
      async function saveScale(ns, opts) {
        const no = ++scaleNo.current, waits = [5000, 15000, 60000];
        const once = () => { if (scaleNo.current !== no) return null; return store.saveSettings({ scale: ns }, settingsVer.current, opts).then(v => { settingsVer.current = v; setScale(s => pendingScale.current ? s : ns); }); };
        for (let attempt = 0, conflicts = 0; ;) {
          try {
            const run = saveChain.current.then(once, once); saveChain.current = run.catch(() => {}); await run;
            if (scaleNo.current === no) setAppError(m => (typeof m === 'string' && m.indexOf('Settings are not saved yet') === 0 ? null : m));
            return;
          } catch (e) {
            if (scaleNo.current !== no) return;   // a newer edit takes over
            if (e instanceof ApiError && e.status === 409 && conflicts++ < 2 && await reload()) continue;   // changed elsewhere, or a lost reply: this edit is the newest
            const retryable = e instanceof ApiError && (e.status === 0 || e.status >= 500);
            if (!retryable || (opts && opts.keepalive)) { await fail(e, 'Failed to save settings. Check your connection.'); return; }
            if (attempt >= waits.length) { setAppError('Settings were not saved. Check your connection and make the change again.'); return; }
            setAppError('Settings are not saved yet. Trying again...');
            await new Promise(r => setTimeout(r, waits[attempt++]));
          }
        }
      }
""")
    src = rep(src, "pendingScale.current = null; saveSettings({ scale: ns }); }, 700)", "pendingScale.current = null; saveScale(ns); }, 700)")
    src = rep(src, "clearTimeout(scaleTimer.current); saveSettings({ scale: ns }, { keepalive: true }); }", "clearTimeout(scaleTimer.current); saveScale(ns, { keepalive: true }); }")
    src = rep(src, "      function updateChip(i, field, val) {\n", "      function updateChip(i, field, val) {\n        if (field === 'v') val = String(val).replace(/\\D/g, '') && String(Math.min(100, +String(val).replace(/\\D/g, '')));   // scores go from 0 to 100\n")
    # a new drink is checked against the newest positions at the moment of saving, like every other bottle action
    src = rep(src, "return persistNow(isEdit && cur ? { ...drink, stock: cur.stock } : drink, true); });\n        if (!saved) return;\n", """
          const bad = !isEdit && drink.stock.find(e => e.position != null && drinksRef.current.some(d => d.id !== drink.id && inStockEntries(d).some(s => s.location === e.location && s.sublocation === e.sublocation && s.position === e.position)));
          if (bad) return sayTaken(bad);
          return persistNow(isEdit && cur ? { ...drink, stock: cur.stock } : drink, true); });
        if (!saved) return;
""")
    # a form that was left does not take over the screen when its save arrives
    src = rep(src, "        formDirty.current = false;\n        if (isEdit) { setSelected(", "        formDirty.current = false; setAskLeave(null);\n        if (isEdit) { setSelected(")
    src = rep(src, "      function closeForm()  { setEditing(null); setView(backView); }", "      function closeForm()  { formNo.current++; formDirty.current = false; setEditing(null); setView(backView); }")
    src = rep(src, "      function navTo(v)     { leaveForm(() => { setView(v);", "      function navTo(v)     { leaveForm(() => { formNo.current++; formDirty.current = false; setView(v);")
    # the form
    src = rep(src, "      const taken = k => !!occupiedPositions?.has(k);\n      useEffect(() => { setTwin(null);", """      // After a lost reply this form's own drink may already be in the cellar: its positions are not taken.
      const own = drinks.find(d => d.id === ids.current.drink), ownKeys = new Set(own ? inStockEntries(own).map(s => `${s.location}:${s.sublocation}:${s.position}`) : []);
      const taken = k => !!occupiedPositions?.has(k) && !ownKeys.has(k);
      useEffect(() => { setTwin(null);""")
    src = rep(src, "        if (!num(form.year, 1800, 2100, true)) return stop(", "        const wine = form.type === 'wine';   // the other type's boxes are not on the screen, so they are neither checked nor saved\n        if (wine && !num(form.year, 1800, 2100, true)) return stop(")
    src = rep(src, "        if (!num(form.price, 0, 10000000)) return stop('Price must be 0 or more.', 'details');\n        if (!num(form.ageStatement", "        if (!num(form.price, 0, 1000000)) return stop('Price must be from 0 to 1,000,000.', 'details');\n        if (!wine && !num(form.ageStatement")
    src = rep(src, "        if (!num(form.abv, 0, 100)) return stop(", "        if (!wine && !num(form.abv, 0, 100)) return stop(")
    src = rep(src, "year:form.year?+form.year:null, isNV:!!form.isNV, price:form.price?+form.price:null,", "year:wine&&form.year?+form.year:null, isNV:wine&&!!form.isNV, price:form.price===''||form.price==null?null:+form.price,")
    src = rep(src, "ageStatement:form.ageStatement?+form.ageStatement:null, isNAS:!!form.isNAS,\n          abv:form.abv?+form.abv:null,", "ageStatement:!wine&&form.ageStatement?+form.ageStatement:null, isNAS:!wine&&!!form.isNAS,\n          abv:!wine&&form.abv?+form.abv:null,")
    src = rep(src, "                <span style={{fontSize:'12px',color:'#A18A75'}}>{form.addToStock?", "                <span onClick={()=>set('addToStock',!form.addToStock)} style={{fontSize:'12px',color:'#A18A75',padding:'12px 0',cursor:'pointer'}}>{form.addToStock?")

    # ── locations ──
    src = between(src, "    function LocationEditor({ loc, others, entries, onChange }) {", "    // ─── Add / Edit Drink ─", EDITOR.replace("      const inStock = () => drinksIn(loc.id);\n      const drinksIn = () => entries;\n", ""))
    src = rep(src, "function ManageLocationsView({ onClose, drinks, onChange }) {", "function ManageLocationsView({ onClose, drinks, onChange, whenIdle, latest }) {")
    src = rep(src, "entries={inStock.filter(s=>s.location===loc.id)} onChange={onChange}/>", "entries={inStock.filter(s=>s.location===loc.id)} onChange={onChange} whenIdle={whenIdle} latest={latest}/>")
    src = rep(src, "padding:'16px 18px 60px'}}><LockWhileSaving>\n", "padding:'16px 18px 150px'}}>\n"); src = rep(src, "        </LockWhileSaving></div>\n      </div>);\n    }\n\n    function LocationEditor", "        </div>\n      </div>);\n    }\n\n    function LocationEditor")
    src = rep(src, "drinks={drinks} onChange={changeLocations}/>", "drinks={drinks} onChange={changeLocations} whenIdle={()=>saveChain.current} latest={id=>{ const l=locationsRef.current.find(x=>x.id===id); return l && { ...l, count:s=>countOf(drinksRef.current.flatMap(inStockEntries).filter(e=>e.location===id&&e.sublocation===s)) }; }}/>")

    # ── drink page ──
    src = rep(src, "        {!askRating && <div style={{margin:'-4px 0 18px'}}>", "        {<div style={{margin:'-4px 0 18px'}}>")
    ask = src[src.index("        {askRating && finished.length > 0 && drink.rating == null && <InlineBox"):]; ask = ask[:ask.index("</InlineBox>}\n") + len("</InlineBox>}\n")]
    src = rep(src, ask, "")
    src = rep(src, "        {/* Rating */}\n", "        {askRating && <div style={{marginBottom:'18px'}}><Ask title=\"How was it?\" text={drink.rating!=null ? `You rated it ${drink.rating}.` : 'You have not rated this drink yet.'} yes={drink.rating!=null ? 'Edit rating and notes' : 'Add rating'} no=\"Not now\" onYes={()=>{setAskRating(false);onEdit(drink,'review');}} onNo={()=>setAskRating(false)}/></div>}\n        {/* Rating */}\n")
    # keyboard: focus goes into the opened drink, and back to where it was
    src = rep(src, "      return (<div className=\"detail-panel\">\n", "      const panel = useRef(null);\n      useEffect(() => { const was = document.activeElement; panel.current?.focus({ preventScroll:true }); return () => { if (was && was.isConnected && was !== document.body) was.focus({ preventScroll:true }); }; }, []);\n      return (<div className=\"detail-panel\" ref={panel} tabIndex={-1} style={{outline:'none'}}>\n")
    src = rep(src, "'Removed location'", "'Deleted location'")

    # ── the download says which cellar it came from and which layout it has, so a later import can recognise it ──
    src = rep(src, "        const data = { app: 'My Cellar', exportedAt: new Date().toISOString(),\n", "        const data = { app: 'My Cellar', format: 1, cellar: user.id, exportedAt: new Date().toISOString(),\n")
    # ── search, labels ──
    src = rep(src, ": d.ageStatement]), ...places].join(' '));", ": d.ageStatement]), ...places, d.review, d.tastingNotes?.nose, d.tastingNotes?.palate, d.tastingNotes?.finish].join(' '));")
    src = rep(src, "placeholder=\"e.g. 2019\"", "aria-label=\"Vintage\" placeholder=\"e.g. 2019\""); src = rep(src, "placeholder=\"Label\"", "placeholder=\"Label\" aria-label=\"Label\"")
    src = rep(src, "padding:'7px 12px',borderRadius:'20px',fontSize:'12px',whiteSpace:'nowrap'", "padding:'7px 12px',minHeight:'40px',borderRadius:'20px',fontSize:'12px',whiteSpace:'nowrap'", 2)
    src = rep(src, "One position holds one bottle. On ordinary shelves,", "One position holds one bottle, so you tap a position for each. On ordinary shelves,")
    for old in ('StockEntryRow', 'siblings', 'picked={', 'max={99}'): assert old not in src, old
    return src
