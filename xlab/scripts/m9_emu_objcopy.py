#!/usr/bin/env python3
"""Stand-in for the one objcopy call in the Pro Max emulator's emu/run.sh, so that no Blackfin
binutils is needed: wraps a raw program image in a minimal ELF32 for the GDB simulator.

    OBJCOPY=scripts/m9_emu_objcopy.py emu/run.sh
Called as: -I binary -O elf32-bfin -B bfin --change-section-address .data=ADDR
           --rename-section ... --set-start ENTRY in.bin out.elf
"""
import struct
import sys

EM_BLACKFIN = 106


def main(argv):
    addr = entry = None
    files = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-I", "-O", "-B", "--rename-section"):
            i += 2
            continue
        if a == "--change-section-address":
            addr = int(argv[i + 1].split("=", 1)[1], 0)
            i += 2
            continue
        if a == "--set-start":
            entry = int(argv[i + 1], 0)
            i += 2
            continue
        files.append(a)
        i += 1
    if addr is None or entry is None or len(files) != 2:
        sys.exit("m9_emu_objcopy: unexpected arguments: " + " ".join(argv))
    data = open(files[0], "rb").read()
    shstr = b"\0.text\0.shstrtab\0"
    ehsize, phsize, shsize = 52, 32, 40
    off_text = ehsize + phsize
    off_shstr = off_text + len(data)
    off_sh = (off_shstr + len(shstr) + 3) & ~3
    eh = struct.pack("<16sHHIIIIIHHHHHH", b"\x7fELF\x01\x01\x01" + b"\0" * 9, 2, EM_BLACKFIN, 1, entry,
                     ehsize, off_sh, 0, ehsize, phsize, 1, shsize, 3, 2)
    ph = struct.pack("<8I", 1, off_text, addr, addr, len(data), len(data), 5, 4)  # PT_LOAD r-x
    sh = b"\0" * shsize
    sh += struct.pack("<10I", 1, 1, 0x6, addr, off_text, len(data), 0, 0, 4, 0)  # .text PROGBITS AX
    sh += struct.pack("<10I", 7, 3, 0, 0, off_shstr, len(shstr), 0, 0, 1, 0)  # .shstrtab
    out = eh + ph + data + shstr
    out += b"\0" * (off_sh - len(out)) + sh
    open(files[1], "wb").write(out)


if __name__ == "__main__":
    main(sys.argv[1:])
