"""Unlimited in-mission saves for Conflict: Desert Storm (part 1).

The game limits saves per mission by difficulty (none on Hard).  The
"saves remaining" getter at VA 0x459190 is patched to always return 99,
so SAVE GAME in the pause menu works as a checkpoint any time.

usage: python cds1_saves_patch.py DesertStorm.exe [--undo]
"""
import sys
import pefile

VA = 0x459190
ORIG = bytes.fromhex("a178f56000")          # mov eax,[0x60f578]
NEW = bytes.fromhex("b063c39090")           # mov al,99 ; ret ; nop ; nop


def main():
    path = sys.argv[1]
    undo = "--undo" in sys.argv
    pe = pefile.PE(path, fast_load=True)
    off = pe.get_offset_from_rva(VA - pe.OPTIONAL_HEADER.ImageBase)
    pe.close()
    data = bytearray(open(path, "rb").read())
    cur = bytes(data[off:off + 5])
    want, put = (NEW, ORIG) if undo else (ORIG, NEW)
    if cur == put:
        print("already", "original" if undo else "patched")
        return
    if cur != want:
        sys.exit(f"unexpected bytes {cur.hex()} at 0x{off:x}")
    data[off:off + 5] = put
    open(path, "wb").write(data)
    print("restored" if undo else "patched", path)


if __name__ == "__main__":
    main()
