"""Settings bulk actions, page-only (2026-12-29). Applied by build-web.py after icons_patch.py.
1. Bottles in Unassigned always show under "Needs Reassignment" (the Worker's /ops/unassign stores a blank shelf name, which the page
   reported as "Location no longer valid"). Done on load, so bottles moved earlier are covered too.
2. Moving part of an entry keeps its original date added (it was set to today).
3. After all bottles are removed the Cellar tab says where the kept drinks are; the Tastings label is "No bottles", not "Tasted only".
4. A location that was deleted shows as "Removed location", not as its internal id.
5. Factory reset also puts the rating scale back to the default.
6. Clearer names and descriptions for the six actions. The confirmation phrases are unchanged."""
import re

def rep(src, old, new, n=1):
    assert src.count(old) == n, (src.count(old), old[:80])
    return src.replace(old, new)

TEXTS = {
 'unassign': ('Move all bottles to Unassigned',
   'Takes every bottle off its shelf. Keeps all bottles, ratings, notes and history',
   'Every bottle stays in your cellar but loses its location, shelf and position, and goes to Unassigned. Your locations, drinks, ratings, notes and history are kept. Use this when you are reorganising and want to place every bottle again.',
   'Move all bottles'),
 'clearstock': ('Remove all bottles',
   'Empties your cellar. Keeps your locations, ratings, notes and history',
   'Every bottle in your cellar is removed. Your locations and shelves stay set up, ready for new bottles. Your drinks, ratings, notes and finished history are kept, and you will find them under Tastings. Removed bottles are not added to your history, so mark any you drank as finished first. Use this to recount your cellar from zero in the same place.',
   'Remove all bottles'),
 'clearall': ('Remove all bottles and locations',
   'Empties your cellar and deletes your locations. Keeps ratings, notes and history',
   'Every bottle in your cellar is removed, and all your locations and shelves are deleted (only Unassigned remains), so you will need to set them up again. Your drinks, ratings, notes and finished history are kept, and you will find them under Tastings. Removed bottles are not added to your history, so mark any you drank as finished first. Use this after moving house.',
   'Remove bottles and locations'),
 'deletedrinks': ('Delete all drinks',
   'Deletes all bottles, drinks, ratings, notes and history. Keeps only your locations',
   'Every drink is permanently deleted, with its bottles, ratings, tasting notes and finished history. Only your locations, shelves and rating scale are kept. Use this to start a new collection in the same cellar.',
   'Delete all drinks'),
 'factory': ('Factory reset',
   'Deletes everything: bottles, drinks, ratings, notes, history and locations',
   'Everything is permanently deleted: all bottles, drinks, ratings, notes, history, locations and shelves. Your rating scale goes back to the default. Your account stays and you remain signed in. Use this to start again from nothing.',
   'Factory reset'),
 'demo': ('Replace with demo cellar',
   'Deletes everything, including your notes and history, then loads sample drinks',
   'All your bottles, drinks, ratings, notes, history and locations are permanently deleted, then replaced with 20 sample wines, 10 sample whiskies and a sample cellar layout. Your rating scale is kept. Use this only to try out the app.',
   'Delete mine and load demo'),
}

def apply(src):
    src = rep(src, "const fromApiDrink = ({ version, price_cents, ...d }) => ({ ...d,",
      "// Unassigned has one shelf, so bottles there always get its name (the server's \"move all\" stores a blank one).\n"
      "    const onUnassignedShelf = s => (s.location === 'unassigned' ? { ...s, sublocation: 'Needs Reassignment' } : s);\n"
      "    const fromApiDrink = ({ version, price_cents, ...d }) => ({ ...d, stock: (d.stock || []).map(onUnassignedShelf),")
    src = rep(src, "{ id:uid(), ...patch, quantity:moveQty,\n              dateAdded:today(),", "{ id:uid(), ...patch, quantity:moveQty,\n              dateAdded:entry.dateAdded,")
    src = rep(src, "return id => locs.find(l=>l.id===id)?.name || id; };", "return id => locs.find(l=>l.id===id)?.name || (id ? 'Removed location' : ''); };")
    src = rep(src, ">Tasted only</span>", ">No bottles</span>")
    src = rep(src, "{cellarDrinks.length===0?'Your cellar is empty':'No drinks match'}", "{cellarDrinks.length===0?(drinks.length?'No bottles in your cellar':'Your cellar is empty'):'No drinks match'}")
    src = rep(src, "{cellarDrinks.length===0?'Add your first bottle to begin':'Try adjusting your search or filter'}",
      "{cellarDrinks.length===0?(drinks.length?`Your ${drinks.length} saved ${drinks.length===1?'drink is':'drinks are'} under Tastings`:'Add your first bottle to begin'):'Try adjusting your search or filter'}")
    src = rep(src, "          await reload();\n          setView('cellar');\n        } catch(e) { await fail(e, 'Operation failed.",
      "          await reload();\n          if (id === 'factory') updateScale(DEFAULT_SCALE);\n          setView('cellar');\n        } catch(e) { await fail(e, 'Operation failed.")
    src = rep(src, "before it can run. Take a moment to read what each one does.", "before it can run. Use Download my data above first if you might want a copy.")
    a = src.index('const DANGER_OPS = ['); b = src.index('\n    ];', a); block = src[a:b]
    for k, (title, sub, desc, btn) in TEXTS.items():
        pat = re.compile(r"(\{ id:'%s',.*?title:)'[^\n]*'(,\s*sub:)'[^\n]*'(,\s*desc:)'[^\n]*'(,\s*phrase:'[^']*', btnLabel:)'[^']*'" % k, re.S)
        block, n = pat.subn(lambda m: f"{m[1]}'{title}'{m[2]}'{sub}'{m[3]}'{desc}'{m[4]}'{btn}'", block, count=1)
        assert n == 1, k
    return src[:a] + block + src[b:]
