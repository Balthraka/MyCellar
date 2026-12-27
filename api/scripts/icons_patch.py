"""Home-screen icon: three lines in the page <head> (theme colour, iPhone icon, manifest). Page-only; the files are in web/icons/.
Applied by build-web.py after lookup_skip_patch.py. The existing inline tab icon stays as the fallback."""

ANCHOR = '  <link rel="preconnect" href="https://fonts.googleapis.com" />\n'
LINES = ('  <meta name="theme-color" content="#0C0806">\n'
         '  <link rel="apple-touch-icon" href="icons/icon-180.png">\n'
         '  <link rel="manifest" href="icons/manifest.webmanifest">\n')

def apply(src):
    assert src.count(ANCHOR) == 1, 'head anchor'
    assert 'rel="manifest"' not in src, 'already applied'
    return src.replace(ANCHOR, LINES + ANCHOR)
