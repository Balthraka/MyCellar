"""Draws the MyCellar home-screen icons (original artwork: a plain bottle on deep wine red) into web/icons/.
   python3 scripts/make-icons.py        needs: pip install cairocffi
Square, full-bleed background (the phone rounds the corners); the bottle stays inside the central 80%.
cairo writes no metadata into the PNG. Change the colours below to change the look."""
import os, cairocffi as cairo

WINE, CREAM, GOLD = (0x6B/255, 0x15/255, 0x30/255), (0xF0/255, 0xE6/255, 0xD3/255), (0xC8/255, 0x92/255, 0x2A/255)

def draw(size, path):
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, size, size)
    c = cairo.Context(s); c.scale(size, size)
    c.set_source_rgb(*WINE); c.paint()
    # bottle outline in unit coordinates: lip, neck, shoulders, body, rounded base
    c.new_path()
    c.move_to(0.455, 0.14); c.line_to(0.545, 0.14); c.line_to(0.545, 0.36)
    c.curve_to(0.545, 0.43, 0.63, 0.43, 0.63, 0.53)
    c.line_to(0.63, 0.82); c.curve_to(0.63, 0.855, 0.615, 0.86, 0.59, 0.86)
    c.line_to(0.41, 0.86); c.curve_to(0.385, 0.86, 0.37, 0.855, 0.37, 0.82)
    c.line_to(0.37, 0.53); c.curve_to(0.37, 0.43, 0.455, 0.43, 0.455, 0.36)
    c.close_path(); c.set_source_rgb(*CREAM); c.fill()
    c.rectangle(0.455, 0.14, 0.09, 0.075); c.set_source_rgb(*GOLD); c.fill()           # capsule on the neck
    c.rectangle(0.405, 0.60, 0.19, 0.17); c.set_source_rgb(*WINE); c.fill()            # label
    c.rectangle(0.425, 0.665, 0.15, 0.012); c.set_source_rgb(*GOLD); c.fill()          # a line on the label
    s.write_to_png(path)

if __name__ == '__main__':
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web', 'icons')
    os.makedirs(out, exist_ok=True)
    for n in (180, 192, 512): draw(n, os.path.join(out, f'icon-{n}.png'))
