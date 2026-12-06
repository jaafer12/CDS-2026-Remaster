"""Read SLOC string chunks from CDS1 .dat files.

SLOC layout: 'SLOC' u32 version, u32 nlang, u32 nstrings, 'LANG', then nlang x (u32 idx, ascii name\\0),
'LENDSTRN', then nlang*nstrings entries: u32 hash, u32 lang, UTF-16LE key\\0, UTF-16LE value\\0.
"""
import struct


def wstr(b, p):
    e = p
    while b[e:e + 2] != b"\x00\x00":
        e += 2
    return b[p:e].decode("utf-16-le"), e + 2


def parse(b, p):
    """Parse the SLOC chunk at p. Returns dict with langs, entries [(off, hash, lang, key, val)], end."""
    ver, nl, ns = struct.unpack_from("<III", b, p + 4)
    q = p + 16
    assert b[q:q + 4] == b"LANG", b[q:q + 8]
    q += 4
    langs = []
    for _ in range(nl):
        q += 4
        e = b.index(b"\x00", q)
        langs.append(b[q:e].decode("ascii"))
        q = e + 1
    assert b[q:q + 8] == b"LENDSTRN", b[q:q + 8]
    q += 8
    ents = []
    for _ in range(nl * ns):
        h, lg = struct.unpack_from("<II", b, q)
        k, r = wstr(b, q + 8)
        v, r = wstr(b, r)
        ents.append((q, h, lg, k, v))
        q = r
    return {"start": p, "ver": ver, "langs": langs, "n": ns, "entries": ents, "end": q}


def find_all(b):
    out, p = [], 0
    while True:
        p = b.find(b"SLOC", p)
        if p < 0:
            return out
        out.append(parse(b, p))
        p += 4
