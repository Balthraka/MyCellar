#!/usr/bin/env python3
"""Browser check of web/index.html in headless Chrome against the REAL Worker running locally (nothing is deployed, made-up data).
Not part of `npm test` (needs Chrome, Playwright for Python and local copies of React and Babel).
  pip install playwright
  mkdir vendor && cd vendor && npm i react@18.3.1 react-dom@18.3.1 @babel/standalone@7.29.15      (anywhere outside the repo)
  python test-web/web_test.py --vendor <that folder>/node_modules [--page web/index.html] [--chrome <path to chrome>]
The scripts are served from the local copies with the page's integrity hashes still in force, so a page that loads proves the hashes
match the npm packages. Google sign-in and Workers AI are not available here: a session is planted, and /lookup is faked in the browser.
Exit code 1 if any check fails."""
from collections import Counter
import argparse, http.server, json, os, re, subprocess, sys, threading, time, urllib.request
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument('--vendor', required=True); ap.add_argument('--page', default='web/index.html'); ap.add_argument('--chrome')
ap.add_argument('--only-saves', action='store_true', help='only the save-behaviour checks (for comparing an older page)')
A = ap.parse_args()
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
API, PAGE_PORT = 'http://localhost:8787', 8080

worker = subprocess.Popen(['node', os.path.join(ROOT, 'scripts', 'local-worker.mjs'), '--port', '8787', '--origin', f'http://localhost:{PAGE_PORT}'],
                          stdout=subprocess.PIPE, text=True, cwd=ROOT)
info = json.loads(worker.stdout.readline()); TOKEN = info['token']
html = open(A.page, encoding='utf-8').read().replace('https://mycellar-api.YOUR-SUBDOMAIN.workers.dev', API)

class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        icon = re.fullmatch(r'/(icons/[a-z0-9-]+\.(?:png|webmanifest))', self.path)   # the logo files next to the page
        if icon:
            self.send_response(200); self.send_header('Content-Type', 'image/png' if icon[1].endswith('png') else 'application/manifest+json'); self.end_headers(); self.wfile.write(open(os.path.join(ROOT, 'web', icon[1]), 'rb').read()); return
        body = html.replace("const GOOGLE_CLIENT_ID = '';", "const GOOGLE_CLIENT_ID = 'test-client.apps.googleusercontent.com';") if 'gid=1' in self.path else html
        self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers(); self.wfile.write(body.encode())
    def log_message(self, *a): pass
srv = http.server.HTTPServer(('localhost', PAGE_PORT), H); threading.Thread(target=srv.serve_forever, daemon=True).start()

def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read() or 'null')
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or 'null')

V = A.vendor
FILES = {'react@18.3.1/umd': V + '/react/umd/react.production.min.js', 'react-dom@18.3.1/umd': V + '/react-dom/umd/react-dom.production.min.js',
         '@babel/standalone@7.29.15': V + '/@babel/standalone/babel.min.js'}
CORS = {'access-control-allow-origin': f'http://localhost:{PAGE_PORT}', 'access-control-allow-headers': 'authorization,content-type', 'access-control-allow-methods': 'GET,POST,PUT,PATCH,DELETE,OPTIONS'}
faults = {'put_drinks_abort': 0, 'put_settings_abort': 0, 'force_401': False, 'lookup': None, 'block_cellar': False, 'hold_delete': False, 'hold_save': False}
held = []   # DELETE /me requests the test is holding back
seen = []   # (time, method, path) of API calls

def route(r):
    u, m = r.request.url, r.request.method
    for k, v in FILES.items():
        if k in u: return r.fulfill(path=v, content_type='application/javascript')
    if 'gsi/client' in u: return r.fulfill(body='', content_type='application/javascript')
    if 'fonts.g' in u: return r.fulfill(body='', content_type='text/css')
    if u.startswith(API):
        path = u[len(API):]
        if m != 'OPTIONS': seen.append((time.time(), m, path))
        if path == '/lookup' and faults['lookup'] is not None:
            if m == 'OPTIONS': return r.fulfill(status=204, headers=CORS)
            return r.fulfill(status=200, headers={**CORS, 'content-type': 'application/json'}, body=json.dumps({'suggestions': faults['lookup']}))
        if m != 'OPTIONS' and faults['block_cellar'] and path == '/cellar':
            return r.fulfill(status=503, headers={**CORS, 'content-type': 'application/json'}, body='{"error":"internal"}')
        if m == 'DELETE' and path == '/me' and faults['hold_delete']: held.append(r); return
        if m in ('PUT', 'POST') and faults['hold_save']: held.append(r); return   # a slow connection: released by release()
        if faults.get('fail_bulk') and m == 'POST' and path == '/drinks/bulk':
            faults['bulk_n'] = faults.get('bulk_n', 0) + 1
            if faults['bulk_n'] == faults['fail_bulk']: return r.abort()
        if faults.get('import_fault') and m == 'POST' and path == '/ops/import':
            f = faults['import_fault']; faults['import_fault'] = None
            if f == 'lost': r.fetch()
            return r.abort()
        if faults.get('old_double') and m == 'GET' and path == '/cellar':
            c = r.fetch().json(); [st.update(position=1) for d in c['drinks'] if d['id'] == faults['old_double'] for st in d['stock']]
            return r.fulfill(status=200, headers={**CORS, 'content-type': 'application/json'}, body=json.dumps(c))
        if faults.get('lose_settings') and m == 'PUT' and path == '/settings': faults['lose_settings'] = False; r.fetch(); return r.abort()
        if faults.get('lose_reply') and m == 'PUT' and path.startswith('/drinks/'): faults['lose_reply'] = False; r.fetch(); return r.abort()
        if m != 'OPTIONS':
            if faults['force_401']: return r.fulfill(status=401, headers={**CORS, 'content-type': 'application/json'}, body='{"error":"unauthorized"}')
            if path.startswith('/drinks/') and m == 'PUT' and faults['put_drinks_abort'] > 0: faults['put_drinks_abort'] -= 1; return r.abort()
            if path == '/settings' and m == 'PUT' and faults['put_settings_abort'] > 0: faults['put_settings_abort'] -= 1; return r.abort()
    r.continue_()

results = []
def check(name, ok, detail=''):
    results.append((name, bool(ok))); print(('PASS ' if ok else 'FAIL ') + name + (f'   [{detail}]' if detail and not ok else ''), flush=True)

def text(pg): return pg.inner_text('body')   # what the person sees (text(pg) would include the page's own script text)
def visible_buttons(pg): return pg.eval_on_selector_all('button', 'els=>els.filter(e=>e.offsetParent).map(e=>e.innerText.trim()).filter(Boolean)')
errs = []
def fresh(b, session=True, tz=None, width=1200, url='/', wait=True, now=None):
    kw = {'timezone_id': tz} if tz else {}
    ctx = b.new_context(viewport={'width': width, 'height': 800}, accept_downloads=True, **kw); ctx.route('**/*', route)
    if now: ctx.clock.set_fixed_time(now)
    if session:
        s = {'token': TOKEN, 'user': {'id': 'u1', 'email': 'tester@example.test', 'name': '', 'version': 1}}
        ctx.add_init_script("if(location.protocol!=='about:'&&!localStorage.getItem('mycellar-session-v1')) localStorage.setItem('mycellar-session-v1', %s)" % json.dumps(json.dumps(s)))
    pg = ctx.new_page(); pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(f'http://localhost:{PAGE_PORT}{url}')
    if wait: pg.wait_for_selector('text=My Cellar', state='attached', timeout=30000)
    pg.wait_for_timeout(1200)
    return ctx, pg

def stock_drink(i, n):
    return {'id': i, 'type': 'wine', 'name': 'Test Wine ' + i, 'producer': 'P', 'stock': [
        {'id': f'{i}s{k}', 'location': 'wine-fridge', 'sublocation': 'Top Shelf', 'quantity': 1, 'dateAdded': '2024-01-01', 'status': 'in_stock'} for k in range(n)]}

try:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=A.chrome, args=['--no-sandbox']) if A.chrome else p.chromium.launch(args=['--no-sandbox'])
        if not A.only_saves:
            ctx, pg = fresh(b)
            check('page loads with the pinned scripts (integrity hashes match the npm files; not blank)', 'My Cellar' in text(pg) and pg.evaluate('typeof React') == 'object')
            check('empty cellar opens signed in', 'Add drink' in text(pg))
            ctx.close()

            # Look up details: fills empty fields only, then Save stores them
            faults['lookup'] = {'wineColor': 'red', 'grape': 'Cabernet Sauvignon blend', 'region': 'Bordeaux, France', 'appellation': 'Margaux AOC'}
            ctx, pg = fresh(b)
            pg.click('text=Add drink >> visible=true >> nth=0'); pg.wait_for_selector('h1:has-text("Add drink")')
            pg.fill('input[placeholder="e.g. Château Margaux"]', 'Chateau Margaux'); pg.fill('input[placeholder="e.g. Bordeaux, France"]', 'My own region')
            pg.click('button:has-text("Look up details")'); pg.wait_for_timeout(900)
            grape = pg.input_value('input[placeholder="e.g. Cabernet Sauvignon"]'); region = pg.input_value('input[placeholder="e.g. Bordeaux, France"]')
            check('Look up details fills the empty grape field', grape == 'Cabernet Sauvignon blend', grape)
            check('Look up details does not overwrite what was typed', region == 'My own region', region)
            check('Look up details says what it suggested', 'Suggested:' in text(pg))
            pg.click('button:has-text("Add drink") >> visible=true >> nth=-1'); pg.wait_for_timeout(1200)
            st, c = call('GET', '/cellar'); d = [x for x in c['drinks'] if x['name'] == 'Chateau Margaux']
            check('the looked-up drink saved with the suggestion and the typed region', d and d[0].get('grape') == 'Cabernet Sauvignon blend' and d[0].get('region') == 'My own region', str(d))
            faults['lookup'] = None; ctx.close()

        if not A.only_saves:
            # Look up details does not call the Worker (and so does not use the free AI allowance) when everything it could fill is filled
            full = stock_drink('lk1', 1); full.update({'wineColor': 'red', 'grape': 'Merlot', 'region': 'Pomerol, France', 'appellation': 'Pomerol AOC'}); call('PUT', '/drinks/lk1', {'drink': full, 'version': None})
            faults['lookup'] = {'grape': 'Should not be asked'}
            ctx, pg = fresh(b)
            pg.click('text=Test Wine lk1 >> visible=true >> nth=0'); pg.wait_for_timeout(300)
            pg.click('button:has-text("Edit") >> visible=true >> nth=0'); pg.wait_for_selector('h1:has-text("Edit drink")')
            seen.clear(); pg.click('button:has-text("Look up details")'); pg.wait_for_timeout(700)
            check('Look up details with every field filled: no request is sent and the page says why', not [x for x in seen if x[2] == '/lookup'] and 'already filled in' in text(pg) and pg.input_value('input[placeholder="e.g. Cabernet Sauvignon"]') == 'Merlot')
            pg.fill('input[placeholder="e.g. Cabernet Sauvignon"]', ''); pg.click('button:has-text("Look up details")'); pg.wait_for_timeout(900)
            check('Look up details with one field empty: the request is sent and only that field is filled', len([x for x in seen if x[2] == '/lookup']) == 1 and pg.input_value('input[placeholder="e.g. Cabernet Sauvignon"]') == 'Should not be asked' and pg.input_value('input[placeholder="e.g. Bordeaux, France"]') == 'Pomerol, France')
            faults['lookup'] = None; ctx.close()

        # --- two quick stock removals on one drink (the overlap case) ---
        call('PUT', '/drinks/ov1', {'drink': stock_drink('ov1', 3), 'version': None})
        ctx, pg = fresh(b)
        pg.click('text=Test Wine ov1 >> visible=true >> nth=0'); pg.wait_for_timeout(500)
        for _ in range(2): pg.locator('button:text-is("Remove"):visible').first.click(); pg.wait_for_timeout(150)
        n = pg.evaluate("""()=>{const bs=[...document.querySelectorAll('button')].filter(b=>b.offsetParent&&b.innerText.trim()==='Remove 1 bottle');bs.slice(0,2).forEach(b=>b.click());return bs.length;}""")
        pg.wait_for_timeout(1500)
        st, c = call('GET', '/cellar'); d = [x for x in c['drinks'] if x['id'] == 'ov1'][0]
        check('two quick stock removals: both saved (1 of 3 bottles left)', n >= 2 and len(d['stock']) == 1, f"buttons {n}, stock left {len(d['stock'])}")
        check('two quick stock removals: no false "changed on another device" message', 'changed on another device' not in text(pg))
        ctx.close()

        # --- a failed drink save keeps the form open and can be retried ---
        call('PUT', '/drinks/fs1', {'drink': stock_drink('fs1', 1), 'version': None})
        ctx, pg = fresh(b)
        pg.click('text=Test Wine fs1 >> visible=true >> nth=0'); pg.wait_for_timeout(400)
        pg.click('button:has-text("Edit") >> visible=true >> nth=0'); pg.wait_for_selector('h1:has-text("Edit drink")')
        pg.fill('input[placeholder="Winery"]', 'Edited producer'); faults['put_drinks_abort'] = 1
        pg.click('button:has-text("Save changes")'); pg.wait_for_timeout(1000)
        check('failed save: a message is shown and the form (with the edit) stays open', ('Check your connection' in text(pg) or 'Failed to save' in text(pg)) and pg.input_value('input[placeholder="Winery"]') == 'Edited producer')
        pg.click('button:has-text("Save changes")'); pg.wait_for_timeout(1200)
        st, c = call('GET', '/cellar'); d = [x for x in c['drinks'] if x['id'] == 'fs1'][0]
        check('failed save: pressing Save again works', d.get('producer') == 'Edited producer' and 'Edit drink' not in text(pg), d.get('producer'))
        ctx.close()

        # --- settings: retried after a network failure ---
        ctx, pg = fresh(b)
        pg.click('button[title="Settings"] >> visible=true'); pg.wait_for_selector('text=My rating labels')
        faults['put_settings_abort'] = 1; t0 = time.time(); pg.click('button:has-text("Reset") >> visible=true >> nth=0'); pg.wait_for_timeout(1600)
        shown = 'not saved yet' in text(pg)
        st, c = call('GET', '/cellar'); early = c['settings'].get('scale')
        pg.wait_for_timeout(5500); st, c = call('GET', '/cellar'); late = c['settings'].get('scale')
        check('settings save fails once: the page says it is not saved yet', shown)
        check('settings save fails once: it is retried and saved by itself', early is None and late and late[0][0] == 80 and 'not saved yet' not in text(pg), f'early={early} late={late}')
        ctx.close()

        # --- rating scale edit saved when the page is hidden before the 700 ms timer ---
        ctx, pg = fresh(b)
        pg.click('button[title="Settings"] >> visible=true'); pg.wait_for_selector('text=My rating labels')
        pg.fill('input[placeholder="Label"] >> nth=0', 'Closing label')
        pg.evaluate("()=>{Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>'hidden'});document.dispatchEvent(new Event('visibilitychange'))}")
        pg.wait_for_timeout(350); st, c = call('GET', '/cellar'); sc = c['settings'].get('scale')
        check('closing the tab saves a scale edit that was still waiting for its timer', sc and sc[0][1] == 'Closing label', str(sc))
        ctx.close()

        # --- an expired session explains itself ---
        ctx, pg = fresh(b)
        pg.click('text=Test Wine ov1 >> visible=true >> nth=0'); pg.wait_for_timeout(300)
        faults['force_401'] = True
        pg.click('button:has-text("Edit") >> visible=true >> nth=0'); pg.wait_for_selector('h1:has-text("Edit drink")')
        pg.click('button:has-text("Save changes")'); pg.wait_for_timeout(1000); faults['force_401'] = False
        check('401: signed out with a message that says the session ended', 'session has ended' in text(pg))
        ctx.close()

        if not A.only_saves:
            # ===== audit fixes (2026-11-22) =====
            # first load fails: a clear screen with Try again, not an empty cellar
            faults['block_cellar'] = True
            ctx, pg = fresh(b, wait=False); pg.wait_for_selector('text=Could not open your cellar', timeout=30000)
            t = text(pg)
            check('load failure: "Could not open your cellar" with Try again and Sign out, no empty cellar', 'Try again' in t and 'Sign out' in t and 'Add drink' not in t, t[:200])
            faults['block_cellar'] = False; pg.click('button:has-text("Try again")'); pg.wait_for_selector('text=Add drink', timeout=15000)
            check('load failure: Try again opens the cellar', 'Could not open your cellar' not in text(pg))
            ctx.close()

            # a 409 on the edit form keeps the form and what was typed; Save again replaces the other change; Cancel keeps it
            call('PUT', '/drinks/cf1', {'drink': stock_drink('cf1', 1), 'version': None})
            ctx, pg = fresh(b)
            pg.click('text=Test Wine cf1 >> visible=true >> nth=0'); pg.wait_for_timeout(300)
            pg.click('button:has-text("Edit") >> visible=true >> nth=0'); pg.wait_for_selector('h1:has-text("Edit drink")')
            st, c = call('GET', '/cellar'); v = [x for x in c['drinks'] if x['id'] == 'cf1'][0]['version']
            other = stock_drink('cf1', 1); other['producer'] = 'Other device'; call('PUT', '/drinks/cf1', {'drink': other, 'version': v})
            pg.fill('input[placeholder="Winery"]', 'Typed here'); pg.click('button:has-text("Save changes")'); pg.wait_for_timeout(1500)
            st, c = call('GET', '/cellar'); d = [x for x in c['drinks'] if x['id'] == 'cf1'][0]
            check('409 on the form: the form stays open with what was typed, and says what happened',
                  'Edit drink' in text(pg) and pg.input_value('input[placeholder="Winery"]') == 'Typed here' and 'changed on another device' in text(pg), text(pg)[:200])
            check('409 on the form: nothing was overwritten yet', d.get('producer') == 'Other device', d.get('producer'))
            pg.click('button:has-text("Save changes")'); pg.wait_for_timeout(1500)
            st, c = call('GET', '/cellar'); d = [x for x in c['drinks'] if x['id'] == 'cf1'][0]
            check('409 on the form: Save again replaces the other change and closes the form', d.get('producer') == 'Typed here' and 'Edit drink' not in text(pg), d.get('producer'))
            ctx.close()

            # dates are the person's own date (UTC+11, 09:00 on 23 Nov is still 22 Nov in UTC)
            ctx, pg = fresh(b, tz='Pacific/Noumea', now='2026-11-23T09:00:00+11:00')
            pg.click('text=Add drink >> visible=true >> nth=0'); pg.wait_for_selector('h1:has-text("Add drink")')
            pg.fill('input[placeholder="e.g. Château Margaux"]', 'Morning Test Wine'); pg.click('button:has-text("Add drink") >> visible=true >> nth=-1'); pg.wait_for_timeout(1500)
            st, c = call('GET', '/cellar'); d = [x for x in c['drinks'] if x['name'] == 'Morning Test Wine']
            check('local date: a bottle added at 09:00 UTC+11 on 23 Nov is dated 2026-11-23 (UTC would say 22)', d and d[0]['stock'][0]['dateAdded'] == '2026-11-23', str(d and d[0]['stock'][0]['dateAdded']))
            ctx.close()

            # whisky default location, invite wording, 16px inputs on a phone, download my data
            ctx, pg = fresh(b)
            pg.click('text=Add drink >> visible=true >> nth=0'); pg.wait_for_selector('h1:has-text("Add drink")'); pg.click('button:has-text("Whisky") >> visible=true'); pg.wait_for_timeout(300)
            sel = pg.eval_on_selector_all('select', "els=>els.filter(e=>e.offsetParent).map(e=>e.options[e.selectedIndex]&&e.options[e.selectedIndex].text)")
            check('a new whisky defaults to the Whisky Globe', sel and sel[0] == 'Whisky Globe', str(sel))
            desk = pg.locator('input:visible').first.evaluate("e=>getComputedStyle(e).fontSize"); ctx.close()
            ctx, pg = fresh(b, width=390); pg.click('text=Add >> visible=true >> nth=-1'); pg.wait_for_selector('h1:has-text("Add drink")')
            phone = pg.locator('input:visible').first.evaluate("e=>getComputedStyle(e).fontSize"); ctx.close()
            check('inputs are 16px on a phone (no iPhone zoom) and unchanged on desktop', phone == '16px' and desk == '13px', f'phone {phone} desktop {desk}')
            ctx, pg = fresh(b)
            pg.click('button[title="Settings"] >> visible=true'); pg.wait_for_selector('text=My rating labels')
            st, c = call('GET', '/cellar')
            with pg.expect_download() as dl: pg.click('button:has-text("Download my data")')
            f = dl.value; exp = json.load(open(f.path(), encoding='utf-8'))
            check('Download my data: a my-cellar-<date>.json with every drink (prices in dollars, no version numbers)',
                  exp['format'] == 1 and len(exp['cellar']) >= 2 and f.suggested_filename.startswith('my-cellar-') and f.suggested_filename.endswith('.json') and len(exp['drinks']) == len(c['drinks']) and all('_v' not in d and 'version' not in d for d in exp['drinks']), f.suggested_filename)
            pg.click('text=Delete my account'); pg.wait_for_selector('text=DELETE ACCOUNT')
            check('account deletion says a new invitation would be needed', 'need a new invitation' in text(pg))
            ctx.close()

            # Google's script blocked or missing: a message instead of silence
            ctx, pg = fresh(b, session=False, url='/?gid=1'); pg.wait_for_selector('text=Google sign-in could not load', timeout=20000)
            check('Google script blocked: the sign-in screen says so', 'ad blocker' in text(pg)); ctx.close()

            # ===== Settings bulk actions (2026-12-29) =====
            def danger(pg, title, phrase):
                pg.click('button[title="Settings"] >> visible=true'); pg.wait_for_selector('text=My rating labels')
                pg.click(f'button:has(div:text-is("{title}"))'); pg.fill(f'input[placeholder="{phrase}"]', phrase)
                pg.locator(f'input[placeholder="{phrase}"]').locator('xpath=..').locator('button').last.click(); pg.wait_for_timeout(2500)
            def cellar(): return call('GET', '/cellar')[1]
            def nav(pg, label): pg.locator(f":text-is('{label}') >> visible=true").last.click()   # last: the tab, not the "My Cellar" title; pg.wait_for_timeout(700)
            ctx, pg = fresh(b)
            danger(pg, 'Replace with demo cellar', 'LOAD DEMO')
            c = cellar(); check('demo cellar: 30 drinks loaded', len(c['drinks']) == 30)
            v = c['settings']['version']; call('PUT', '/settings', {'scale': [[50, 'Meh'], [99, 'Wow']], 'version': v}); ctx.close(); ctx, pg = fresh(b)
            before = {(d['id'], s['id']): (s['quantity'], s['dateAdded'], s['status']) for d in c['drinks'] for s in d['stock']}
            danger(pg, 'Move all bottles to Unassigned', 'MOVE'); c = cellar()
            check('move all: every bottle kept with its quantity, date and status', before == {(d['id'], s['id']): (s['quantity'], s['dateAdded'], s['status']) for d in c['drinks'] for s in d['stock']})
            pg.click('text=Cloudy Bay Sauvignon Blanc >> visible=true >> nth=0'); pg.wait_for_timeout(400)
            check('move all: no false "This place no longer exists" warning', 'no longer exists' not in text(pg) and 'No shelf yet' in text(pg))
            pg.click('button:text-is("Move") >> visible=true >> nth=0'); pg.locator('select:visible').filter(has_text='Wine Fridge').first.select_option('wine-fridge')
            pg.locator('button:text-is("-"):visible').first.click(); pg.click('button:text-is("Move here")'); pg.wait_for_timeout(1200)
            st = [d for d in cellar()['drinks'] if d['name'] == 'Cloudy Bay Sauvignon Blanc'][0]['stock']
            check('moving 2 of 3 bottles: both parts keep the original date added', sorted((s['location'], s['quantity'], s['dateAdded']) for s in st) == [('unassigned', 1, '2024-05-01'), ('wine-fridge', 2, '2024-05-01')], str(st))
            nav(pg, 'Map'); check('move all: the map has no "No shelf assigned" group', 'no shelf assigned' not in text(pg).lower()); ctx.close()
            ctx, pg = fresh(b); danger(pg, 'Remove all bottles', 'REMOVE'); c = cellar()
            check('remove all bottles: 30 drinks, the finished bottle and the 5 locations are kept', len(c['drinks']) == 30 and [s['status'] for d in c['drinks'] for s in d['stock']] == ['finished'] and len(c['settings']['locations']) == 5)
            check('remove all bottles: the Cellar tab says where the drinks are', 'No bottles in your cellar' in text(pg) and 'Your 30 saved drinks are under All drinks' in text(pg))
            nav(pg, 'All drinks'); check('All drinks: shows them, labelled "No bottles"', 'No bottles' in text(pg) and 'Tasted only' not in text(pg)); ctx.close()
            ctx, pg = fresh(b); danger(pg, 'Remove all bottles and locations', 'CLEAR'); c = cellar()
            check('remove bottles and locations: drinks kept, locations gone, scale kept', len(c['drinks']) == 30 and c['settings']['locations'] == [] and c['settings']['scale'] == [[50, 'Meh'], [99, 'Wow']])
            fin = [d['name'] for d in c['drinks'] if d['stock']][0]; nav(pg, 'All drinks'); pg.click(f'text={fin} >> visible=true >> nth=0'); pg.wait_for_timeout(300); pg.click('button:text-is("Open") >> visible=true >> nth=0'); pg.wait_for_timeout(500)
            check('a finished bottle from a deleted location says "Deleted location", not its id', 'Deleted location' in text(pg) and 'wine-rack' not in text(pg)); ctx.close()
            ctx, pg = fresh(b); danger(pg, 'Delete all drinks', 'DELETE'); c = cellar(); check('delete all drinks: none left, scale kept', c['drinks'] == [] and c['settings']['scale'] == [[50, 'Meh'], [99, 'Wow']]); ctx.close()
            ctx, pg = fresh(b); danger(pg, 'Factory reset', 'RESET EVERYTHING'); c = cellar()
            check('factory reset: nothing left and the rating scale is the default again', c['drinks'] == [] and c['settings']['locations'] == [] and c['settings']['scale'][0] == [80, 'Good'] and len(c['settings']['scale']) == 5, str(c['settings']))
            check('factory reset: still signed in, and an empty cellar says so', 'Your cellar is empty' in text(pg)); ctx.close()

            # ===== finished bottles, All drinks, safe Delete/Remove, Back (2026-12-29) =====
            def put(i, name, stock, **k): return call('PUT', '/drinks/' + i, {'drink': {'id': i, 'type': 'wine', 'name': name, 'producer': 'P', 'stock': stock, **k}, 'version': None})
            def e(i, q, st='in_stock', loc='wine-fridge', sub='Top Shelf', pos=None, fin=None): return {'id': i, 'location': loc, 'sublocation': sub, 'position': pos, 'quantity': q, 'dateAdded': '2024-05-01', 'status': st, 'dateFinished': fin}
            def st(i): d = [x for x in cellar()['drinks'] if x['id'] == i]; return sorted((s['status'], s['location'], s['quantity'], s['position'], s['dateAdded']) for s in d[0]['stock']) if d else None
            def tap(pg, label, n=0): pg.locator(f'button:text-is("{label}"):visible').nth(n).click(); pg.wait_for_timeout(900)
            def opend(pg, name): pg.locator(f":text('{name}') >> visible=true").first.click(); pg.wait_for_timeout(400)
            def heading(pg): return pg.evaluate("()=>{const p=[...document.querySelectorAll('.detail-panel')].find(e=>e.offsetParent||e.getClientRects().length);return p?p.innerText:''}")
            call('POST', '/ops/delete-drinks', {'locations': [{'id': 'wine-fridge', 'name': 'Wine Fridge', 'slots': ['Top Shelf'], 'positionsPerRow': None}, {'id': 'rack', 'name': 'Rack', 'slots': ['Row 1'], 'positionsPerRow': 6}]})
            put('p3', 'Plain Three', [e('a', 3)]); put('rt', 'Rated One', [e('a', 1)], rating=91); put('fn', 'All Gone', [e('a', 2, 'finished', fin='2025-01-05')], rating=80)
            put('no', 'Never Owned', []); put('rk', 'Rack Old', [e('a', 1, 'finished', 'rack', 'Row 1', 2, '2025-02-01')]); put('rn', 'Rack New', [e('a', 1, 'in_stock', 'rack', 'Row 1', 2)])
            put('lost', 'Lost Place', [e('a', 1, 'finished', 'old-loc', 'Shelf', None, '2025-03-01')])
            for width, dev in ((390, 'phone'), (1200, 'desktop')):
                ctx, pg = fresh(b, width=width); nav(pg, 'All drinks'); t = text(pg)
                check(f'{dev}: All drinks lists every saved drink', all(n in t for n in ('Plain Three', 'Rated One', 'All Gone', 'Never Owned', 'Rack Old', 'Rack New', 'Lost Place')) and '3 in cellar' in t and '2 finished' in t and 'No bottles' in t, t[:400])
                tap(pg, 'Finished'); t = text(pg); check(f'{dev}: the Finished filter shows only drinks with finished bottles', 'All Gone' in t and 'Rack Old' in t and 'Never Owned' not in t and 'Plain Three' not in t)
                tap(pg, 'In cellar'); t = text(pg); check(f'{dev}: the In cellar filter shows only drinks with bottles', 'Plain Three' in t and 'Never Owned' not in t and 'All Gone' not in t); tap(pg, 'Any')
                opend(pg, 'All Gone'); check(f'{dev}: the opened card shows finished date and quantity', '5 Jan 2025 · 2 bottles' in text(pg)); tap(pg, 'Open')
                check(f'{dev}: the drink page shows Finished with date, quantity and place', all(x in heading(pg) for x in ('5 Jan 2025 · 2 bottles', 'Wine Fridge, Top Shelf', 'Put back')) and 'FINISHED · 2 BOTTLES' in heading(pg).upper(), heading(pg)[:300])
                pg.locator('.det-back:visible, .det-close:visible').first.click(); pg.wait_for_timeout(500); check(f'{dev}: closing it returns to All drinks', heading(pg) == '' and 'Never Owned' in text(pg))
                nav(pg, 'Cellar'); t = text(pg); check(f'{dev}: Cellar lists only drinks with bottles', 'Plain Three' in t and 'All Gone' not in t and 'Never Owned' not in t)
                pg.fill('input[placeholder^="Search"]', 'gone'); pg.wait_for_timeout(300); t = text(pg); check(f'{dev}: Cellar search also finds a finished drink, under its own heading', 'NOT IN YOUR CELLAR' in t.upper() and 'All Gone' in t and '2 finished' in t and 'No drinks match' not in t, t[:300])
                opend(pg, 'All Gone'); check(f'{dev}: and it opens', 'Put back' in heading(pg)); ctx.close()

            ctx, pg = fresh(b, width=390); opend(pg, 'Plain Three')
            sizes = [pg.locator(f'button:text-is("{l}"):visible').first.bounding_box()['height'] for l in ('Move', 'Mark finished', 'Remove')]; check('phone: Move, Mark finished and Remove are at least 44 px high', min(sizes) >= 44, str(sizes))
            check('phone: nothing on the drink page is cut off sideways', pg.evaluate("()=>{const p=document.querySelector('.detail-panel');return p.scrollWidth<=p.clientWidth}"))
            tap(pg, 'Mark finished'); tap(pg, 'Mark 1 finished'); check('finish 1 of 3: 2 left, 1 finished', st('p3') == [('finished', 'wine-fridge', 1, None, '2024-05-01'), ('in_stock', 'wine-fridge', 2, None, '2024-05-01')], str(st('p3')))
            check('finishing an unrated drink asks "How was it?"', 'HOW WAS IT?' in heading(pg).upper()); tap(pg, 'Add rating')
            check('Add rating opens the form on Tasting & Review', 'Edit drink' in text(pg) and pg.locator('textarea:visible').count() >= 3); pg.locator('textarea:visible').first.fill('cherry'); tap(pg, 'Save changes')
            check('Save returns to the same drink, with the new note', 'Plain Three' in heading(pg) and 'cherry' in heading(pg), heading(pg)[:200])
            tap(pg, 'Put back'); check('Put back asks first and names the place', 'Put 1 bottle back in Wine Fridge, Top Shelf?' in heading(pg) and len(st('p3')) == 2); tap(pg, 'Put back')
            check('Put back: rejoins the other bottles, no finished record left', st('p3') == [('in_stock', 'wine-fridge', 3, None, '2024-05-01')], str(st('p3')))
            bb = pg.locator('button:text-is("Remove"):visible').bounding_box(); pg.mouse.dblclick(bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2, delay=40); pg.wait_for_timeout(1000)
            check('a double tap on Remove removes nothing', st('p3') == [('in_stock', 'wine-fridge', 3, None, '2024-05-01')], str(st('p3')))
            if pg.locator('button:text-is("Remove"):visible').count(): tap(pg, 'Remove')
            check('Remove says the drink and notes stay', 'not listed as finished' in heading(pg) and 'rating and notes stay' in heading(pg)); tap(pg, 'Remove 1 bottle')
            check('Remove 1 of 3: 2 left, nothing marked finished', st('p3') == [('in_stock', 'wine-fridge', 2, None, '2024-05-01')], str(st('p3')))
            tap(pg, 'Mark finished'); tap(pg, '+'); tap(pg, 'Mark 2 finished'); h = heading(pg)
            check('finish the last bottles: the drink stays open, says so and offers rating', 'No bottles in your cellar' in h and 'FINISHED · 2 BOTTLES' in h.upper() and 'HOW WAS IT?' in h.upper(), h[:300]); ctx.close()

            ctx, pg = fresh(b, width=390); nav(pg, 'All drinks')
            opend(pg, 'Rack Old'); tap(pg, 'Open'); tap(pg, 'Put back'); check('Put back when the rack position is taken: says it goes to Unassigned', 'will go to Unassigned' in heading(pg)); tap(pg, 'Put back')
            check('Put back to Unassigned works and leaves the other bottle alone', st('rk') == [('in_stock', 'unassigned', 1, None, '2024-05-01')] and st('rn') == [('in_stock', 'rack', 1, 2, '2024-05-01')], str(st('rk')))
            check('a bottle put back to Unassigned shows no false warning', 'no longer exists' not in heading(pg)); pg.go_back(); pg.wait_for_timeout(600)
            check('phone Back closes the drink and stays on All drinks', heading(pg) == '' and 'Never Owned' in text(pg)); opend(pg, 'Lost Place'); tap(pg, 'Open'); tap(pg, 'Put back'); tap(pg, 'Put back')
            check('Put back when the location was deleted goes to Unassigned', st('lost') == [('in_stock', 'unassigned', 1, None, '2024-05-01')], str(st('lost')))
            tap(pg, 'Edit'); pg.go_back(); pg.wait_for_timeout(600); check('phone Back from the form returns to the drink', 'Lost Place' in heading(pg) and 'Edit drink' not in text(pg)); pg.go_back(); pg.wait_for_timeout(500); pg.go_back(); pg.wait_for_timeout(600)
            check('Back again, twice: All drinks, then Cellar, still in the app', 'Never Owned' not in text(pg) and 'My Cellar' in text(pg)); pg.go_back(); pg.wait_for_timeout(700); check('Back on Cellar leaves the app, with no wasted presses', 'localhost' not in pg.url, pg.url); ctx.close()

            ctx, pg = fresh(b, width=390); opend(pg, 'Rated One'); pg.locator('.det-back:visible').click(); pg.wait_for_timeout(600); nav(pg, 'Map'); nav(pg, 'Cellar'); pg.go_back(); pg.wait_for_timeout(700)
            check('closing screens with buttons leaves nothing behind for Back', 'localhost' not in pg.url, pg.url); ctx.close()
            ctx, pg = fresh(b, width=390); nav(pg, 'Map'); pg.reload(); pg.wait_for_selector('text=My Cellar', state='attached'); pg.wait_for_timeout(2500); opend(pg, 'Rated One'); pg.go_back(); pg.wait_for_timeout(600)
            check('Back still works after refreshing the page', heading(pg) == '' and 'Rated One' in text(pg)); ctx.close()

            ctx, pg = fresh(b, width=390); nav(pg, 'All drinks'); pg.fill('input[placeholder^="Search"]', 'Never'); opend(pg, 'Never Owned'); tap(pg, 'Add rating'); tap(pg, 'Save changes')
            check('rating from All drinks returns there with the search kept', heading(pg) == '' and pg.input_value('input[placeholder^="Search"] >> visible=true') == 'Never'); ctx.close()
            ctx, pg = fresh(b, width=390); pg.click('text=Add >> visible=true >> nth=-1'); pg.fill('input[placeholder="e.g. Château Margaux"]', 'Only Logged'); pg.locator('button[role="switch"]:visible').click(); pg.wait_for_timeout(200)
            if 'Save just the drink' in text(pg): tap(pg, 'Add drink', -1); check('a drink added without bottles lands on All drinks, where it is visible', 'Only Logged' in text(pg) and st('Only Logged') is None and 'Never Owned' in text(pg))
            else: check('the add-to-cellar switch was turned off in the test', False)
            ctx.close()

            # Delete a drink
            ctx, pg = fresh(b, width=390); opend(pg, 'Rated One'); bb = pg.locator('button:text-is("Delete"):visible').bounding_box(); pg.mouse.dblclick(bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2, delay=40); pg.wait_for_timeout(1200)
            check('a double tap on Delete deletes nothing', st('rt') is not None and 'cannot be undone' in heading(pg)); tap(pg, 'Cancel'); check('Cancel keeps the drink', st('rt') is not None and 'Delete drink' not in heading(pg))
            ctx.close(); ctx, pg = fresh(b); opend(pg, 'Rated One'); tap(pg, 'Delete'); opend(pg, 'Rack New'); check('desktop: the delete question does not carry over to another drink', 'Rack New' in heading(pg) and 'Delete drink' not in heading(pg))
            opend(pg, 'Rated One'); tap(pg, 'Delete'); tap(pg, 'Delete drink'); check('Delete drink deletes only that drink', st('rt') is None and st('rn') is not None and heading(pg) == ''); ctx.close()

            # ===== the two audits of 29 Dec 2026 =====
            def release(pg):
                faults['hold_save'] = False
                while held: held.pop(0).continue_()
                pg.wait_for_timeout(1200)
            LOCS = [{'id': 'wine-fridge', 'name': 'Wine Fridge', 'slots': ['A', 'B', 'C', 'D'], 'positionsPerRow': None}, {'id': 'rack', 'name': 'Rack', 'slots': ['R1', 'R2', 'R3', 'R4'], 'positionsPerRow': 6}]
            def wipe(locs=LOCS): call('POST', '/ops/delete-drinks', {'locations': locs}); held.clear()
            def where(): return {d['id']: sorted((s['location'], s['sublocation'], s['position'], s['quantity']) for s in d['stock'] if s['status'] == 'in_stock') for d in cellar()['drinks']}
            def slots(i): return [l for l in cellar()['settings']['locations'] if l['id'] == i][0]['slots']
            def openlocs(pg): nav(pg, 'Map'); pg.locator('button:visible').filter(has_text='Locations').first.click(); pg.wait_for_timeout(500)
            def aria(pg, l): pg.locator(f'button[aria-label="{l}"]:visible').first.click(); pg.wait_for_timeout(1000)
            def shelf(pg, old, new, wait=1200): i = pg.locator('input[aria-label="Shelf name"]:visible'); k = [x.input_value() for x in i.all()].index(old); i.nth(k).fill(new); i.nth(k).press('Tab'); pg.wait_for_timeout(wait)

            # -- shelves: delete, move, rename --
            wipe()
            for n in 'ABCD': put('f' + n, 'Fridge ' + n, [e('a', 1, sub=n)])
            for k in (1, 2, 3, 4): put(f'r{k}', f'Rack {k}', [e('a', 1, loc='rack', sub=f'R{k}', pos=5)])
            put('two', 'Two Shelves', [e('a', 1, sub='A'), e('b', 1, sub='B')]); w0 = where()
            ctx, pg = fresh(b, width=390); openlocs(pg); aria(pg, 'Move B up'); check('moving a shelf changes only the order: every bottle keeps its shelf', slots('wine-fridge') == ['B', 'A', 'C', 'D'] and where() == w0, str(where()))
            aria(pg, 'Delete R2'); check('deleting a shelf asks first and counts its bottles', 'Its 1 bottle will move to Unassigned' in text(pg) and slots('rack') == ['R1', 'R2', 'R3', 'R4']); tap(pg, 'Cancel'); check('Cancel keeps the shelf', slots('rack') == ['R1', 'R2', 'R3', 'R4'] and where() == w0)
            aria(pg, 'Delete R2'); tap(pg, 'Delete shelf'); want = {**w0, 'r2': [('unassigned', 'No shelf yet', None, 1)]}
            check('deleting a shelf moves only its own bottles, to Unassigned', slots('rack') == ['R1', 'R3', 'R4'] and where() == want, str(where()))
            shelf(pg, 'C', 'Cold'); want['fC'] = [('wine-fridge', 'Cold', None, 1)]; check('renaming a shelf takes its bottles along, and no others', slots('wine-fridge') == ['B', 'A', 'Cold', 'D'] and where() == want, str(where()))
            shelf(pg, 'Cold', ''); check('a cleared shelf name comes back and nothing moves', slots('wine-fridge') == ['B', 'A', 'Cold', 'D'] and where() == want and 'A shelf needs a name' in text(pg) and pg.locator('input[aria-label="Shelf name"]:visible').nth(2).input_value() == 'Cold')
            shelf(pg, 'Cold', 'a'); check('two shelves cannot have the same name', slots('wine-fridge') == ['B', 'A', 'Cold', 'D'] and 'already has a shelf called a' in text(pg))
            pos = pg.locator('input[aria-label="Positions per shelf"]:visible').nth(1); pos.fill('3'); pos.press('Tab'); pg.wait_for_timeout(700)
            check('fewer positions: asks before moving bottles', '3 bottles are in positions above 3' in text(pg) and where() == want, text(pg)[-600:]); tap(pg, 'Cancel'); check('Cancel puts the old number back', pos.input_value() == '6')
            pos.fill(''); pos.press('Tab'); pg.wait_for_timeout(700); tap(pg, 'Stop using them'); check('without numbered positions the bottles stay on their shelves', where()['r1'] == [('rack', 'R1', None, 1)] and where()['r4'] == [('rack', 'R4', None, 1)], str(where()))
            ln = pg.locator('input[aria-label="Location name"]:visible').first; ln.fill(' '); ln.press('Tab'); pg.wait_for_timeout(500); check('a cleared location name comes back', ln.input_value() == 'Wine Fridge' and cellar()['settings']['locations'][0]['name'] == 'Wine Fridge')
            tap(pg, 'Delete', 0); check('deleting a location asks once, with the bottle count', 'This deletes Wine Fridge and its shelves. Its 6 bottles will move to Unassigned.' in text(pg), text(pg)[:700]); tap(pg, 'Delete location'); check('deleting a location moves only its bottles', [l['id'] for l in cellar()['settings']['locations']] == ['rack'] and where()['fA'][0][0] == 'unassigned' and where()['r1'][0][0] == 'rack'); ctx.close()

            # -- shelf rename over many drinks: size limit, and a request that fails half way --
            wipe()
            for a in range(0, 60, 20): call('POST', '/drinks/bulk', {'items': [{'drink': {'id': f'm{i:02}', 'type': 'wine', 'name': f'Many {i:02}', 'review': 'x' * 2000, 'stock': [e('a', 1, sub='A')]}, 'version': None} for i in range(a, a + 20)]})
            ctx, pg = fresh(b, width=390); openlocs(pg); faults.update(fail_bulk=2, bulk_n=0); shelf(pg, 'A', 'Alpha', 2500); mid = Counter(v[0][1] for v in where().values())
            check('a rename that fails half way says so and offers Try again', 'not fully saved' in text(pg) and 0 < mid['Alpha'] < 60, str(mid)); faults['fail_bulk'] = 0; tap(pg, 'Try again'); pg.wait_for_timeout(2500)
            check('Try again finishes it: all 60 drinks with long reviews are renamed', Counter(v[0][1] for v in where().values()) == {'Alpha': 60} and slots('wine-fridge')[0] == 'Alpha', str(Counter(v[0][1] for v in where().values()))); ctx.close()

            # -- numbered positions: one bottle each --
            wipe(); put('o1', 'Occupant', [e('a', 1, loc='rack', sub='R1', pos=2)]); put('sp', 'Spare Three', [e('a', 3, sub='A')])
            for width in (390, 1200):
                ctx, pg = fresh(b, width=width); nm = f'Racked {width}'; pg.locator(":text-is('Add') >> visible=true").last.click() if width == 390 else pg.locator(":text-is('Add drink') >> visible=true").first.click(); pg.wait_for_timeout(400)
                pg.fill('input[placeholder="e.g. Château Margaux"]', nm); pg.locator('select:visible').first.select_option('rack'); pg.wait_for_timeout(200)
                check(f'{width}px: a numbered rack has no quantity box, and taken positions cannot be tapped', pg.locator('button[aria-label="Position 2, taken"]:visible').is_disabled() and 'How many?' not in pg.locator('main').inner_text())
                pg.locator('main button:text-is("Add drink"):visible').click(); pg.wait_for_timeout(300); check(f'{width}px: adding without a position explains itself', 'Tap a position for each bottle' in text(pg))
                a, c2 = (1, 3) if width == 390 else (4, 5); aria(pg, f'Position {a}'); aria(pg, f'Position {c2}'); pg.locator('main button:text-is("Add drink"):visible').click(); pg.wait_for_timeout(1300)
                got = [d for d in cellar()['drinks'] if d['name'] == nm][0]; check(f'{width}px: two positions tapped = two bottles, one in each', sorted((s['position'], s['quantity']) for s in got['stock']) == [(a, 1), (c2, 1)], str(got['stock'])); ctx.close()
            ctx, pg = fresh(b, width=390); opend(pg, 'Spare Three'); tap(pg, 'Move'); pg.locator('.detail-panel select:visible').first.select_option('rack'); pg.wait_for_timeout(200); pg.locator('.detail-panel select:visible').nth(1).select_option('R2'); pg.wait_for_timeout(200)
            for q in (1, 2, 3): aria(pg, f'Position {q}')
            check('moving 3 bottles: at most 3 positions can be picked', '3 of 3 picked: R2 (1, 2, 3)' in heading(pg) and pg.locator('button[aria-label="Position 4"]:visible').is_disabled()); aria(pg, 'Position 3'); check('and it says that the bottle without a position stays', 'The other one stays where it is' in heading(pg)); tap(pg, 'Move here')
            check('moving 2 of 3 to a rack: one bottle per position, one stays', where()['sp'] == [('rack', 'R2', 1, 1), ('rack', 'R2', 2, 1), ('wine-fridge', 'A', None, 1)], str(where()['sp']))
            tap(pg, '+ Add bottles'); pg.locator('.detail-panel select:visible').first.select_option('rack'); pg.wait_for_timeout(200); pg.locator('.detail-panel select:visible').nth(1).select_option('R2'); pg.wait_for_timeout(200); check('Add bottles: positions this drink already uses are taken too', pg.locator('button[aria-label="Position 1, taken"]:visible').is_disabled()); aria(pg, 'Position 6'); tap(pg, 'Add')
            check('Add bottles to a rack', ('rack', 'R2', 6, 1) in where()['sp']); tap(pg, '+ Add bottles'); pg.locator('.detail-panel input[type=number]:visible').fill('4'); tap(pg, 'Add'); check('Add bottles to an ordinary shelf: any number', ('wine-fridge', 'A', None, 4) in where()['sp'], str(where()['sp'])); ctx.close()
            # the server refuses this now, so data from before the rule is imitated on its way to the page
            check('the server refuses several bottles in one position', put('dx', 'Refused', [e('a', 3, loc='rack', sub='R4', pos=1)])[1] == {'error': 'position_taken'}); put('d1', 'Double One', [e('a', 3, loc='rack', sub='R4')]); faults['old_double'] = 'd1'; put('d2', 'Double Two', [e('a', 1, loc='rack', sub='R4', pos=1)])
            ctx, pg = fresh(b, width=390); nav(pg, 'Map'); t = text(pg); check('older data with several bottles in one position is flagged on the map, with every drink listed', 'Position 1 holds 4 bottles' in t and 'Double One (3)' in t and 'Double Two' in t, t[-500:])
            tap(pg, 'Double One (3)'); check('and on the drink page', 'Position 1 holds 4 bottles' in heading(pg)); tap(pg, 'Move'); [aria(pg, f'Position {q}') for q in (2, 3, 4)]; tap(pg, 'Move here'); check('Move spreads them out', where()['d1'] == [('rack', 'R4', q, 1) for q in (2, 3, 4)], str(where()['d1']))
            pg.locator('.det-back:visible').click(); pg.wait_for_timeout(400); check('and the flag is gone', 'holds' not in text(pg)); faults['old_double'] = None; ctx.close()

            # -- slow saves --
            wipe(); put('s1', 'Slow One', [e('a', 2, sub='A'), e('z', 1, 'finished', fin='2025-01-01')]); put('s2', 'Slow Two', [e('a', 1, sub='A')])
            ctx, pg = fresh(b, width=390); opend(pg, 'Slow One'); tap(pg, 'Mark finished'); faults['hold_save'] = True; tap(pg, 'Mark 1 finished')
            check('slow save: "Saving…" shows, the buttons are locked and nothing is asked yet', 'Saving…' in text(pg) and pg.locator('button:text-is("Mark finished"):visible').first.is_disabled() and 'HOW WAS IT?' not in heading(pg).upper(), heading(pg)[:200])
            tap(pg, 'Edit'); pg.fill('input[placeholder="Winery"]', 'Edited in time'); tap(pg, 'Save changes'); release(pg); pg.wait_for_timeout(1500); d = [x for x in cellar()['drinks'] if x['id'] == 's1'][0]
            check('editing before Mark finished has landed keeps both changes', d['producer'] == 'Edited in time' and sorted((s['status'], s['quantity']) for s in d['stock']) == [('finished', 1), ('finished', 1), ('in_stock', 1)], str(d['stock'])); ctx.close()
            ctx, pg = fresh(b, width=390); opend(pg, 'Slow One'); tap(pg, 'Mark finished'); faults['hold_save'] = True; tap(pg, 'Mark finished'); pg.locator('.det-back:visible').click(); pg.wait_for_timeout(300); opend(pg, 'Slow Two'); release(pg)
            check('a late save does not change which drink is open', heading(pg).count('Slow Two') >= 1 and 'Slow One' not in heading(pg)); ctx.close()
            ctx, pg = fresh(b, width=390); pg.locator(":text-is('Add') >> visible=true").last.click(); pg.fill('input[placeholder="e.g. Château Margaux"]', 'Once Only'); bb = pg.locator('main button:text-is("Add drink"):visible'); bb.scroll_into_view_if_needed(); bb = bb.bounding_box()
            faults['hold_save'] = True; pg.mouse.dblclick(bb['x'] + 40, bb['y'] + 20, delay=30); pg.wait_for_timeout(500); locked = pg.locator('button:text-is("Saving…"):visible').is_disabled(); release(pg)
            check('a double tap on Add drink adds one drink', locked and len([d for d in cellar()['drinks'] if d['name'] == 'Once Only']) == 1); check('and says it was added', 'Once Only added' in text(pg)); tap(pg, 'Open'); check('Open shows the new drink', 'Once Only' in heading(pg)); ctx.close()
            ctx, pg = fresh(b, width=390); pg.locator(":text-is('Add') >> visible=true").last.click(); pg.fill('input[placeholder="e.g. Château Margaux"]', 'Lost Reply'); faults['lose_reply'] = True; tap(pg, 'Add drink', -1); pg.wait_for_timeout(600); still = 'Add drink' in text(pg) and len([d for d in cellar()['drinks'] if d['name'] == 'Lost Reply']) == 1
            pg.locator('main button:text-is("Add drink"):visible').click(); pg.wait_for_timeout(1500); check('a save that worked but whose reply was lost: pressing Add again does not add a second drink', still and len([d for d in cellar()['drinks'] if d['name'] == 'Lost Reply']) == 1 and pg.locator('h1:text-is("Add drink"):visible').count() == 0); ctx.close()

            # -- another device changes the bottles while a form is open --
            ctx, pg = fresh(b, width=390); opend(pg, 'Slow Two'); tap(pg, 'Edit'); d = [x for x in cellar()['drinks'] if x['id'] == 's2'][0]; call('PUT', '/drinks/s2', {'drink': {**{k: v for k, v in d.items() if k != 'version'}, 'stock': [e('a', 7, sub='B')]}, 'version': d['version']})
            pg.fill('input[placeholder="Winery"]', 'Mine'); tap(pg, 'Save changes'); tap(pg, 'Save changes'); d = [x for x in cellar()['drinks'] if x['id'] == 's2'][0]; check('saving a form keeps bottle changes made on another device', d['producer'] == 'Mine' and d['stock'][0]['quantity'] == 7, str(d['stock'])); ctx.close()

            # -- unsaved text --
            ctx, pg = fresh(b, width=390); pg.locator(":text-is('Add') >> visible=true").last.click(); pg.fill('input[placeholder="e.g. Château Margaux"]', 'Half typed'); nav(pg, 'Map'); check('leaving a half-filled form asks first', 'Leave without saving?'.upper() in text(pg).upper()); tap(pg, 'Keep editing'); check('Keep editing keeps the text', pg.input_value('input[placeholder="e.g. Château Margaux"]') == 'Half typed')
            pg.go_back(); pg.wait_for_timeout(700); check('the phone Back button asks too', 'LEAVE WITHOUT SAVING?' in text(pg).upper()); pg.go_back(); pg.wait_for_timeout(700); check('Back again only closes the question', 'LEAVE WITHOUT SAVING?' not in text(pg).upper() and pg.input_value('input[placeholder="e.g. Château Margaux"]') == 'Half typed' and 'localhost' in pg.url)
            aria(pg, 'Close'); tap(pg, 'Leave'); check('Leave closes the form', pg.locator('h1:text-is("Add drink"):visible').count() == 0); ctx.close()
            ctx, pg = fresh(b, width=390); pg.locator(":text-is('Add') >> visible=true").last.click(); pg.fill('input[placeholder="e.g. Château Margaux"]', 'Bad Numbers'); pg.fill('input[placeholder="e.g. 2019"]', '20199'); tap(pg, 'Add drink', -1); check('an impossible vintage is refused with a reason', 'Vintage must be a year' in text(pg)); ctx.close()

            # -- search --
            wipe(); put('q1', 'Château Margaux', [e('a', 1, sub='A')], year=2018, producer='Château Margaux'); put('q2', 'Grange', [e('a', 1, sub='B')], year=2020, producer='Penfolds'); put('q3', 'Dom Pérignon', [], producer='Moët')
            ctx, pg = fresh(b, width=390)
            for q, want in (('chateau', 'Château Margaux'), ('penfolds 2020', 'Grange'), ('moet', 'Dom Pérignon'), ('wine fridge b', 'Grange')):
                pg.fill('input[placeholder^="Search"]', q); pg.wait_for_timeout(250); t = text(pg); check(f'search "{q}" finds {want}', want in t and sum(n in t for n in ('Château Margaux', 'Grange', 'Dom Pérignon')) == 1, t[:200])
            ctx.close()

            # ===== second round of audits, 29 Dec 2026 =====
            def named(n): return [d for d in cellar()['drinks'] if d['name'] == n]
            def sel(pg, i, v): pg.locator('.detail-panel select:visible').nth(i).select_option(v); pg.wait_for_timeout(250)
            def seen_box(pg, l): x = pg.locator(l).first.bounding_box(); return x and x['y'] >= 0 and x['y'] + x['height'] <= pg.viewport_size['height']
            BIG = [{'id': 'wine-fridge', 'name': 'Wine Fridge', 'slots': ['A', 'B'], 'positionsPerRow': None}, {'id': 'rack', 'name': 'Rack', 'slots': ['R1', 'R2'], 'positionsPerRow': 48}]

            # -- picks are kept when switching shelf --
            wipe(BIG); ctx, pg = fresh(b, width=390); pg.locator(":text-is('Add') >> visible=true").last.click(); pg.fill('input[placeholder="e.g. Château Margaux"]', 'Six Pack'); pg.locator('select:visible').first.select_option('rack'); pg.wait_for_timeout(200)
            for q in (4, 5, 6, 48): aria(pg, f'Position {q}')
            pg.locator('select:visible').nth(1).select_option('R2'); pg.wait_for_timeout(200); aria(pg, 'Position 1'); aria(pg, 'Position 2'); t = text(pg)
            check('switching shelf keeps the picked positions, with a running total', '6 bottles: R1 (4, 5, 6, 48), R2 (1, 2)' in t and pg.locator('button[aria-label="Position 49"]').count() == 0, t[-700:])
            pg.locator('main button:text-is("Add drink"):visible').click(); pg.wait_for_timeout(1300); six = named('Six Pack')[0]
            check('one Add saves bottles on two shelves', sorted((s['sublocation'], s['position'], s['quantity']) for s in six['stock']) == [('R1', 4, 1), ('R1', 5, 1), ('R1', 6, 1), ('R1', 48, 1), ('R2', 1, 1), ('R2', 2, 1)], str(six['stock']))
            opend(pg, 'Six Pack') if heading(pg) == '' else None; h = heading(pg); check('the drink page shows one block per shelf', pg.locator('.detail-panel button:text-is("Move"):visible').count() == 2 and 'positions 4 to 6, 48' in h and 'positions 1, 2' in h, h[:500])

            # -- several bottles at once --
            tap(pg, 'Mark finished'); tap(pg, 'Mark finished'); check('finishing without choosing bottles explains itself', 'Tap the bottles first' in heading(pg) and len(named('Six Pack')[0]['stock']) == 6)
            aria(pg, 'Bottle in position 4'); aria(pg, 'Bottle in position 5'); tap(pg, 'Mark 2 finished'); s6 = named('Six Pack')[0]['stock']; check('two bottles finished in one go, the right two', sorted(s['position'] for s in s6 if s['status'] == 'finished') == [4, 5] and len(s6) == 6, str(s6))
            check('"How was it?" is on the screen without scrolling, and the rating button stays', seen_box(pg, '.detail-panel :text-is("How was it?")') and pg.locator('.detail-panel button:text-is("Add rating"):visible').count() == 2, heading(pg)[:300]); tap(pg, 'Not now')
            check('finished bottles of one day and place are one line', pg.locator('.detail-panel button:text-is("Put back"):visible').count() == 1 and 'positions 4, 5' in heading(pg))
            tap(pg, 'Put back'); tap(pg, '+'); tap(pg, 'Put back'); s6 = named('Six Pack')[0]['stock']; check('both go back to their own positions', sorted((s['sublocation'], s['position'], s['status']) for s in s6) == [('R1', 4, 'in_stock'), ('R1', 5, 'in_stock'), ('R1', 6, 'in_stock'), ('R1', 48, 'in_stock'), ('R2', 1, 'in_stock'), ('R2', 2, 'in_stock')], str(s6))
            tap(pg, 'Move'); pg.locator('.detail-panel button:text-is("All"):visible').click(); sel(pg, 0, 'wine-fridge'); tap(pg, 'Move here'); w = where()[six['id']]; check('moving a whole rack shelf to an ordinary shelf', w == [('rack', 'R2', 1, 1), ('rack', 'R2', 2, 1), ('wine-fridge', 'A', None, 4)], str(w))
            tap(pg, 'Remove'); aria(pg, 'Bottle in position 2'); tap(pg, 'Remove 1 bottle'); w = where()[six['id']]; check('removing one bottle of a rack shelf', w == [('rack', 'R2', 1, 1), ('wine-fridge', 'A', None, 4)], str(w)); ctx.close()
            put('bare', 'No Slot', [e('a', 1, loc='rack', sub='R1')]); ctx, pg = fresh(b, width=390); opend(pg, 'No Slot'); check('a rack bottle without a position is flagged', 'No position yet. Tap Move to pick one.' in heading(pg)); tap(pg, 'Move'); aria(pg, 'Position 7'); tap(pg, 'Move here'); check('and Move gives it one', where()['bare'] == [('rack', 'R1', 7, 1)] and 'No position yet' not in heading(pg))

            # -- another device takes the position first --
            tap(pg, 'Move'); aria(pg, 'Position 9'); put('fast', 'Faster', [e('a', 1, loc='rack', sub='R1', pos=9)]); tap(pg, 'Move here')
            check('a position taken on another device meanwhile: refused and explained, nothing doubled', 'already holds a bottle' in text(pg) and where()['bare'] == [('rack', 'R1', 7, 1)] and where()['fast'] == [('rack', 'R1', 9, 1)], text(pg)[-300:])
            tap(pg, 'Move'); check('and the position now shows as taken', pg.locator('button[aria-label="Position 9, taken"]:visible').count() == 1); aria(pg, 'Position 10'); tap(pg, 'Move here'); check('the next save works, and the old message is gone', where()['bare'] == [('rack', 'R1', 10, 1)] and 'Not saved' not in text(pg)); ctx.close()
            ctx, pg = fresh(b, width=390); pg.locator(":text-is('Add') >> visible=true").last.click(); pg.fill('input[placeholder="e.g. Château Margaux"]', 'Late Form'); pg.locator('select:visible').first.select_option('rack'); pg.wait_for_timeout(200); aria(pg, 'Position 20'); put('fast2', 'Faster Two', [e('a', 1, loc='rack', sub='R1', pos=20)]); pg.locator('main button:text-is("Add drink"):visible').click(); pg.wait_for_timeout(1300)
            check('the same while adding a drink: the form stays with what was typed', 'already holds a bottle' in text(pg) and pg.input_value('input[placeholder="e.g. Château Margaux"]') == 'Late Form' and not named('Late Form'), text(pg)[-300:])
            m = pg.locator('[role="alert"]:visible').first.bounding_box(); save = pg.locator('main button:text-is("Add drink"):visible').bounding_box(); check('the message does not cover the Add button', m['y'] + m['height'] <= save['y'] or m['y'] >= save['y'] + save['height'], f'{m} {save}')
            aria(pg, 'Position 20') if pg.locator('button[aria-label="Position 20"]:visible').count() else None; aria(pg, 'Position 21'); pg.locator('main button:text-is("Add drink"):visible').click(); pg.wait_for_timeout(1300); check('picking another position then adds it once', len(named('Late Form')) == 1 and where()[named('Late Form')[0]['id']] == [('rack', 'R1', 21, 1)], str(where())); ctx.close()

            # -- an old "Not saved" goes away --
            ctx, pg = fresh(b, width=390); opend(pg, 'Six Pack'); faults['put_drinks_abort'] = 1; tap(pg, '+ Add bottles'); tap(pg, 'Add'); said = 'Not saved' in text(pg)
            if not pg.locator('button:text-is("Add"):visible').count(): tap(pg, '+ Add bottles')
            pg.locator('.detail-panel button:text-is("Add"):visible').first.click(); pg.wait_for_timeout(1000); check('"Not saved" disappears once a later save works', said and 'Not saved' not in text(pg), text(pg)[-300:]); ctx.close()

            # -- Locations --
            wipe(BIG); [put(f'z{k}', f'Zed {k}', [e('a', 1, loc='rack', sub='R1', pos=k)]) for k in (40, 41)]
            ctx, pg = fresh(b, width=390); openlocs(pg); pos = pg.locator('input[aria-label="Positions per shelf"]:visible').nth(1); pos.fill('49'); pos.press('Tab'); pg.wait_for_timeout(500); check('more than 48 positions is refused', 'from 1 to 48' in text(pg) and pos.input_value() == '48')
            pos.fill('12'); pos.press('Tab'); pg.wait_for_timeout(600); check('the question about fewer positions is on the screen', seen_box(pg, ':text-is("Use fewer positions?")') and seen_box(pg, 'button:text-is("Move 2 bottles")')); tap(pg, 'Cancel')
            n = pg.locator('input[aria-label="Shelf name"]:visible').nth(0); n.fill('Alpha'); faults['hold_save'] = True; pg.locator('button[aria-label="Move B up"]:visible').click(); pg.wait_for_timeout(300); release(pg); pg.wait_for_timeout(1500)
            check('the first tap after renaming a shelf counts', slots('wine-fridge') == ['B', 'Alpha'], str(slots('wine-fridge')))
            n = pg.locator('input[aria-label="Shelf name"]:visible').nth(1); n.fill('Typed'); pg.go_back(); pg.wait_for_timeout(2000); check('a name still being typed is saved when you go back', slots('wine-fridge') == ['B', 'Typed'], str(slots('wine-fridge'))); ctx.close()

            # -- a drink you already have --
            wipe(BIG); put('gr', 'Penfolds Grange', [e('a', 1, sub='A')], producer='Penfolds', year=2020)
            def newdrink(pg, name, year=None, price=None, producer=None):
                pg.locator(":text-is('Add') >> visible=true").last.click(); pg.fill('input[placeholder="e.g. Château Margaux"]', name)
                if producer: pg.fill('input[placeholder="Winery"]', producer)
                if year: pg.fill('input[placeholder="e.g. 2019"]', year)
                if price is not None: pg.fill('input[placeholder="Per bottle"]', price)
            def grange(): return [d for d in cellar()['drinks'] if 'grange' in d['name'].lower() and d.get('year') == 2020]
            ctx, pg = fresh(b, width=390); newdrink(pg, 'penfolds grange', '2020', '850'); tap(pg, 'Add drink', -1); g = grange()
            check('a drink you already have: the bottle is added to it, blanks are filled in, and it says so', len(g) == 1 and sum(s['quantity'] for s in g[0]['stock']) == 2 and g[0]['price_cents'] == 85000 and g[0]['name'] == 'Penfolds Grange' and 'You already had Penfolds Grange 2020. 1 bottle added to it.' in text(pg) and 'Penfolds Grange' in heading(pg), str(g)[:500]); ctx.close()
            for answer in ('Same drink', 'Save as a new drink'):
                ctx, pg = fresh(b, width=390); newdrink(pg, 'Penfolds Grange', '2020', '900'); tap(pg, 'Add drink', -1)
                asked = 'already saved with a different price' in text(pg); tap(pg, answer); g = grange()
                check(f'the same drink at a different price: asks, and "{answer}" does that', asked and ((len(g) == 1 and sum(s['quantity'] for s in g[0]['stock']) == 3 and g[0]['price_cents'] == 85000) if answer == 'Same drink' else sorted(d['price_cents'] for d in g) == [85000, 90000]), str(g)[:500]); ctx.close()
            ctx, pg = fresh(b, width=390); pg.locator(":text-is('Add') >> visible=true").last.click(); pg.fill('input[placeholder="e.g. Château Margaux"]', 'Penfolds Grange'); pg.fill('input[placeholder="e.g. 2019"]', '2019'); tap(pg, 'Add drink', -1); check('another vintage is another drink: no question', len(cellar()['drinks']) == 3); ctx.close()

            # -- code audit: shared data, slow and failing connections --
            def edit_elsewhere(i, **k): d = [x for x in cellar()['drinks'] if x['id'] == i][0]; call('PUT', '/drinks/' + i, {'drink': {**{a: v for a, v in d.items() if a != 'version'}, **k}, 'version': d['version']})
            wipe(BIG); put('n1', 'Stranded', [e('a', 1, sub='A')]); put('n2', 'Other', [e('a', 1, sub='A')])
            ctx, pg = fresh(b, width=390); openlocs(pg); edit_elsewhere('n1', review='from the phone'); shelf(pg, 'A', 'Alpha', 2500)
            check('renaming a shelf after another device changed a drink on it: the bottles come along', where() == {'n1': [('wine-fridge', 'Alpha', None, 1)], 'n2': [('wine-fridge', 'Alpha', None, 1)]} and slots('wine-fridge') == ['Alpha', 'B'], str(where()))
            for label, act_, want in (('+ Add shelf', lambda: tap(pg, '+ Add shelf'), ['Alpha', 'B', 'Shelf 3']), ('move', lambda: aria(pg, 'Move Shelf 3 up'), ['Alpha', 'Shelf 3', 'B']), ('rename', lambda: shelf(pg, 'B', 'Beta'), ['Alpha', 'Shelf 3', 'Beta'])):
                faults['lose_settings'] = True; act_(); offered = pg.locator('button:text-is("Try again"):visible').count(); tap(pg, 'Try again'); pg.wait_for_timeout(1200)
                check(f'a lost reply, then Try again: done once ({label})', offered == 1 and slots('wine-fridge') == want, str(slots('wine-fridge')))
            pos = pg.locator('input[aria-label="Positions per shelf"]:visible').nth(1); faults['put_settings_abort'] = 1; pos.fill('6'); pos.press('Tab'); pg.wait_for_timeout(700); was = pg.locator('button:text-is("Try again"):visible').count(); pos.fill('8'); pos.press('Tab'); pg.wait_for_timeout(1000)
            check('an old Try again goes away after a newer change, so it cannot undo it', was == 1 and pg.locator('button:text-is("Try again"):visible').count() == 0 and [l['positionsPerRow'] for l in cellar()['settings']['locations'] if l['id'] == 'rack'] == [8])
            faults['hold_save'] = True; shelf(pg, 'Alpha', 'A1', 200); i = pg.locator('input[aria-label="Shelf name"]:visible').nth(2); i.click(); i.fill('Half ty'); release(pg); pg.wait_for_timeout(1000)
            check('typing in one box is not wiped when the save of another finishes', i.input_value() == 'Half ty', i.input_value()); i.press('Tab'); pg.wait_for_timeout(1200); check('and both names are saved', slots('wine-fridge') == ['A1', 'Shelf 3', 'Half ty'], str(slots('wine-fridge'))); ctx.close()

            wipe(BIG); put('m1', 'Mover', [e('a', 1, sub='A')]); put('m2', 'Beta Drink', [e('a', 1, sub='B')])
            ctx, pg = fresh(b, width=390); opend(pg, 'Mover'); tap(pg, 'Move'); sel(pg, 0, 'rack'); aria(pg, 'Position 1'); faults['hold_save'] = True; tap(pg, 'Move here'); pg.locator('.det-back:visible').click(); pg.wait_for_timeout(300); newdrink(pg, 'Second In'); pg.locator('select:visible').first.select_option('rack'); pg.wait_for_timeout(200); aria(pg, 'Position 1'); pg.locator('main button:text-is("Add drink"):visible').click(); pg.wait_for_timeout(300); release(pg); pg.wait_for_timeout(1200)
            check('two quick saves into the same position: only the first gets it, the form explains', where()['m1'] == [('rack', 'R1', 1, 1)] and not named('Second In') and 'was just taken' in text(pg), str(where())); ctx.close()
            ctx, pg = fresh(b, width=390); opend(pg, 'Mover'); tap(pg, 'Edit'); pg.fill('input[placeholder="Winery"]', 'Slowly'); faults['hold_save'] = True; tap(pg, 'Save changes'); aria(pg, 'Close'); tap(pg, 'Leave'); pg.locator('.det-back:visible').click(); pg.wait_for_timeout(300); opend(pg, 'Beta Drink'); release(pg)
            check('a slow form save does not pull you away from the drink you opened since', 'Beta Drink' in heading(pg) and 'Mover' not in heading(pg) and named('Mover')[0]['producer'] == 'Slowly', heading(pg)[:120]); ctx.close()
            ctx, pg = fresh(b, width=390); opend(pg, 'Mover'); tap(pg, 'Edit'); pg.fill('input[placeholder="Winery"]', 'Asked'); faults['hold_save'] = True; tap(pg, 'Save changes'); aria(pg, 'Close'); up = 'LEAVE WITHOUT SAVING?' in text(pg).upper(); release(pg); check('"Leave without saving?" closes by itself once the save has worked', up and 'LEAVE WITHOUT SAVING?' not in text(pg).upper() and 'Mover' in heading(pg)); ctx.close()
            ctx, pg = fresh(b, width=390); nav(pg, 'Settings') if pg.locator(":text-is('Settings') >> visible=true").count() else pg.locator('button[aria-label="Settings"]:visible').first.click(); pg.wait_for_timeout(500); faults['put_settings_abort'] = 1; lab = pg.locator('input[aria-label="Label"]:visible').first; lab.fill('Nice'); pg.wait_for_timeout(1200); msg = 'Settings are not saved yet' in text(pg)
            openlocs(pg); tap(pg, '+ Add shelf'); nav(pg, 'Cellar'); opend(pg, 'Mover'); free = not pg.locator('button:text-is("Move"):visible').first.is_disabled(); pg.wait_for_timeout(5500); s0 = cellar()['settings']
            check('a rating label that is being tried again locks nothing, and both it and the shelf are saved', msg and free and s0['scale'][0][1] == 'Nice' and len(slots('wine-fridge')) == 3 and 'Settings are not saved yet' not in text(pg), str(s0)[:300]); ctx.close()
            ctx, pg = fresh(b, width=390); newdrink(pg, 'Changed Mind', '12', '0'); pg.locator('button:visible').filter(has_text='Whisky').last.click(); pg.wait_for_timeout(200); pg.locator('main button:text-is("Add drink"):visible').click(); pg.wait_for_timeout(1300); n = named('Changed Mind')
            check('switching to whisky ignores the hidden vintage box, and a price of 0 is kept', len(n) == 1 and n[0]['type'] == 'whisky' and not n[0].get('year') and n[0]['price_cents'] == 0, str(n)); opend(pg, 'Changed Mind') if heading(pg) == '' else None; tap(pg, 'Edit'); tap(pg, 'Save changes'); check('editing a drink that cost 0 keeps the price', named('Changed Mind')[0]['price_cents'] == 0); ctx.close()

            # -- notes in search, keyboard focus --
            put('gz', 'Grange Two', [e('a', 1, sub='A')]); put('nt', 'Noted', [e('a', 1, sub='B')], review='Bought for the wedding', tastingNotes={'nose': 'tobacco leaf', 'palate': '', 'finish': ''}); ctx, pg = fresh(b)
            for q in ('wedding', 'tobacco'): pg.fill('input[placeholder^="Search"]', q); pg.wait_for_timeout(250); check(f'search finds a word in the notes ({q})', 'Noted' in text(pg) and 'Grange' not in text(pg))
            opend(pg, 'Noted'); check('opening a drink puts the keyboard inside it', pg.evaluate("()=>document.querySelector('.detail-panel').contains(document.activeElement)")); ctx.close()

            # ===== import from a file =====
            def fl(name, buf): return {'name': name, 'mimeType': 'application/json', 'buffer': buf if isinstance(buf, bytes) else json.dumps(buf).encode()}
            def openimport(pg): pg.locator('button[title="Settings"]:visible').first.click(); pg.wait_for_timeout(400); tap(pg, 'Import from a file')
            def give(pg, data): pg.set_input_files('input[type=file]', fl('x.json', data)); pg.wait_for_timeout(500)
            def pick(pg, t): pg.locator('button[role="radio"]:visible').filter(has_text=t).first.click(); pg.wait_for_timeout(450)
            def savecopy(pg):
                with pg.expect_download() as dl: pg.locator('button:text-is("Save a copy"):visible').click()
                pg.wait_for_timeout(300); return json.load(open(dl.value.path(), encoding='utf-8'))
            def confirm(pg, starts): b_ = pg.locator('button:visible').filter(has_text=starts).last; b_.click(); pg.wait_for_timeout(1500)
            def plainc(): c = cellar(); return sorted([{k: v for k, v in d.items() if k != 'version' and v not in ('', None, False, 'red', 'other', {'nose': '', 'palate': '', 'finish': ''})} for d in c['drinks']], key=lambda d: d['id']), c['settings']['locations']
            def w(i, name, stock, **k): return {'id': i, 'type': 'wine', 'name': name, 'producer': '', 'stock': stock, **k}
            HOME = [{'id': 'wine-fridge', 'name': 'Wine Fridge', 'slots': ['A', 'B'], 'positionsPerRow': None}, {'id': 'rack', 'name': 'Rack', 'slots': ['R1'], 'positionsPerRow': 6}]
            DAD = {'app': 'My Cellar', 'format': 1, 'cellar': 'dads', 'from': 'Dad', 'exportedAt': '2026-12-01T00:00:00Z', 'scale': [[1, 'Bah']], 'locations': [{'id': 'wine-fridge', 'name': 'Wine Fridge', 'slots': ['A', 'Z'], 'positionsPerRow': None}, {'id': 'g', 'name': 'Garage', 'slots': ['One'], 'positionsPerRow': 8}],
                   'drinks': [w('1', 'grange', [e('a', 2, sub='A'), e('b', 1, loc='g', sub='One', pos=3)], year=2020, rating=88, review='Too heavy'), w('2', 'Dads Own', [e('a', 1, loc='g', sub='One', pos=4)], rating=70), w('3', 'Long Gone', [e('a', 1, 'finished', fin='2025-01-01')])]}
            def home():
                wipe(HOME); put('gr', 'Grange', [e('a', 1, sub='A')], year=2020, rating=95, review='Superb'); put('ot', 'Other', [e('a', 1, loc='rack', sub='R1', pos=3)])
            home(); before = plainc()
            for width in (390, 1200):
                home(); ctx, pg = fresh(b, width=width); openimport(pg)
                give(pg, b'not json'); check(f'{width}px import: a file that is not one of ours is refused with a reason', 'cannot be read' in text(pg) and 'Whose cellar' not in text(pg))
                give(pg, DAD); check(f'{width}px import: the file is described, and the first question is whose it is', "Dad's file" in text(pg) and '3 drinks, 4 bottles, 2 locations' in text(pg) and 'Whose cellar is this?' in text(pg) and 'What will happen' not in text(pg), text(pg)[-600:])
                pick(pg, "Someone else's"); pick(pg, 'Yes, their bottles'); pick(pg, 'Copy their locations'); check(f'{width}px import: a drink you both have must be answered before the summary shows', 'You both have 1 of these drinks' in text(pg) and 'What will happen' not in text(pg))
                pick(pg, 'No, they are extra'); t = text(pg); check(f'{width}px import: the summary says what will happen', '1 new drink.' in t and '4 bottles:' in t and '2 in Garage, a new location' in t and '2 in Wine Fridge (2), a new location' in t and '2 of 3 ticked' in t, t[-900:])
                check(f'{width}px import: nothing can be confirmed before a copy is saved', pg.locator('button:visible').filter(has_text='Add 1 drink and 4 bottles').is_disabled()); pg.locator('label:visible').filter(has_text='Include their ratings').click(); cp = savecopy(pg); confirm(pg, 'Add 1 drink')
                g = named('Grange')[0]; check(f'{width}px import: bottles added, my rating and review untouched, theirs in their own box', g['rating'] == 95 and g['review'] == 'Superb' and sum(x['quantity'] for x in g['stock']) == 4 and g['importedNotes'][0]['review'] == 'Too heavy' and '1 drink and 4 bottles added' in text(pg), str(g)[:600])
                pg.locator(":text('Grange') >> visible=true").first.click(); pg.wait_for_timeout(300); tap(pg, 'Open'); h = heading(pg); check(f'{width}px import: the drink page shows them apart', "DAD'S NOTES" in h.upper() and 'Rated 88' in h and '"Superb"' in h, h[:800])
                tap(pg, 'Edit'); pg.fill('input[placeholder="Winery"]', 'Penfolds'); tap(pg, 'Save changes'); check(f'{width}px import: editing the drink keeps their notes', len(named('Grange')[0].get('importedNotes', [])) == 1 and named('Grange')[0]['producer'] == 'Penfolds')
                tap(pg, 'Remove these notes'); tap(pg, 'Remove notes'); g = named('Grange')[0]; check(f'{width}px import: their notes can be removed, mine stay', not g.get('importedNotes') and g['rating'] == 95 and "DAD'S NOTES" not in heading(pg).upper())
                pg.locator('.det-back:visible, .det-close:visible').first.click(); pg.wait_for_timeout(300); openimport(pg); give(pg, DAD); pick(pg, "Someone else's"); pick(pg, 'Yes, their bottles'); pick(pg, 'Copy their locations'); t = text(pg); check(f'{width}px import: the same file again adds nothing', 'Nothing to add' in t and 'imported them before' in t and 'First, save a copy' not in t, t[-500:])
                give(pg, cp); pick(pg, 'Mine'); check(f'{width}px import: the copy is recognised as mine', 'This file was saved from your cellar' in text(pg)); pick(pg, 'Replace everything'); savecopy(pg); btn_ = pg.locator('button:visible').filter(has_text='Replace my cellar').last; dis = btn_.is_disabled(); pg.fill('input[placeholder="REPLACE"]', 'replace'); pg.wait_for_timeout(200); btn_.click(); pg.wait_for_timeout(1500)
                check(f'{width}px import: replacing with the copy undoes the import exactly', dis and plainc() == before and 'Your cellar was replaced with the file' in text(pg), str(plainc())[:500]); ctx.close()

            # the name shown with their notes can be changed, or left empty
            for name, title in (('Papa', "PAPA'S NOTES"), ('', 'IMPORTED NOTES')):
                home(); ctx, pg = fresh(b, width=390); openimport(pg); give(pg, DAD); pick(pg, "Someone else's"); pick(pg, 'No, I just want'); none = pg.locator('input[placeholder="For example Dad"]').count(); pg.locator('label:visible').filter(has_text='Include their ratings').click(); pg.wait_for_timeout(200); box = pg.locator('input[placeholder="For example Dad"]'); was = box.input_value(); box.fill(name); pg.wait_for_timeout(200); savecopy(pg); confirm(pg, 'Add 2 drinks')
                pg.locator(":text('Grange') >> visible=true").first.click(); pg.wait_for_timeout(300); tap(pg, 'Open'); h = heading(pg).upper(); check(f'import: their notes can be given another name ({name or "empty"})', none == 0 and was == 'Dad' and title in h and "DAD'S" not in h, h[:700]); ctx.close()
            # just the list; ticks
            home(); ctx, pg = fresh(b, width=390); openimport(pg); give(pg, DAD); pick(pg, "Someone else's"); pick(pg, 'No, I just want'); check('import, just the list: no location or bottle questions', 'Where do the bottles go?' not in text(pg) and 'You both have' not in text(pg) and '3 of 3 ticked' in text(pg)); pg.locator('button:visible').filter(has_text='Choose drinks').click(); pg.wait_for_timeout(200); t = text(pg); t = t[t.index('Choose drinks'):]; check('import, just the list: no bottle counts in the list', 'bottle' not in t[:t.index('What will happen')].lower(), t[:400]); pg.locator('button:visible').filter(has_text='Choose drinks').click()
            pg.locator('button:visible').filter(has_text='Choose drinks').click(); pg.wait_for_timeout(200); pg.locator('label:visible').filter(has_text='Dads Own').click(); pg.wait_for_timeout(300); savecopy(pg); confirm(pg, 'Add 1 drink'); check('import, just the list: only the ticked drinks, without bottles', len(named('Long Gone')) == 1 and named('Long Gone')[0]['stock'] == [] and not named('Dads Own') and cellar()['settings']['locations'] == HOME); ctx.close()
            # choose for each location
            home(); ctx, pg = fresh(b, width=390); openimport(pg); give(pg, DAD); pick(pg, "Someone else's"); pick(pg, 'Yes, their bottles'); pick(pg, 'Choose for each location'); pg.locator('select:visible').nth(0).select_option('wine-fridge'); pg.locator('select:visible').nth(1).select_option('rack'); pg.wait_for_timeout(200); check('import, choosing for each location: a rack with positions says when they are picked', 'pick each position after the import' in text(pg)); t = text(pg); check('and the summary counts them, free slot or not', '2 bottles will show "No position yet"' in t or 'What will happen' not in t, t[-500:]); pg.locator('select:visible').nth(1).select_option('unassigned'); pg.wait_for_timeout(200); check('and an ordinary location does not', 'pick each position after the import' not in text(pg)); pick(pg, 'No, they are extra'); savecopy(pg); confirm(pg, 'Add 1 drink')
            check('import, choosing for each location', where()['gr'] == [('unassigned', 'No shelf yet', None, 1), ('wine-fridge', 'A', None, 3)] and cellar()['settings']['locations'] == HOME, str(where())); ctx.close()
            home(); ctx, pg = fresh(b, width=390); openimport(pg); free = json.loads(json.dumps(DAD)); free['locations'][1]['slots'] = ['R1']; [x.update(sublocation='R1') for d in free['drinks'] for x in d['stock'] if x['location'] == 'g']; give(pg, free); pick(pg, "Someone else's"); pick(pg, 'Yes, their bottles'); pick(pg, 'Choose for each location'); pg.locator('select:visible').nth(1).select_option('rack'); pg.wait_for_timeout(200); pick(pg, 'No, they are extra'); t = text(pg); savecopy(pg); confirm(pg, 'Add 1 drink')
            check('import into my own rack: no bottle gets a slot by itself, even a free one', '2 bottles will show "No position yet"' in t and where()[named('Dads Own')[0]['id']] == [('rack', 'R1', None, 1)] and where()['ot'] == [('rack', 'R1', 3, 1)], str(where()))
            ctx.close()
            # bring back missing
            home(); ctx, pg = fresh(b, width=390); openimport(pg); pg.go_back(); pg.wait_for_timeout(400); check('import: the phone Back button returns to Settings', 'My rating labels' in text(pg)); tap(pg, 'Import from a file'); mine = {'app': 'My Cellar', 'format': 1, 'cellar': 'other-account', 'locations': HOME, 'drinks': [w('gr', 'Grange', [e('a', 9, sub='B')], year=2020, rating=1), w('lost', 'Lost One', [e('a', 1, loc='rack', sub='R1', pos=3), e('b', 1, 'finished', fin='2025-02-02')], rating=77, review='mine'), w('drunk', 'Drunk One', [e('a', 2, 'finished', fin='2025-03-03')], rating=88)]}
            give(pg, mine); pick(pg, 'Mine'); pick(pg, 'Bring back missing'); pg.locator('button:visible').filter(has_text='Choose drinks').click(); pg.wait_for_timeout(200); t = text(pg); check('import, bring back missing: a drink with only finished bottles is listed as finished', '2 finished' in t and '1 bottle · 1 finished' in t and '3 bottles on your finished list' in t, t[-900:]); savecopy(pg); confirm(pg, 'Bring back 2 drinks'); dk = named('Drunk One')[0]; check('and comes back on the finished list, with its rating', dk['rating'] == 88 and [(x['status'], x['quantity'], x['dateFinished']) for x in dk['stock']] == [('finished', 2, '2025-03-03')], str(dk)); l1 = named('Lost One')[0]; check('import, bring back missing: only the lost drink, with rating and finished list; a taken position is not doubled', l1['rating'] == 77 and l1['review'] == 'mine' and len(l1['stock']) == 2 and where()['lost'] == [('rack', 'R1', None, 1)] and where()['gr'] == [('wine-fridge', 'A', None, 1)] and named('Grange')[0]['rating'] == 95, str(cellar()['drinks'])[:600]); ctx.close()
            # an empty cellar needs no copy and no phrase; more than 50 drinks; old file
            wipe([]); ctx, pg = fresh(b, width=390); openimport(pg); old = {'drinks': [w(f'o{i}', f'Old {i}', [e('a', 1, loc='wine-rack', sub='Row 2', pos=1)], price=12.5, review='r' * 900) for i in range(130)]}
            give(pg, old); check('import: an old file with many bottles in one position says how it is tidied', '129 bottles shared a position' in text(pg), text(pg)[-600:]); pick(pg, 'Mine'); pick(pg, 'Replace everything'); check('import into an empty cellar: no copy or phrase needed', 'First, save a copy' not in text(pg)); confirm(pg, 'Replace my cellar'); c = cellar()
            check('import: 130 drinks in one go, prices in cents, standard locations', len(c['drinks']) == 130 and all(d['price_cents'] == 1250 for d in c['drinks']) and len(c['settings']['locations']) == 5 and sum(1 for d in c['drinks'] for x in d['stock'] if x['position'] == 1) == 1); ctx.close()
            # connection and other devices
            for fault, said, done in (('drop', 'Nothing was imported', False), ('lost', 'added', True)):
                home(); ctx, pg = fresh(b, width=390); openimport(pg); give(pg, DAD); pick(pg, "Someone else's"); pick(pg, 'Yes, their bottles'); pick(pg, 'Copy their locations'); pick(pg, 'No, they are extra'); savecopy(pg); faults['import_fault'] = fault; confirm(pg, 'Add 1 drink'); pg.wait_for_timeout(600)
                check(f'import, connection {"fails" if fault == "drop" else "lost after it was saved"}: all or nothing, and the message is right', said in text(pg) and (len(named('Dads Own')) == 1) == done and (done or plainc() == before), text(pg)[-300:])
                if not done: savecopy(pg); confirm(pg, 'Add 1 drink'); check('import: trying again then works, once', len(named('Dads Own')) == 1 and sum(x['quantity'] for x in named('Grange')[0]['stock']) == 4)
                ctx.close()
            home(); ctx, pg = fresh(b, width=390); openimport(pg); give(pg, DAD); pick(pg, "Someone else's"); pick(pg, 'Yes, their bottles'); pick(pg, 'Copy their locations'); pick(pg, 'No, they are extra'); savecopy(pg); put('late', 'Dads Own', [e('a', 1, sub='B')]); confirm(pg, 'Add 1 drink'); t = text(pg)
            check('import: something changed on another device meanwhile: nothing is saved and the summary is made again', 'Your cellar changed since the summary' in t and len(named('Dads Own')) == 1 and sum(x['quantity'] for x in named('Grange')[0]['stock']) == 1 and 'You both have 2 of these drinks' in t, t[-600:]); ctx.close()

            # -- the logo inside the app: loaded, sharp and the right size --
            for width, signed_in, want in ((390, True, [40, 24]), (1200, True, [34, 20]), (390, False, [72]), (1200, False, [72])):
                ctx, pg = fresh(b, width=width, session=signed_in, url='/' if signed_in else '/?gid=1'); r = pg.evaluate("()=>[...document.querySelectorAll('img[src=\"icons/icon-192.png\"]')].filter(i=>i.offsetParent).map(i=>[i.naturalWidth,i.getBoundingClientRect().width,i.getBoundingClientRect().height])")
                check(f'the logo shows in the app ({width}px, {"signed in" if signed_in else "sign-in screen"})', r == [[192, w_, w_] for w_ in want], str(r))
                if signed_in: nav(pg, 'Map'); there = 'MOVE' in text(pg).upper() or 'LOCATIONS' in text(pg).upper(); pg.locator('[role="button"]:visible').filter(has_text='My Cellar').first.click(); pg.wait_for_timeout(300); check(f'tapping the logo goes to Cellar ({width}px)', there and pg.locator('input[placeholder^="Search"]:visible').count() == 1)
                ctx.close()

            # -- keyboard only, on a computer --
            home()
            ctx, pg = fresh(b)
            for _ in range(40):
                pg.keyboard.press('Tab')
                if 'Grange' in pg.evaluate("()=>document.activeElement.innerText||''"): break
            pg.keyboard.press('Enter'); pg.wait_for_timeout(500); check('keyboard: Tab reaches a drink and Enter opens it', 'Grange' in heading(pg)); pg.keyboard.press('Escape'); pg.wait_for_timeout(400); check('keyboard: Escape closes the drink', heading(pg) == '')
            pg.locator(":text-is('Add drink') >> visible=true").first.click(); pg.wait_for_timeout(300); pg.get_by_label('Name *').fill('By label'); pg.get_by_label('Region').fill('Somewhere'); check('form fields are linked to their labels', pg.input_value('input[placeholder="e.g. Château Margaux"]') == 'By label' and pg.input_value('input[placeholder="e.g. Bordeaux, France"]') == 'Somewhere'); ctx.close()

            # -- backup, guide, second person --
            ctx, pg = fresh(b); pg.click('button[title="Settings"] >> visible=true'); pg.wait_for_selector('text=My rating labels'); check('the guide is closed at first', 'A drink is the record' not in text(pg)); pg.click('button:has-text("How My Cellar works")'); pg.wait_for_timeout(300); check('the guide opens in Settings', 'A drink is the record' in text(pg) and 'Where a drink shows up' in text(pg))
            with pg.expect_download() as dl: pg.click('button:has-text("Download my data")')
            x = json.load(open(dl.value.path(), encoding='utf-8')); check('the backup has the locations and rating labels shown on screen', [l['id'] for l in x['locations']] == ['wine-fridge', 'rack'] and len(x['scale']) == 5)
            pg2 = ctx.new_page(); pg2.goto(f'http://localhost:{PAGE_PORT}/blank?gid=1'); pg2.wait_for_timeout(1500); pg2.evaluate("()=>localStorage.setItem('mycellar-session-v1', JSON.stringify({token:'other',user:{id:'u2',email:'x@example.test',name:'',version:1}}))"); pg.wait_for_timeout(2500)
            check('someone else signs in on another tab: this tab stops using their sign-in', 'q1' not in text(pg) and 'Château Margaux' not in text(pg), text(pg)[:150]); ctx.close()
            ctx, pg = fresh(b, width=390); small = pg.evaluate("()=>[...document.querySelectorAll('button')].filter(e=>e.offsetParent).map(e=>[e.innerText||e.title,Math.round(e.getBoundingClientRect().height)]).filter(x=>x[1]<30)"); check('no button on the phone Cellar screen is under 30 px high', not small, str(small)); check('phone: no sideways scrolling', pg.evaluate("()=>document.documentElement.scrollWidth<=innerWidth")); ctx.close()

            # ---- DELETE MY ACCOUNT: real mouse clicks. This runs LAST (it deletes the test user). ----
            ctx, pg = fresh(b)
            pg.click('button[title="Settings"] >> visible=true'); pg.wait_for_selector('text=My rating labels')
            pg.click('text=Delete my account'); pg.wait_for_selector('text=DELETE ACCOUNT')
            btn = pg.locator('button:text-is("Delete"):visible')
            def real_click():
                bb = btn.bounding_box(); pg.mouse.click(bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2)
            def deletes(): return [x for x in seen if x[1] == 'DELETE' and x[2] == '/me']
            seen.clear()
            check('Delete: the button is disabled while the box is empty', btn.is_disabled())
            real_click(); real_click(); pg.wait_for_timeout(700)
            check('Delete: clicking it with an EMPTY box sends nothing', not deletes() and 'Sign in to open your cellar' not in text(pg), str(deletes()))
            box = pg.locator('input[placeholder="DELETE ACCOUNT"]')
            for wrong in ['DELETE', 'delete account', 'DELETE ACCOUNTS', 'DELETE  ACCOUNT', 'ACCOUNT']:
                box.fill(wrong); real_click(); pg.wait_for_timeout(250)
            pg.wait_for_timeout(500)
            check('Delete: clicking it with a WRONG phrase (5 tries) sends nothing', not deletes() and btn.is_disabled(), str(deletes()))
            faults['hold_delete'] = True; box.fill('DELETE ACCOUNT')
            check('Delete: the button becomes enabled only with the exact phrase', not btn.is_disabled())
            real_click(); pg.wait_for_timeout(300)
            busy_btn = pg.locator('button:text-is("Deleting…")')
            check('Delete: while the request is running the button is disabled and says Deleting…', busy_btn.count() == 1 and busy_btn.is_disabled())
            for _ in range(3):
                bb = busy_btn.bounding_box(); pg.mouse.click(bb['x'] + bb['width'] / 2, bb['y'] + bb['height'] / 2); pg.wait_for_timeout(100)
            pg.wait_for_timeout(600)
            check('Delete: three more clicks while it runs send nothing extra (exactly 1 request)', len(deletes()) == 1 and len(held) == 1, f'{len(deletes())} requests')
            faults['hold_delete'] = False; held[0].continue_(); pg.wait_for_selector('text=Sign in to open your cellar', timeout=15000)
            st, _ = call('GET', '/cellar')
            check('Delete: with the exact phrase the account is deleted (token refused afterwards, sign-in screen shown)', st == 401)
            ctx.close()
        b.close()
finally:
    worker.terminate(); srv.shutdown()
    if os.name == 'nt': subprocess.run(['taskkill', '/pid', str(worker.pid), '/T', '/F'], capture_output=True)
bad = [e for e in errs if 'favicon' not in e]
check('no page errors', not bad, str(bad[:3]))
print(f"\n{sum(ok for _, ok in results)} of {len(results)} checks passed"); sys.exit(0 if all(ok for _, ok in results) else 1)
