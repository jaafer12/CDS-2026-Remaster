"""Filename hash used by the CDS1 archive index (reimplemented from DesertStorm.exe 0x4b9ab0)."""


def cds_hash(name):
    h = 1
    for ch in name.upper().encode("latin-1"):
        for bit in range(8):
            fb = ((ch >> bit) & 1) ^ (h & 1) ^ ((h >> 1) & 1) ^ ((h >> 21) & 1) ^ ((h >> 31) & 1)
            h = ((h << 1) | fb) & 0xFFFFFFFF
    return h
