"""Finished bottles and navigation, page-only (2026-12-29). Applied by build-web.py after danger_patch.py. Agreed after a UX review.
 1. The Tastings tab is now "All drinks": every saved drink, labelled "2 in cellar", "1 finished" or "No bottles". "Finished" filters on that.
 2. Cellar search also lists matching drinks with no bottles, under "Not in your cellar".
 3. Drink page: finished bottles show date, quantity and place, newest first, each with Put back.
 4. Delete (drink) and Remove (bottles) ask first, in a different place from the button, so a double tap cannot confirm. Remove asks how many.
 5. Edit, Save, Cancel and Back return to the screen the person came from; the phone's Back button closes the open screen, not the app.
 6. After finishing an unrated drink the page offers Add rating, which opens the form on Tasting & Review."""
import re

def rep(src, old, new, n=1):
    assert src.count(old) == n, (src.count(old), old[:90])
    return src.replace(old, new)

def between(src, start, end, new):
    assert src.count(start) == 1, (src.count(start), start[:80])
    a = src.index(start); b = src.index(end, a)
    return src[:a] + new + src[b:]

HELPERS = r"""    const bottlesText = n => `${n} ${n === 1 ? 'bottle' : 'bottles'}`;
    const finishedEntries = d => (d.stock || []).filter(s => s.status === 'finished').sort((a, b) => (b.dateFinished || '').localeCompare(a.dateFinished || ''));
    const countOf = list => list.reduce((s, e) => s + e.quantity, 0);
    const matchesQuery = (d, query) => { const q = query.trim().toLowerCase(); return !q || [d.name,d.producer,d.region,d.whiskyRegion,d.grape,d.appellation,d.wineColor,d.whiskyStyle,d.year?.toString(),d.ageStatement?.toString()].some(s=>s?.toLowerCase().includes(q)); };
    // '2026-12-29' -> '29 Dec 2026' (no Date object, so no time-zone shift)
    const niceDate = s => { const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(s || ''); return m ? `${+m[3]} ${['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][+m[2]-1]} ${m[1]}` : (s || 'No date'); };
    // Where a finished bottle goes when it is put back: its old place, or Unassigned if that place is gone or its position is taken.
    function putBackPlace(entry, locations, isTaken) {
      const loc = locations.find(l => l.id === entry.location);
      const ok = loc && (!loc.slots?.length || loc.slots.includes(entry.sublocation))
        && (entry.position == null || (entry.position <= (loc.positionsPerRow || 0) && !isTaken(`${entry.location}:${entry.sublocation}:${entry.position}`)));
      return ok ? { location: entry.location, sublocation: entry.sublocation, position: entry.position } : { location: 'unassigned', sublocation: 'Needs Reassignment', position: null };
    }
"""

PICKER = r"""    function QtyPicker({ value, max, onChange }) {
      const b = {width:'44px',height:'44px',borderRadius:'6px',background:'#160E08',border:'1px solid #2A1E16',color:'#C0A890',fontSize:'18px',lineHeight:1};
      return (<div style={{display:'flex',alignItems:'center',gap:'10px'}}>
        <span style={{fontSize:'12px',color:'#A3886E'}}>How many?</span>
        <button aria-label="Fewer" onClick={()=>onChange(Math.max(1,value-1))} style={b}>-</button>
        <span style={{fontFamily:"'Playfair Display', serif",fontSize:'18px',color:'#C8922A',minWidth:'20px',textAlign:'center'}}>{value}</span>
        <button aria-label="More" onClick={()=>onChange(Math.min(max,value+1))} style={b}>+</button>
        <span style={{fontSize:'11px',color:'#9A836C'}}>of {max}</span>
      </div>);
    }
    const askBtn = {fontSize:'12px',padding:'10px 16px',minHeight:'44px'};
    const askText = {fontSize:'12px',color:'#C0A890',lineHeight:'1.5'};

    // One finished entry on the drink page.
    function FinishedRow({ entry, onPutBack, occupiedPositions }) {
      const [ask, setAsk] = useState(false);
      const locName = useLocName(), locations = useLocations();
      const place = locName(entry.location) + (entry.sublocation ? `, ${entry.sublocation}` : '');
      const to = putBackPlace(entry, locations, k => occupiedPositions?.has(k));
      const same = to.location === entry.location;
      if (ask) return <InlineBox title="Put back in your cellar">
        <div style={askText}>{same ? `Put ${bottlesText(entry.quantity)} back in ${place}?` : `Put ${bottlesText(entry.quantity)} back? The old place is gone or taken, so ${entry.quantity===1?'it':'they'} will go to Unassigned.`} {entry.quantity===1?'It':'They'} will no longer be listed as finished.</div>
        <div style={{display:'flex',gap:'8px'}}>
          <Btn onClick={()=>{setAsk(false);onPutBack(entry.id);}} variant="primary" style={askBtn}>Put back</Btn>
          <Btn onClick={()=>setAsk(false)} style={askBtn}>Cancel</Btn>
        </div>
      </InlineBox>;
      return (<div style={{display:'flex',alignItems:'center',justifyContent:'space-between',gap:'10px',marginBottom:'6px'}}>
        <div style={{minWidth:0}}>
          <div style={{fontSize:'12px',color:'#C0A890'}}>{niceDate(entry.dateFinished)} · {bottlesText(entry.quantity)}</div>
          <div style={{fontSize:'11px',color:'#9A836C',marginTop:'1px'}}>{place}</div>
        </div>
        <Btn onClick={()=>setAsk(true)} style={{fontSize:'11px',padding:'8px 12px',minHeight:'40px',flexShrink:0,color:'#B09070'}}>Put back</Btn>
      </div>);
    }

"""

OTHERS = r"""            {others.length > 0 && (<div style={{marginTop:sorted.length?'22px':'0'}}>
              <div style={{fontSize:'10px',color:'#A88C71',textTransform:'uppercase',letterSpacing:'.1em',fontWeight:'600',marginBottom:'9px'}}>Not in your cellar</div>
              {others.map(d => (
                <button key={d.id} onClick={()=>onSelect(d)} style={{width:'100%',display:'flex',alignItems:'center',gap:'12px',textAlign:'left',background:selected?.id===d.id?'#1C1308':'#110B09',border:`1px solid ${selected?.id===d.id?'#C8922A':'#1C1208'}`,borderRadius:'8px',padding:'10px 12px',marginBottom:'7px',cursor:'pointer'}}>
                  <Bottle drink={d} size={30}/>
                  <span style={{flex:1,minWidth:0}}>
                    <span style={{display:'block',fontFamily:"'Playfair Display', serif",fontSize:'13px',fontWeight:'600',color:'#E8DCC8'}}>{d.name}{d.year?` ${d.year}`:''}</span>
                    {d.producer && <span style={{display:'block',fontSize:'11px',color:'#A3886E',marginTop:'2px'}}>{d.producer}</span>}
                  </span>
                  <span style={{fontSize:'11px',color:'#A3886E',flexShrink:0}}>{finishedEntries(d).length ? `${countOf(finishedEntries(d))} finished` : 'No bottles'}</span>
                </button>
              ))}
            </div>)}
"""

NAV = r"""      // Where Edit and Add were opened from. That screen stays mounted (hidden) behind the form, so its filters and scroll position are kept.
      const [backView, setBackView] = useState('cellar');
      const [editTab,  setEditTab]  = useState('details');
      const openForm = () => setBackView(b => view === 'add' ? b : ['cellar','map','tastings'].includes(view) ? view : 'cellar');
      function closeForm()  { setEditing(null); setView(backView); }
      function navTo(v)     { setView(v); setSelected(null); setEditing(null); }
      function startAdd()   { openForm(); setEditing(null); setView('add'); setSelected(null); }
      function startEdit(d, tab) { openForm(); setEditTab(tab || 'details'); setEditing(d); setView('add'); }
      const baseView = view === 'add' ? backView : view;

      // The phone's Back button closes the top screen (form, drink, tab) instead of leaving the app. The browser gets one history entry per
      // open screen; closing a screen with a button removes its entry again, so Back never needs an extra press.
      const depth = (baseView !== 'cellar' ? 1 : 0) + (view === 'locations' ? 1 : 0) + (selected ? 1 : 0) + (view === 'add' ? 1 : 0);
      const hist = useRef(null);
      if (!hist.current) hist.current = { at: (window.history.state && window.history.state.cellarDepth) || 0, waiting: 0 };
      const [histTick, setHistTick] = useState(0);
      const closeTop = useRef(() => {});
      closeTop.current = () => { if (view === 'add') closeForm(); else if (selected) setSelected(null); else if (view === 'locations') setView('map'); else navTo('cellar'); };
      useEffect(() => {
        const h = hist.current;
        const onPop = e => {
          const to = (e.state && e.state.cellarDepth) || 0, was = h.at;
          h.at = to;
          if (h.waiting) { clearTimeout(h.waiting); h.waiting = 0; }
          else if (to < was) closeTop.current();
          setHistTick(t => t + 1);
        };
        window.addEventListener('popstate', onPop);
        return () => { window.removeEventListener('popstate', onPop); clearTimeout(h.waiting); };
      }, []);
      useEffect(() => {
        const h = hist.current;
        if (h.waiting) return;
        while (h.at < depth) { h.at++; window.history.pushState({ cellarDepth: h.at }, ''); }
        if (h.at > depth) {
          h.waiting = setTimeout(() => { h.waiting = 0; h.at = depth; setHistTick(t => t + 1); }, 1000);   // only if the browser never answers
          window.history.go(depth - h.at);
        }
      }, [depth, histTick]);
"""

def apply(src):
    # ── helpers ──
    a = src.index("    const hasTasted  = d =>"); b = src.index("\n", a) + 1
    src = src[:a] + HELPERS + src[b:]
    src = rep(src, "    // ─── Stock Entry Row ───", PICKER + "    // ─── Stock Entry Row ───")

    # ── bottles in the cellar: Move / Mark finished / Remove ──
    src = rep(src, "useState(null); // null | 'finish' | 'move'", "useState(null); // null | 'finish' | 'move' | 'remove'")
    src = between(src, "      if (mode === 'finish') return <InlineBox title=\"Mark as finished\">", "      if (mode === 'move') return", r"""      if (mode === 'finish') return <InlineBox title="Mark as finished">
        {entry.quantity > 1 && <QtyPicker value={actionQty} max={entry.quantity} onChange={setActionQty}/>}
        <div style={{display:'flex',gap:'8px'}}>
          <Btn onClick={confirmFinish} variant="primary" style={askBtn}>Mark {entry.quantity > 1 ? `${actionQty} ` : ''}finished</Btn>
          <Btn onClick={()=>setMode(null)} style={askBtn}>Cancel</Btn>
        </div>
      </InlineBox>;

      if (mode === 'remove') return <InlineBox title="Remove from your cellar">
        <div style={askText}>{actionQty===1?'It':'They'} won't be marked as finished. The drink, rating and notes stay.</div>
        {entry.quantity > 1 && <QtyPicker value={actionQty} max={entry.quantity} onChange={setActionQty}/>}
        <div style={{display:'flex',gap:'8px'}}>
          <Btn onClick={()=>{setMode(null);onRemove(drinkId,entry.id,actionQty);}} variant="danger" style={askBtn}>Remove {bottlesText(actionQty)}</Btn>
          <Btn onClick={()=>setMode(null)} style={askBtn}>Cancel</Btn>
        </div>
      </InlineBox>;

""")
    src = rep(src, "marginBottom:'7px',display:'flex',alignItems:'flex-start',gap:'8px',border:isStale?", "marginBottom:'7px',border:isStale?")
    src = between(src, "          <div style={{display:'flex',gap:'4px',flexShrink:0}}>\n            <Btn onClick={()=>openMode('move')}", "        </div>\n      );\n    }", r"""          <div style={{display:'flex',gap:'8px',marginTop:'10px',flexWrap:'wrap'}}>
            {[['move','Move'],['finish','Mark finished'],['remove','Remove']].map(([m,l])=>(
              <Btn key={m} onClick={()=>openMode(m)} style={{flex:'1 1 auto',fontSize:'11px',padding:'8px 9px',minHeight:'44px',border:'1px solid #4A3020',color:m==='move'&&isStale?'#C8922A':'#B09070',whiteSpace:'nowrap'}}>{l}</Btn>
            ))}
          </div>
""")

    # ── drink page ──
    src = rep(src, "onMoveStock, onClose, occupiedPositions }) {\n      const [confirmDel, setConfirmDel] = useState(false);", "onMoveStock, onPutBack, onClose, occupiedPositions }) {\n      const [confirmDel, setConfirmDel] = useState(false);\n      const [askRating, setAskRating] = useState(false);   // just marked a bottle finished: offer to rate it")
    src = rep(src, "      const finished = (drink.stock||[]).filter(s=>s.status==='finished');\n", "      const finished = finishedEntries(drink);\n")
    src = rep(src, "{confirmDel ? <Btn onClick={()=>onDelete(drink.id)} variant=\"danger\">Confirm</Btn> : <Btn onClick={()=>setConfirmDel(true)}>Delete</Btn>}\n          </div>\n        </div>\n",
      r"""<Btn onClick={()=>setConfirmDel(true)}>Delete</Btn>
          </div>
        </div>
        {confirmDel && <div style={{marginBottom:'18px'}}><InlineBox title="Delete this drink?">
          <div style={askText}>This deletes {drink.name}, with its bottles, rating, notes and finished list. It cannot be undone.</div>
          <div style={{display:'flex',gap:'8px'}}>
            <Btn onClick={()=>{setConfirmDel(false);onDelete(drink.id);}} variant="danger" style={askBtn}>Delete drink</Btn>
            <Btn onClick={()=>setConfirmDel(false)} style={askBtn}>Cancel</Btn>
          </div>
        </InlineBox></div>}
""")
    src = rep(src, "                onFinish={onFinishStock} onRemove", "                onFinish={(...a)=>{setAskRating(true);onFinishStock(...a);}} onRemove")
    src = rep(src, "        {inStock.length === 0 && !addingStock && (\n          <div style={{marginBottom:'16px'}}>", r"""        {askRating && finished.length > 0 && drink.rating == null && <InlineBox title="How was it?">
          <div style={{display:'flex',gap:'8px'}}>
            <Btn onClick={()=>{setAskRating(false);onEdit(drink,'review');}} variant="primary" style={askBtn}>Add rating</Btn>
            <Btn onClick={()=>setAskRating(false)} style={askBtn}>Not now</Btn>
          </div>
        </InlineBox>}
        {inStock.length === 0 && !addingStock && (
          <div style={{marginBottom:'16px'}}>
            <div style={{fontSize:'12px',color:'#A3886E',marginBottom:'8px'}}>No bottles in your cellar</div>""")
    src = between(src, "          <DSection title=\"Finished\">", "        {/* Wine / Whiskey details */}", r"""          <DSection title={`Finished · ${bottlesText(countOf(finished))}`}>
            {finished.map(e => <FinishedRow key={e.id} entry={e} onPutBack={id=>onPutBack(drink.id,id)} occupiedPositions={occupiedPositions}/>)}
          </DSection>
        )}

""")
    # a new page per drink: an open question never carries over to another drink
    src = rep(src, "{selected && <DrinkDetail drink={selected} onEdit={onEdit}", "{selected && <DrinkDetail key={selected.id} drink={selected} onPutBack={onPutBack} onEdit={onEdit}", 2)
    src = rep(src, "onRemoveStock, onMoveStock, occupiedPositions, selected, onSelect", "onRemoveStock, onMoveStock, onPutBack, occupiedPositions, selected, onSelect", 2)

    # ── Cellar search ──
    m = re.compile(r"        if \(query\) \{ const q=query\.toLowerCase\(\); return [^\n]*\n        return true;\n")
    src, n = m.subn("        return matchesQuery(d, query);\n", src); assert n == 2, n
    src = rep(src, "      const sorted = sortDrinks(filtered, sortBy, sortDir, locations, ratingMode);\n", "      const sorted = sortDrinks(filtered, sortBy, sortDir, locations, ratingMode);\n      // A search also finds drinks with no bottles left, listed separately below.\n      const others = query.trim() ? drinks.filter(d => !isInCellar(d) && (typeFilter === 'all' || d.type === typeFilter) && matchesQuery(d, query)).sort((a, b) => a.name.localeCompare(b.name)) : [];\n")
    src = between(src, "            {sorted.length === 0 ? (\n              <div style={{textAlign:'center',padding:'80px 20px'", "              <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fill, minmax(145px, 1fr))'", r"""            {sorted.length === 0 ? (others.length > 0 ? null :
              <div style={{textAlign:'center',padding:'80px 20px',color:'#94816A'}}>
                <div style={{fontFamily:"'Playfair Display', serif",fontSize:'18px',color:'#9E8768',marginBottom:'6px'}}>{!drinks.length?'Your cellar is empty':query.trim()||cellarDrinks.length?'No drinks match':'No bottles in your cellar'}</div>
                <div style={{fontSize:'12px'}}>{!drinks.length?'Add your first bottle to begin':query.trim()||cellarDrinks.length?'Try adjusting your search or filter':`Your ${drinks.length} saved ${drinks.length===1?'drink is':'drinks are'} under All drinks`}</div>
              </div>
            ) : (
""")
    src = rep(src, "onClick={()=>onSelect(selected?.id===d.id?null:d)} ratingMode={ratingMode}/>)}\n              </div>\n            )}\n", "onClick={()=>onSelect(selected?.id===d.id?null:d)} ratingMode={ratingMode}/>)}\n              </div>\n            )}\n" + OTHERS)
    src = rep(src, "{drinkCount} {drinkCount===1?'drink':'drinks'}</div>", "{drinkCount} {drinkCount===1?'drink':'drinks'} in cellar</div>")

    # ── All drinks (was Tastings; the internal view name is unchanged) ──
    src = rep(src, "label:'Tastings',  icon", "label:'All drinks', icon"); src = rep(src, "label:'Tastings',    icon", "label:'All drinks',  icon")
    src = rep(src, "    // ─── Tastings View ─", "    // ─── All drinks (every saved drink; called 'tastings' in the code) ─")
    src = rep(src, "function TastingsView({ drinks, onEdit, onSelect }) {", "function TastingsView({ drinks, onEdit, onDelete, onAddStock, onFinishStock, onRemoveStock, onMoveStock, onPutBack, occupiedPositions, selected, onSelect }) {")
    src = rep(src, "      // Show drinks that have been tasted in some way\n      const tasted = drinks.filter(hasTasted);\n      const filtered = tasted.filter(d => {", "      const filtered = drinks.filter(d => {")
    src = rep(src, "if (stockFilter === 'finished'  && isInCellar(d))  return false;", "if (stockFilter === 'finished'  && !finishedEntries(d).length) return false;")
    src = rep(src, "[['all','All tastings'],['in-stock','Still in cellar'],['finished','Finished']]", "[['all','All drinks'],['in-stock','In cellar'],['finished','Finished']]")
    src = rep(src, "{tasted.length===0?'No tastings yet':'Nothing matches'}", "{!drinks.length?'No drinks yet':nothingFinished?'Nothing finished yet':'Nothing matches'}")
    src = rep(src, "{tasted.length===0?'Rate a drink or mark one as finished to see it here':'Try adjusting your filters'}", "{!drinks.length?'Add a drink to start':nothingFinished?'Open a drink and tap Mark finished when you drink a bottle':'Try adjusting your search or filter'}")
    src = rep(src, "      const sorted = sortDrinks(filtered, sortBy, sortDir, locations, 'personal');\n", "      const sorted = sortDrinks(filtered, sortBy, sortDir, locations, 'personal');\n      const nothingFinished = stockFilter === 'finished' && !drinks.some(d => finishedEntries(d).length);\n      const ranked = sortBy === 'rating' && sortDir === 'desc';   // a rank number only means something from best to worst\n")
    src = rep(src, "new Map(sorted.filter(x=>x.rating!=null)", "new Map((ranked?sorted:[]).filter(x=>x.rating!=null)")
    a = src.index("onEdit={onEdit} onSelect={onSelect}/>);})()}"); e = "          </div>\n        </div>\n      </div>);\n"; b = src.index(e, a)
    src = src[:b] + "          </div>\n        </div>\n        {selected && <DrinkDetail key={selected.id} drink={selected} onPutBack={onPutBack} onEdit={onEdit} onDelete={onDelete} onAddStock={onAddStock} onFinishStock={onFinishStock} onRemoveStock={onRemoveStock} onMoveStock={onMoveStock} onClose={()=>onSelect(null)} occupiedPositions={occupiedPositions}/>}\n      </div>);\n" + src[b+len(e):]
    src = rep(src, "      const top3 = rank && rank <= 3;\n", "      const top3 = rank && rank <= 3;\n      const finished = finishedEntries(drink);\n")
    src = between(src, "              {total > 0 ? (\n                <span style={{fontSize:'10px',color:'#8DAB60'", "            </div>\n          </div>\n          {drink.rating != null ? (", r"""              {total > 0 && <span style={{fontSize:'10px',color:'#8DAB60',background:'#2A3A1A',borderRadius:'4px',padding:'1px 6px'}}>{total} in cellar</span>}
              {finished.length > 0 && <span style={{fontSize:'10px',color:'#A99070',background:'#2A1E16',borderRadius:'4px',padding:'1px 6px'}}>{countOf(finished)} finished</span>}
              {total === 0 && finished.length === 0 && <span style={{fontSize:'10px',color:'#A3886E'}}>No bottles</span>}
""")
    src = rep(src, "          <div style={{display:'flex',gap:'8px'}}>\n            <Btn onClick={e=>{e.stopPropagation();onEdit(drink);}}>Edit / Rate</Btn>\n            <Btn onClick={e=>{e.stopPropagation();onSelect(drink);}}>View Detail</Btn>", r"""          {finished.length > 0 && (
            <div style={{marginBottom:'10px'}}>
              <div style={{fontSize:'9px',color:'#94816A',textTransform:'uppercase',letterSpacing:'.08em',marginBottom:'5px'}}>Finished</div>
              {finished.map(e=>(<div key={e.id} style={{fontSize:'11px',color:'#9C856E',marginBottom:'3px'}}>{niceDate(e.dateFinished)} · {bottlesText(e.quantity)}</div>))}
            </div>
          )}
          <div style={{display:'flex',gap:'8px',paddingTop:'8px'}}>
            <Btn onClick={e=>{e.stopPropagation();onSelect(drink);}} style={askBtn}>Open</Btn>
            <Btn onClick={e=>{e.stopPropagation();onEdit(drink,'review');}} style={askBtn}>{drink.rating!=null?'Edit rating':'Add rating'}</Btn>""")

    # ── Add/Edit form ──
    src = rep(src, "function AddEditView({ drink, onSave, onCancel }) {", "function AddEditView({ drink, onSave, onCancel, startTab }) {")
    src = rep(src, "      const [tab, setTab] = useState('details');\n\n      function set(key, val)", "      const [tab, setTab] = useState(startTab || 'details');\n\n      function set(key, val)")

    # ── app ──
    src = rep(src, "        if (saved) { setEditing(null); setView('cellar'); }\n", r"""        if (!saved) return;
        if (editing) { setSelected(s => s ? saved : null); closeForm(); }   // back to where Edit was tapped
        else { setSelected(null); setEditing(null); setView(isInCellar(saved) ? 'cellar' : 'tastings'); }   // a new drink: go where it can be seen
""")
    src = rep(src, "      async function removeStock(drinkId, stockId) {\n        const saved = await changeDrink(drinkId, drink => ({...drink, stock:(drink.stock||[]).filter(s=>s.id!==stockId)}));\n        if (saved) setSelected(saved);\n      }\n", r"""      // Removes some or all bottles of one entry, without a finished record.
      async function removeStock(drinkId, stockId, qty) {
        const saved = await changeDrink(drinkId, drink => {
          const entry = (drink.stock||[]).find(s=>s.id===stockId);
          if (!entry) return null;
          return {...drink, stock: (qty||entry.quantity) >= entry.quantity ? drink.stock.filter(s=>s.id!==stockId) : drink.stock.map(s=>s.id===stockId?{...s,quantity:s.quantity-qty}:s)};
        });
        if (saved) setSelected(saved);
      }
      // Undoes "finished" for one entry. It joins the bottles it was split from if they are still there.
      async function putBack(drinkId, stockId) {
        const saved = await changeDrink(drinkId, drink => {
          const entry = (drink.stock||[]).find(s=>s.id===stockId && s.status==='finished');
          if (!entry) return null;
          const taken = k => drinksRef.current.some(d => inStockEntries(d).some(s => s.position!=null && `${s.location}:${s.sublocation}:${s.position}` === k));
          const back = {...entry, ...putBackPlace(entry, locations, taken), status:'in_stock', dateFinished:null};
          const twin = back.position==null && drink.stock.find(s => s.status==='in_stock' && s.position==null && s.location===back.location && s.sublocation===back.sublocation && s.dateAdded===back.dateAdded);
          return {...drink, stock: twin
            ? drink.stock.filter(s=>s.id!==stockId).map(s=>s.id===twin.id?{...s,quantity:s.quantity+back.quantity}:s)
            : drink.stock.map(s=>s.id===stockId?back:s)};
        });
        if (saved) setSelected(saved);
      }
""")
    a = src.index("      function navTo(v)     { setView(v);"); b = src.index("      const cellarDrinks = useMemo", a)
    src = src[:a] + NAV + "\n" + src[b:]
    src = rep(src, "onMoveStock:moveStock };", "onMoveStock:moveStock, onPutBack:putBack };")
    src = between(src, "              {view==='cellar'    && <CellarView   {...sp}/>}", "              {view==='locations' &&", r"""              <div style={{display:view==='add'?'none':'contents'}}>
                {baseView==='cellar'    && <CellarView   {...sp}/>}
                {baseView==='map'       && <MapView      {...sp} onManageLocations={()=>{setSelected(null);setView('locations');}}/>}
                {baseView==='tastings'  && <TastingsView {...sp}/>}
              </div>
""")
    src = rep(src, "<AddEditView  drink={editing} onSave={saveDrink} onCancel={()=>{setEditing(null);navTo('cellar');}}/>", "<AddEditView  key={editing?.id||'new'} drink={editing} startTab={editing?editTab:'details'} onSave={saveDrink} onCancel={closeForm}/>")

    # ── Settings texts: "history" is now the finished list ──
    a = src.index('const DANGER_OPS = ['); b = src.index('\n    ];', a); t = src[a:b]
    t = t.replace('under Tastings', 'under All drinks').replace('not added to your history', 'not added to your finished list').replace('finished history', 'finished list')
    t = re.sub(r"\bhistory\b", "finished list", t)
    src = src[:a] + t + src[b:]
    for old in ('hasTasted', 'Tastings yet', 'under Tastings', 'View Detail'): assert old not in src, old
    return src
