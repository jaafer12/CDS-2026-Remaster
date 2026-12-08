"""Build the Arabic version of Conflict: Desert Storm (part 1).

Reads the original game files from fmv_work\\cds1_orig (copied from the game on first run),
translations from fmv_work\\cds1_ar\\<datname>.json, and writes patched files to fmv_work\\cds1_build:
  - <mission>.dat / <training>.dat : strings replaced (every language slot) with shaped Arabic
  - catalog.dat : CDSFont.img gets Arabic glyphs; new textures CDSFont2.png / CDSFont3.png added
  - DesertStorm.exe : the two 256-entry char->glyph maps point the chosen codes at the new glyphs

The engine draws 8-bit text left to right, so each Arabic presentation form is given a code in
U+00A0..U+00FF and every line is written in visual order (see ar_shape.py).
Usage: python -I build_cds1_ar.py [--wrap N]
"""
import glob, io, json, os, shutil, struct, sys

W = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, W)
import cdsdat, sloc
from ar_shape import shape_line, wrap
from cdshash import cds_hash
from PIL import Image, ImageDraw, ImageFont

GAME = os.path.join(os.path.dirname(W), "Conflict.Desert.Storm.the two part.(1+2).pc", "Conflict Desert Storm 1")
ORIG = os.path.join(W, "cds1_orig")
TR = os.path.join(W, "cds1_ar")
OUT = os.path.join(W, "cds1_build")
FONT = "C:/Windows/Fonts/tahomabd.ttf"
MAP_SMALL, MAP_LARGE = 0x5E88E8, 0x5E8AE8
# U+00A0..U+00FF convert to the same byte whether the engine truncates or uses code page 1252;
# then ASCII symbols no game string uses (checked: only = & _ > # appear).
CODES = list(range(0xA1, 0x100)) + [0xA0] + [ord(c) for c in "@[]{}`$*+"]
WRAP = 40  # max characters per line for long texts (the engine cannot wrap RTL itself;
           # lines must be short enough that it never re-wraps them)


def snapshot_originals():
    os.makedirs(ORIG, exist_ok=True)
    names = ["catalog.dat", "DesertStorm.exe"] + [os.path.basename(p) for p in glob.glob(os.path.join(TR, "*.json"))]
    for n in names:
        n = n.replace(".json", ".dat") if n.endswith(".json") else n
        dst = os.path.join(ORIG, n)
        if not os.path.exists(dst):
            shutil.copy2(os.path.join(GAME, n), dst)


# Arabic lines use their own blank glyph instead of 0x20: the engine justifies text by stretching
# the 0x20 gaps (pushing RTL lines off the box) and re-wraps at them; with no 0x20 a line is one
# "word" that is drawn exactly as built.
SP = ""


def visual(text, wrap_chars):
    if len(text) > wrap_chars:
        lines = wrap(text, wrap_chars, len)
    else:
        lines = text.replace("\r\n", "\n").split("\n")
    # the engine breaks lines on LF only; a CR is drawn as a junk glyph
    return "\n".join(shape_line(l).replace(" ", SP) for l in lines)


def main():
    wrap_chars = int(sys.argv[sys.argv.index("--wrap") + 1]) if "--wrap" in sys.argv else WRAP
    snapshot_originals()
    os.makedirs(OUT, exist_ok=True)
    trs = {os.path.splitext(os.path.basename(p))[0]: json.load(open(p, encoding="utf-8"))
           for p in sorted(glob.glob(os.path.join(TR, "*.json")))}
    vis = {d: {k: visual(v, wrap_chars) for k, v in t.items()} for d, t in trs.items()}

    forms = sorted({c for t in vis.values() for v in t.values() for c in v if ord(c) >= 0x600 and c != SP})
    forms.append(SP)
    if len(forms) > len(CODES):
        sys.exit(f"{len(forms)} Arabic forms but only {len(CODES)} free codes")
    code_of = {f: CODES[i] for i, f in enumerate(forms)}
    print(len(forms), "Arabic glyph forms")

    # --- strings
    for d, t in vis.items():
        enc = {k: "".join(chr(code_of[c]) if c in code_of else c for c in v) for k, v in t.items()}
        b = open(os.path.join(ORIG, d + ".dat"), "rb").read()
        sys.argv_backup = None
        import cds1_apply
        data, n = cds1_apply.apply_bytes(b, enc)
        open(os.path.join(OUT, d + ".dat"), "wb").write(data)

    # --- font
    cat = open(os.path.join(ORIG, "catalog.dat"), "rb").read()
    ents = cdsdat.read_dir(cat)
    fi = next(i for i, e in enumerate(ents) if e[0] == cds_hash("CDSFont.img"))
    f = bytearray(cat[ents[fi][1]:ents[fi][1] + ents[fi][2]])
    count, ntex = struct.unpack_from("<H", f, 6)[0], struct.unpack_from("<H", f, 10)[0]
    assert (count, ntex) == (391, 2), (count, ntex)
    textures, glyphs = render_glyphs(forms, base_tex=ntex)
    for k, (name, png) in enumerate(textures):
        slot = 12 + 16 * (ntex + k)
        f[slot:slot + 16] = name.encode().ljust(16, b"\0")
    struct.pack_into("<H", f, 10, ntex + len(textures))
    struct.pack_into("<H", f, 6, count + len(glyphs))
    for gi, (tex, x, y, w, h, xo, yo) in enumerate(glyphs):
        f += struct.pack("<H", tex) + f"IMAGE_AR{gi}".encode().ljust(256, b"\0") + struct.pack("<Hhhhhhh", 0, x, y, w, h, xo, yo)
    repl = {fi: bytes(f)}
    new_ents = [list(e) for e in ents]
    extra = []
    for name, png in textures:
        h = cds_hash(name)
        assert all(e[0] != h for e in ents)
        new_ents.append([h, 0, 0])
        extra.append(png)
    for j, png in enumerate(extra):
        repl[len(ents) + j] = png
    out = rebuild_with_new(cat, ents, new_ents, repl)
    open(os.path.join(OUT, "catalog.dat"), "wb").write(out)

    # --- exe char maps
    import pefile
    exe = bytearray(open(os.path.join(ORIG, "DesertStorm.exe"), "rb").read())
    pe = pefile.PE(data=bytes(exe))
    base = pe.OPTIONAL_HEADER.ImageBase
    for va, large in ((MAP_SMALL, 0), (MAP_LARGE, 1)):
        off = pe.get_offset_from_rva(va - base)
        for i, fm in enumerate(forms):
            struct.pack_into("<H", exe, off + 2 * code_of[fm], count + 2 * i + large)
    open(os.path.join(OUT, "DesertStorm.exe"), "wb").write(exe)
    json.dump({chr(v): k for k, v in code_of.items()}, open(os.path.join(OUT, "codes.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=0)
    print("written to", OUT)


def rebuild_with_new(b, ents, new_ents, repl):
    """Like cdsdat.rebuild but also appends brand-new entries (directory grows by 12 bytes each)."""
    first = ents[0][1]
    assert len(new_ents) * 12 + 12 <= first
    out = bytearray(b[:first])
    order = sorted(range(len(ents)), key=lambda i: ents[i][1]) + list(range(len(ents), len(new_ents)))
    for i in order:
        data = repl[i] if i in repl else b[ents[i][1]:ents[i][1] + ents[i][2]]
        struct.pack_into("<III", out, i * 12, new_ents[i][0], len(out), len(data))
        out += data
    return bytes(out)


def render_glyphs(forms, base_tex):
    """Two 256x256 textures: small glyphs in the first, large in the second.
    Returns ([(name, png_bytes)], glyph list in the order small0, large0, small1, large1, ...)."""
    specs = [  # (font size, stroke, texture)
        (15, 1, 0),
        (24, 2, 1),
    ]
    sheets = [Image.new("RGBA", (256, 256), (0, 0, 0, 0)) for _ in specs]
    cursor = [[1, 1, 0] for _ in specs]  # x, y, row height
    per_size = []
    for size, stroke, tex in specs:
        font = ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.BASIC)
        asc, desc = font.getmetrics()
        # common vertical box for all forms of this size
        tops, bots = [], []
        for fm in forms:
            if fm == SP:
                continue
            l, t, r, bb = font.getbbox(fm, anchor="ls", stroke_width=stroke)
            tops.append(t); bots.append(bb)
        top, bot = min(tops), max(bots)
        rows = []
        for fm in forms:
            if fm == SP:
                fm = " "
            adv = max(1, round(font.getlength(fm)))
            l, t, r, bb = font.getbbox(fm, anchor="ls", stroke_width=stroke)
            w = adv
            h = bot - top
            x, y, rh = cursor[tex]
            if x + w + 1 > 256:
                x, y, rh = 1, y + rh + 1, 0
            if y + h > 256:
                sys.exit(f"texture {tex} full at size {size}")
            glyph = Image.new("RGBA", (w + 2 * stroke + 4, h), (0, 0, 0, 0))
            ImageDraw.Draw(glyph).text((stroke + 2, -top), fm, font=font, fill=(255, 255, 255, 255), anchor="ls",
                                       stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
            # keep exactly the advance width so connecting strokes meet the neighbour glyph
            glyph = glyph.crop((stroke + 2, 0, stroke + 2 + w, h))
            sheets[tex].alpha_composite(glyph, (x, y))
            rows.append((base_tex + tex, x, y, w, h, 0, top))
            cursor[tex] = [x + w + 1, y, max(rh, h)]
        per_size.append(rows)
    glyphs = []
    for i in range(len(forms)):
        glyphs.append(per_size[0][i])
        glyphs.append(per_size[1][i])
    textures = []
    for k, sh in enumerate(sheets):
        buf = io.BytesIO()
        sh.save(buf, "PNG")
        textures.append((f"CDSFont{base_tex + k}.png", buf.getvalue()))
        sh.save(os.path.join(OUT, f"CDSFont{base_tex + k}.png"))
    return textures, glyphs


if __name__ == "__main__":
    main()
