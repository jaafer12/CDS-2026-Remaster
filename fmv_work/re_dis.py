"""Disassemble a VA range of a PE: python re_dis.py exe start end"""
import sys, pefile, capstone

pe = pefile.PE(sys.argv[1])
a, b = int(sys.argv[2], 16), int(sys.argv[3], 16)
base = pe.OPTIONAL_HEADER.ImageBase
data = pe.get_data(a - base, b - a)
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
strs = {}
for i in md.disasm(data, a):
    extra = ""
    for tok in i.op_str.replace("[", " ").replace("]", " ").replace(",", " ").split():
        if tok.startswith("0x"):
            v = int(tok, 16)
            try:
                s = pe.get_string_at_rva(v - base, 60)
                if s and len(s) > 3 and all(32 <= c < 127 for c in s):
                    extra = f'   ; "{s.decode()}"'
            except Exception:
                pass
    print(f"{i.address:#x}: {i.mnemonic} {i.op_str}{extra}")
