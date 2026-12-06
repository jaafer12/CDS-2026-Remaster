"""Simulate the engine's text drawing with the built font + exe char map, to check the Arabic.
Usage: python -I preview_cds1.py <dat name> KEY [KEY...]   -> test\\preview_cds1.png
"""
import io, os, struct, sys
W = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, W)
import cdsdat, sloc, pefile
from cdshash import cds_hash
from PIL import Image

B = os.path.join(W, "cds1_build")
cat = open(os.path.join(B, "catalog.dat"), "rb").read()
ents = {e[0]: e for e in cdsdat.read_dir(cat)}
def file(name):
    h, o, s = ents[cds_hash(name)]
    return cat[o:o + s]
f = file("CDSFont.img")
count, ntex = struct.unpack_from("<H", f, 6)[0], struct.unpack_from("<H", f, 10)[0]
texnames = [f[12 + 16 * i:28 + 16 * i].split(b"\0")[0].decode() for i in range(ntex)]
tex = [Image.open(io.BytesIO(file(n))).convert("RGBA") for n in texnames]
glyphs = []
for k in range(count):
    q = 12 + 272 + k * 272
    t = struct.unpack_from("<H", f, q)[0]
    glyphs.append((t,) + struct.unpack_from("<Hhhhhhh", f, q + 258)[1:])
exe = open(os.path.join(B, "DesertStorm.exe"), "rb").read()
pe = pefile.PE(data=exe)
base = pe.OPTIONAL_HEADER.ImageBase
maps = [struct.unpack_from("<256H", exe, pe.get_offset_from_rva(va - base)) for va in (0x5E88E8, 0x5E8AE8)]

dat = open(os.path.join(B, sys.argv[1] + ".dat"), "rb").read()
strings = {e[3]: e[4] for c in sloc.find_all(dat) for e in c["entries"] if e[2] == 0}


def draw(img, text, x0, y0, large):
    m = maps[large]
    x, y = x0, y0
    lh = 30 if large else 18
    for ch in text:
        c = ord(ch) & 0xFF
        if ch == "\n":
            x, y = x0, y + lh
            continue
        if ch == "\r":
            continue
        if c == 0x20:
            x += 8 if large else 5
            continue
        g = glyphs[m[c]]
        t, gx, gy, w, h, xo, yo = g
        img.alpha_composite(tex[t].crop((gx, gy, gx + w, gy + h)), (x + xo, y + yo))
        x += w
    return y


img = Image.new("RGBA", (900, 60 + 40 * sum(strings[k].count("\n") + 1 for k in sys.argv[2:]) * 2), (35, 55, 80, 255))
y = 30
for k in sys.argv[2:]:
    y = draw(img, strings[k], 10, y, 1) + 40
    y = draw(img, strings[k], 10, y, 0) + 30
img.convert("RGB").save(os.path.join(W, "test", "preview_cds1.png"))
