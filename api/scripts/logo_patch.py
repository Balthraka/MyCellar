"""One logo everywhere, 29 Dec 2026. Applied by build-web.py after import_patch.py. Page only.
 The files are drawn by make-icons.py. Tab icon, share card tags, and the logo picture inside the app in place of the bottle emoji."""
def rep(src, old, new, n=1):
    assert src.count(old) == n, (src.count(old), old[:110])
    return src.replace(old, new)

SITE = 'https://YOUR-NAME.github.io/MyCellar/'   # chat apps need the full address of the share card
TAB = ('  <link rel="icon" type="image/png" sizes="32x32" href="icons/icon-32.png">\n'
       '  <link rel="icon" type="image/png" sizes="192x192" href="icons/icon-192.png">\n')
SHARE = ('  <meta property="og:type" content="website">\n'
         '  <meta property="og:title" content="MyCellar">\n'
         '  <meta property="og:description" content="Your wine and whisky, bottle by bottle">\n'
         f'  <meta property="og:url" content="{SITE}">\n'
         f'  <meta property="og:image" content="{SITE}icons/og-image.png">\n'
         '  <meta property="og:image:width" content="1200">\n'
         '  <meta property="og:image:height" content="630">\n'
         '  <meta name="twitter:card" content="summary_large_image">\n')
LOGO = """    // The app's logo, the same picture as the home-screen and tab icon.
    function Logo({ size }) {
      return <img src="icons/icon-192.png" width={size} height={size} alt="" style={{display:'block',flexShrink:0,borderRadius:Math.round(size*.22)}}/>;
    }

"""

def apply(src):
    a = src.index('  <link rel="icon" href="data:image/svg+xml,'); b = src.index('\n', a) + 1
    src = src[:a] + TAB + src[b:]
    m = '  <link rel="manifest" href="icons/manifest.webmanifest">\n'
    src = rep(src, m, m + SHARE)
    start = src.rindex('    // ', 0, src.index('    function BottomNav(')) if '    function BottomNav(' in src else src.rindex('    // ─── ', 0, src.index("{ id:'cellar',   label:'Cellar',   icon:"))
    src = src[:start] + LOGO + src[start:]
    src = rep(src, "label:'Cellar',   icon:'🍾'", "label:'Cellar',   icon:<Logo size={24}/>")
    src = rep(src, "label:'Cellar',     icon:'🍾'", "label:'Cellar',     icon:<Logo size={20}/>")
    src = rep(src, "<span style={{fontSize:'22px',lineHeight:1}}>{tab.icon}</span>", "<span style={{fontSize:'22px',lineHeight:1,height:'24px',display:'flex',alignItems:'center'}}>{tab.icon}</span>")
    src = rep(src, "<span style={{fontSize:'16px'}}>{item.icon}</span>", "<span style={{fontSize:'16px',width:'20px',display:'flex',justifyContent:'center',flexShrink:0}}>{item.icon}</span>")
    src = rep(src, "<div style={{fontSize:'44px',marginBottom:'8px'}}>🍾</div>", "<div style={{display:'flex',justifyContent:'center',marginBottom:'16px'}}><Logo size={72}/></div>")
    assert '🍾' not in src
    return src
