"""Find the UTF-16 string tables in CDS1 catalog.dat and dump them.

Entry layout (seen in a hex dump): u32 hash, u32 0, UTF-16LE key\\0, UTF-16LE value\\0.
Usage: python -I cds1_strings.py <catalog.dat> <out_dir>
"""
import json, os, re, struct, sys

src, out = sys.argv[1], sys.argv[2]
b = open(src, "rb").read()
os.makedirs(out, exist_ok=True)

KEY = re.compile(rb"(?:[A-Z0-9_]\x00){2,64}\x00\x00")


def read_wstr(p):
    e = p
    while b[e:e + 2] != b"\x00\x00":
        e += 2
    return b[p:e].decode("utf-16-le", "replace"), e + 2


def parse_at(p):
    """Parse entries forward from p (pointing at a hash). Returns (entries, end)."""
    entries = []
    while p + 10 < len(b) and b[p + 4:p + 8] == b"\x00\x00\x00\x00" and KEY.match(b, p + 8):
        h = struct.unpack_from("<I", b, p)[0]
        k, q = read_wstr(p + 8)
        v, q = read_wstr(q)
        entries.append((p, h, k, v))
        p = q
    return entries, p


# Scan for runs of entries.
tables, p = [], 0
while True:
    m = KEY.search(b, p)
    if not m:
        break
    s = m.start() - 8
    if s >= 0 and b[s + 4:s + 8] == b"\x00\x00\x00\x00":
        ents, end = parse_at(s)
        if len(ents) > 20:
            tables.append((s, end, ents))
            p = end
            continue
    p = m.end()

for i, (s, end, ents) in enumerate(tables):
    print(f"table {i}: 0x{s:x}-0x{end:x} {len(ents)} entries; first={ents[0][2]}={ents[0][3][:30]!r}")
    print("   header bytes:", b[s - 32:s].hex(" "))
    with open(os.path.join(out, f"table{i}.json"), "w", encoding="utf-8") as f:
        json.dump([[hex(h), k, v] for _, h, k, v in ents], f, ensure_ascii=False, indent=0)
