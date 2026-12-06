"""CDS1 .dat archive: header directory of (u32 hash, u32 offset, u32 size), files packed after it
with no gaps (checked on mission1.dat and catalog.dat)."""
import struct


def read_dir(b):
    ents, p = [], 0
    first = None
    while True:
        h, off, size = struct.unpack_from("<III", b, p)
        if first is None:
            first = off
        if p >= first or off + size > len(b) or (h == 0 and off == 0 and size == 0):
            break
        ents.append([h, off, size])
        p += 12
    return ents


def rebuild(b, ents, replace):
    """replace: {entry_index: new_bytes}. Repacks files in their original order."""
    out = bytearray(b[:ents[0][1]])
    order = sorted(range(len(ents)), key=lambda i: ents[i][1])
    for i in order:
        h, off, size = ents[i]
        data = replace.get(i, b[off:off + size])
        struct.pack_into("<III", out, i * 12, h, len(out), len(data))
        out += data
    return bytes(out)
