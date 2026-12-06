"""Find call sites of selected imports in a PE and print surrounding disassembly."""
import sys, pefile, capstone

path, names = sys.argv[1], sys.argv[2].split(",")
pe = pefile.PE(path)
base = pe.OPTIONAL_HEADER.ImageBase
iat = {}
for d in pe.DIRECTORY_ENTRY_IMPORT:
    for imp in d.imports:
        if imp.name and imp.name.decode() in names:
            iat[imp.address] = imp.name.decode()
print({hex(k): v for k, v in iat.items()})
text = next(s for s in pe.sections if s.Name.startswith(b".text"))
code = text.get_data()
va0 = base + text.VirtualAddress
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
import struct
for addr, name in iat.items():
    pat = struct.pack("<I", addr)
    p = 0
    while True:
        p = code.find(pat, p)
        if p < 0:
            break
        site = va0 + p - 2
        print(f"--- {name} ref at {site:#x}")
        p += 1
