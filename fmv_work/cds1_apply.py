"""Write Arabic strings into a CDS1 .dat file (every language slot), repacking the archive.

Usage: python -I cds1_apply.py <in.dat> <translations.json> <out.dat>
"""
import json, struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdsdat, sloc


def encode_sloc(b, chunk, tr):
    out = bytearray(b[chunk["start"]:chunk["entries"][0][0]])
    for _, h, lg, k, v in chunk["entries"]:
        v = tr.get(k, v)
        out += struct.pack("<II", h, lg) + (k + "\0").encode("utf-16-le") + (v + "\0").encode("utf-16-le")
    return bytes(out)


def apply(src, tr):
    return apply_bytes(open(src, "rb").read(), tr)


def apply_bytes(b, tr):
    ents = cdsdat.read_dir(b)
    repl = {}
    for i, (h, off, size) in enumerate(ents):
        f = b[off:off + size]
        if b"SLOC" not in f:
            continue
        chunks = sloc.find_all(f)
        new, pos = bytearray(), 0
        for c in chunks:
            new += f[pos:c["start"]] + encode_sloc(f, c, tr)
            pos = c["end"]
        new += f[pos:]
        repl[i] = bytes(new)
    return cdsdat.rebuild(b, ents, repl), len(repl)


if __name__ == "__main__":
    tr = json.load(open(sys.argv[2], encoding="utf-8"))
    data, n = apply(sys.argv[1], tr)
    open(sys.argv[3], "wb").write(data)
    print("files changed:", n, "size", len(data))
