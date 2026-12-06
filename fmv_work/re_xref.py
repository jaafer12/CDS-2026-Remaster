"""Find E8/E9 relative calls/jumps to given targets: python re_xref.py exe target[,target]"""
import sys, struct, pefile

pe = pefile.PE(sys.argv[1])
base = pe.OPTIONAL_HEADER.ImageBase
text = next(s for s in pe.sections if s.Name.startswith(b".text"))
code = text.get_data()
va0 = base + text.VirtualAddress
for t in [int(x, 16) for x in sys.argv[2].split(",")]:
    hits = []
    for i in range(len(code) - 5):
        if code[i] in (0xE8, 0xE9):
            rel = struct.unpack_from("<i", code, i + 1)[0]
            if va0 + i + 5 + rel == t:
                hits.append(hex(va0 + i))
    # also absolute pointers (vtables)
    pat = struct.pack("<I", t)
    ptrs = []
    for s in pe.sections:
        d = s.get_data()
        p = 0
        while (p := d.find(pat, p)) >= 0:
            ptrs.append(hex(base + s.VirtualAddress + p)); p += 1
    print(hex(t), "calls:", hits[:30], "ptrs:", ptrs[:10])
