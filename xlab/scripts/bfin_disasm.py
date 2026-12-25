#!/usr/bin/env python3
"""
Focused Analog Devices Blackfin (ADSP-BF5xx) Disassembler for M9 BF547/BF561 analysis.
Decodes common 16-bit and 32-bit Blackfin instructions and annotates known
string/data references when a load base address is provided.
"""

from __future__ import annotations

import struct
from pathlib import Path

DREGS = [f"R{i}" for i in range(8)]
PREGS = [f"P{i}" for i in range(6)] + ["SP", "FP"]
ALLREGS_G = [
    ["R0", "R1", "R2", "R3", "R4", "R5", "R6", "R7"],
    ["P0", "P1", "P2", "P3", "P4", "P5", "SP", "FP"],
    ["I0", "I1", "I2", "I3", "M0", "M1", "M2", "M3"],
    ["B0", "B1", "B2", "B3", "L0", "L1", "L2", "L3"],
    ["A0.X", "A0.W", "A1.X", "A1.W", "??", "??", "ASTAT", "RETS"],
    ["??", "??", "??", "??", "??", "??", "??", "??"],
    ["LC0", "LT0", "LB0", "LC1", "LT1", "LB1", "CYCLES", "CYCLES2"],
    ["USP", "SEQSTAT", "SYSCFG", "RETI", "RETX", "RETN", "RETE", "EMUDAT"],
]


def reg_name(grp: int, reg: int) -> str:
    if 0 <= grp < 8 and 0 <= reg < 8:
        return ALLREGS_G[grp][reg]
    return f"G{grp}.{reg}"


def sext(val: int, bits: int) -> int:
    if val & (1 << (bits - 1)):
        return val - (1 << bits)
    return val


def disasm_one(buf: bytes, off: int, base: int = 0) -> tuple[int, str, dict]:
    """Return (length_bytes, mnemonic, info_dict)."""
    pc = base + off
    hw0 = struct.unpack_from("<H", buf, off)[0]
    info = {}

    # 32-bit instructions have top bits 1100 (0xCxxx) or 1110 (0xExxx)
    is32 = (hw0 & 0xC000) == 0xC000 and ((hw0 & 0xE000) == 0xC000 or (hw0 & 0xE000) == 0xE000)
    # Wait: in Blackfin, 32-bit opcodes are:
    #   1100 xxxx (DSP32Mac / DSP32Mult / DSP32Alu / DSP32Shift / etc.)
    #   1110 xxxx (LDIMMhalf, CALL/JUMP.L, LINK/UNLINK, LDSTidxI, LDSTiiFP? No, 1110 01xx = LDSTidxI, 1110 1000 = LINK/UNLINK)
    #   1111 xxxx is NOT 32-bit (1111 is nothing or reserved? Actually 1110 is 32-bit, 1100 is 32-bit!)
    is32 = ((hw0 & 0xF000) in (0xC000, 0xE000))

    if is32 and off + 4 <= len(buf):
        hw1 = struct.unpack_from("<H", buf, off + 2)[0]

        # E1xx: LDIMMhalf (Load 16-bit immediate into low/high half or zero/sign-extended 32-bit)
        if (hw0 & 0xFF00) == 0xE100:
            Z = (hw0 >> 7) & 1
            H = (hw0 >> 6) & 1
            S = (hw0 >> 5) & 1
            grp = (hw0 >> 3) & 3
            reg = hw0 & 7
            rn = reg_name(grp, reg)
            if Z == 0 and H == 0 and S == 0:
                info["imm_lo"] = (rn, hw1)
                return 4, f"{rn}.L = 0x{hw1:04x}", info
            elif Z == 0 and H == 1 and S == 0:
                info["imm_hi"] = (rn, hw1)
                return 4, f"{rn}.H = 0x{hw1:04x}", info
            elif Z == 1 and H == 0 and S == 0:
                info["imm_full"] = (rn, hw1)
                return 4, f"{rn} = 0x{hw1:04x} (Z)", info
            elif Z == 1 and H == 0 and S == 1:
                sv = sext(hw1, 16)
                info["imm_full"] = (rn, sv & 0xFFFFFFFF)
                return 4, f"{rn} = {sv} (X) ; 0x{hw1:04x}", info
            return 4, f"LDIMMhalf({rn}, Z={Z},H={H},S={S}, 0x{hw1:04x})", info

        # E2xx / E3xx: JUMP.L / CALL pcrel24m2
        if (hw0 & 0xFE00) == 0xE200:
            S = (hw0 >> 8) & 1  # 0 = JUMP.L, 1 = CALL
            disp24 = ((hw0 & 0xFF) << 16) | hw1
            disp = sext(disp24, 24) * 2
            target = pc + disp
            op = "CALL" if S else "JUMP.L"
            info["target"] = target
            return 4, f"{op} 0x{target:08x}", info

        # E800 / E801: LINK / UNLINK
        if hw0 == 0xE800:
            return 4, f"LINK 0x{hw1 * 4:x}", info
        if hw0 == 0xE801 and hw1 == 0x0000:
            return 4, "UNLINK", info

        # E4xx / E5xx / E6xx / E7xx: LDSTidxI (32-bit indexed load/store with 16-bit offset)
        if (hw0 & 0xFC00) == 0xE400:
            W = (hw0 >> 9) & 1       # 0 = load, 1 = store
            Z = (hw0 >> 8) & 1       # 0 = signed/32-bit, 1 = zero-ext
            sz = (hw0 >> 6) & 3      # 0=32bit, 1=16bit, 2=8bit
            ptr = (hw0 >> 3) & 7
            reg = hw0 & 7
            pr = PREGS[ptr]
            if sz == 0:
                disp = sext(hw1, 16) * 4
                rn = PREGS[reg] if Z else DREGS[reg]
                if W == 0:
                    return 4, f"{rn} = [{pr} + {disp}] ; 0x{disp & 0xffffffff:x}", info
                else:
                    return 4, f"[{pr} + {disp}] = {rn}", info
            elif sz == 1:
                disp = sext(hw1, 16) * 2
                rn = DREGS[reg]
                ext = "(Z)" if Z else "(X)"
                if W == 0:
                    return 4, f"{rn} = W[{pr} + {disp}] {ext}", info
                else:
                    return 4, f"W[{pr} + {disp}] = {rn}", info
            elif sz == 2:
                disp = sext(hw1, 16)
                rn = DREGS[reg]
                ext = "(Z)" if Z else "(X)"
                if W == 0:
                    return 4, f"{rn} = B[{pr} + {disp}] {ext}", info
                else:
                    return 4, f"B[{pr} + {disp}] = {rn}", info

        # E08x / E0Ax / E0Cx: LoopSetup
        if (hw0 & 0xFF00) == 0xE000:
            return 4, f"LSETUP/E0 0x{hw0:04x} 0x{hw1:04x}", info

        return 4, f".word32 0x{hw0:04x} 0x{hw1:04x}", info

    # --- 16-bit instructions ---
    if hw0 == 0x0000:
        return 2, "NOP", info
    if hw0 == 0x0010:
        return 2, "RTS", info
    if hw0 == 0x0011:
        return 2, "RTI", info
    if hw0 == 0x0012:
        return 2, "RTX", info
    if hw0 == 0x0013:
        return 2, "RTN", info
    if hw0 == 0x0014:
        return 2, "RTE", info
    if hw0 == 0x0050 | (hw0 & 0x7):
        return 2, f"JUMP ({PREGS[hw0 & 7]})", info
    if (hw0 & 0xFFF8) == 0x0060:
        return 2, f"CALL ({PREGS[hw0 & 7]})", info

    # 0x04xx..0x07xx: Push/Pop multiple
    if (hw0 & 0xFE00) == 0x0400:
        W = (hw0 >> 8) & 1
        d = (hw0 >> 7) & 1
        p = (hw0 >> 6) & 1
        dr = (hw0 >> 3) & 7
        pr = hw0 & 7
        parts = []
        if d:
            parts.append(f"R7:{dr}")
        if p:
            parts.append(f"P5:{pr}")
        if W:
            return 2, f"[--SP] = ({', '.join(parts)})", info
        else:
            return 2, f"({', '.join(parts)}) = [SP++]", info

    # 0x01xx: CCmove / 0x02xx: CCflag / 0x0Cxx..0x0Fxx: COMP3op? Wait:
    # 0x0C00..0x0FFF: CC = Dreg == Dreg / < / <= (uimm3)
    if (hw0 & 0xF800) == 0x0800:
        opc = (hw0 >> 8) & 7
        I = (hw0 >> 10) & 1
        G = (hw0 >> 9) & 1
        # CC = ...
        src = (hw0 >> 3) & 7
        dst = hw0 & 7
        if (hw0 & 0xFC00) == 0x0C00:
            # CC = R/P cmp R/P
            ops = ["==", "<", "<=", "< (IU)", "<= (IU)", "==", "<", "<="]
            op = ops[(hw0 >> 6) & 7]
            is_p = (hw0 >> 9) & 1
            r = PREGS if is_p else DREGS
            return 2, f"CC = {r[dst]} {op} {r[src]}", info
        if (hw0 & 0xFC00) == 0x0800:
            # CC = R/P cmp imm3
            ops = ["==", "<", "<=", "< (IU)", "<= (IU)", "==", "<", "<="]
            op = ops[(hw0 >> 6) & 7]
            imm = sext((hw0 >> 3) & 7, 3) if ((hw0 >> 6) & 7) < 3 else ((hw0 >> 3) & 7)
            is_p = (hw0 >> 9) & 1
            r = PREGS if is_p else DREGS
            return 2, f"CC = {r[dst]} {op} {imm}", info

    # 0x1000..0x1FFF: IF [!]CC JUMP pcrel10m2 (bp)
    if (hw0 & 0xF000) == 0x1000:
        T = (hw0 >> 11) & 1   # 1 = IF CC, 0 = IF !CC
        BP = (hw0 >> 10) & 1  # branch prediction
        disp = sext(hw0 & 0x3FF, 10) * 2
        target = pc + disp
        cond = "IF CC" if T else "IF !CC"
        bp = " (BP)" if BP else ""
        info["target"] = target
        return 2, f"{cond} JUMP 0x{target:08x}{bp}", info

    # 0x2000..0x2FFF: JUMP.S pcrel12m2
    if (hw0 & 0xF000) == 0x2000:
        disp = sext(hw0 & 0xFFF, 12) * 2
        target = pc + disp
        info["target"] = target
        return 2, f"JUMP.S 0x{target:08x}", info

    # 0x3000..0x3FFF: REGMV dst = src
    if (hw0 & 0xF000) == 0x3000:
        gd = (hw0 >> 9) & 7
        gs = (hw0 >> 6) & 7
        rd = (hw0 >> 3) & 7
        rs = hw0 & 7
        return 2, f"{reg_name(gd, rd)} = {reg_name(gs, rs)}", info

    # 0x4000..0x43FF: ALU2op
    if (hw0 & 0xFC00) == 0x4000:
        opc = (hw0 >> 6) & 0xF
        src = (hw0 >> 3) & 7
        dst = hw0 & 7
        alu2 = {
            0: f"{DREGS[dst]} >>>= {DREGS[src]}",
            1: f"{DREGS[dst]} >>= {DREGS[src]}",
            2: f"{DREGS[dst]} <<= {DREGS[src]}",
            3: f"{DREGS[dst]} *= {DREGS[src]}",
            4: f"{DREGS[dst]} = ({DREGS[dst]} + {DREGS[src]}) << 1",
            5: f"{DREGS[dst]} = ({DREGS[dst]} + {DREGS[src]}) << 2",
            8: f"{DREGS[dst]} = {DREGS[src]} (X)",
            9: f"{DREGS[dst]} = {DREGS[src]} (Z)",
            10: f"{DREGS[dst]} = {DREGS[src]}.B (X)",
            11: f"{DREGS[dst]} = {DREGS[src]}.B (Z)",
            12: f"{DREGS[dst]} = -{DREGS[src]}",
            13: f"{DREGS[dst]} = ~{DREGS[src]}",
        }
        return 2, alu2.get(opc, f"ALU2({opc}) {DREGS[dst]}, {DREGS[src]}"), info

    # 0x4400..0x47FF: PTR2op
    if (hw0 & 0xFC00) == 0x4400:
        opc = (hw0 >> 6) & 0xF
        src = (hw0 >> 3) & 7
        dst = hw0 & 7
        p2 = {
            0: f"{PREGS[dst]} -= {PREGS[src]}",
            1: f"{PREGS[dst]} = {PREGS[src]} << 2",
            3: f"{PREGS[dst]} = {PREGS[src]} >> 2",
            4: f"{PREGS[dst]} = {PREGS[src]} >> 1",
            5: f"{PREGS[dst]} += {PREGS[src]} (BREV)",
            6: f"{PREGS[dst]} = ({PREGS[dst]} + {PREGS[src]}) << 1",
            7: f"{PREGS[dst]} = ({PREGS[dst]} + {PREGS[src]}) << 2",
        }
        return 2, p2.get(opc, f"PTR2({opc}) {PREGS[dst]}, {PREGS[src]}"), info

    # 0x4Fxx: LOGI2op (BITSET/BITCLR/BITTGL/BITTST/shift imm)
    if (hw0 & 0xF800) == 0x4800:
        opc = (hw0 >> 8) & 7
        imm = (hw0 >> 3) & 0x1F
        dst = hw0 & 7
        l2 = {
            0: f"CC = !BITTST({DREGS[dst]}, {imm})",
            1: f"CC = BITTST({DREGS[dst]}, {imm})",
            2: f"BITSET({DREGS[dst]}, {imm})",
            3: f"BITTGL({DREGS[dst]}, {imm})",
            4: f"BITCLR({DREGS[dst]}, {imm})",
            5: f"{DREGS[dst]} >>>= {imm}",
            6: f"{DREGS[dst]} >>= {imm}",
            7: f"{DREGS[dst]} <<= {imm}",
        }
        return 2, l2[opc], info

    # 0x5000..0x5FFF: COMP3op
    if (hw0 & 0xF000) == 0x5000:
        opc = (hw0 >> 9) & 7
        dst = (hw0 >> 6) & 7
        src1 = (hw0 >> 3) & 7
        src0 = hw0 & 7
        c3 = {
            0: f"{DREGS[dst]} = {DREGS[src0]} + {DREGS[src1]}",
            1: f"{DREGS[dst]} = {DREGS[src0]} - {DREGS[src1]}",
            2: f"{DREGS[dst]} = {DREGS[src0]} & {DREGS[src1]}",
            3: f"{DREGS[dst]} = {DREGS[src0]} | {DREGS[src1]}",
            4: f"{DREGS[dst]} = {DREGS[src0]} ^ {DREGS[src1]}",
            5: f"{PREGS[dst]} = {PREGS[src0]} + {PREGS[src1]}",
            6: f"{PREGS[dst]} = {PREGS[src0]} + ({PREGS[src1]} << 1)",
            7: f"{PREGS[dst]} = {PREGS[src0]} + ({PREGS[src1]} << 2)",
        }
        return 2, c3[opc], info

    # 0x6000..0x6FFF: COMPI2opD / COMPI2opP
    if (hw0 & 0xF000) == 0x6000:
        op = (hw0 >> 11) & 1  # 0=Dreg, 1=Preg
        add = (hw0 >> 10) & 1 # 0=load imm7, 1=add imm7
        imm = sext((hw0 >> 3) & 0x7F, 7)
        dst = hw0 & 7
        r = PREGS[dst] if op else DREGS[dst]
        return 2, f"{r} {'+=' if add else '='} {imm}", info

    # 0x9000..0x9FFF: LDST (indirect [Preg], [Preg++], [Preg--])
    if (hw0 & 0xF000) == 0x9000:
        aop = (hw0 >> 9) & 3  # 0=++, 1=--, 2=no-mod, 3=P-reg load/store
        W = (hw0 >> 11) & 1   # 0=load, 1=store
        sz = (hw0 >> 7) & 3   # 0=32, 1=16Z, 2=8Z, 3=16X/8X
        Z = (hw0 >> 6) & 1
        ptr = (hw0 >> 3) & 7
        reg = hw0 & 7
        mod = ["++", "--", "", ""][aop]
        if aop == 3:
            # P-reg load/store
            rn = PREGS[reg]
            pr = PREGS[ptr]
            if W == 0:
                return 2, f"{rn} = [{pr}{mod}]", info
            else:
                return 2, f"[{pr}{mod}] = {rn}", info
        else:
            pr = PREGS[ptr]
            rn = DREGS[reg]
            if sz == 0 and Z == 0:
                return 2, f"{rn} = [{pr}{mod}]" if W == 0 else f"[{pr}{mod}] = {rn}", info
            elif sz == 0 and Z == 1:
                return 2, f"{PREGS[reg]} = [{pr}{mod}]" if W == 0 else f"[{pr}{mod}] = {PREGS[reg]}", info
            elif sz == 1:
                ext = "(X)" if Z else "(Z)"
                return 2, f"{rn} = W[{pr}{mod}] {ext}" if W == 0 else f"W[{pr}{mod}] = {rn}", info
            elif sz == 2:
                ext = "(X)" if Z else "(Z)"
                return 2, f"{rn} = B[{pr}{mod}] {ext}" if W == 0 else f"B[{pr}{mod}] = {rn}", info

    # 0xA000..0xBFFF: LDSTii / LDSTiiFP
    if (hw0 & 0xF000) == 0xA000:
        W = (hw0 >> 11) & 1
        op = (hw0 >> 9) & 3
        off4 = (hw0 >> 6) & 0xF
        ptr = (hw0 >> 3) & 7
        reg = hw0 & 7
        pr = PREGS[ptr]
        if op == 0:
            rn = DREGS[reg]
            return 2, f"{rn} = [{pr} + {off4*4}]" if W == 0 else f"[{pr} + {off4*4}] = {rn}", info
        elif op == 1:
            rn = DREGS[reg]
            return 2, f"{rn} = W[{pr} + {off4*2}] (Z)" if W == 0 else f"W[{pr} + {off4*2}] = {rn}", info
        elif op == 2:
            rn = DREGS[reg]
            return 2, f"{rn} = W[{pr} + {off4*2}] (X)" if W == 0 else f"W[{pr} + {off4*2}] = {rn}", info
        elif op == 3:
            rn = PREGS[reg]
            return 2, f"{rn} = [{pr} + {off4*4}]" if W == 0 else f"[{pr} + {off4*4}] = {rn}", info

    if (hw0 & 0xF000) == 0xB000:
        W = (hw0 >> 11) & 1
        off5 = (hw0 >> 5) & 0x1F  # actually bits 9..5, negative offset from FP!
        # LDSTiiFP: 1011 1 W offset(5) reg(4)
        if (hw0 & 0xFC00) == 0xB800:
            W = (hw0 >> 9) & 1
            neg_off = ((hw0 >> 4) & 0x1F) * 4 - 128
            r4 = hw0 & 0xF
            rn = DREGS[r4] if r4 < 8 else PREGS[r4 - 8]
            return 2, f"{rn} = [FP {neg_off:+d}]" if W == 0 else f"[FP {neg_off:+d}] = {rn}", info

    return 2, f".half 0x{hw0:04x}", info


def disasm_range(buf: bytes, start_off: int, end_off: int, base: int = 0x20000):
    reg_hi = {}
    reg_lo = {}
    off = start_off
    lines = []
    while off < end_off and off + 2 <= len(buf):
        length, mnem, info = disasm_one(buf, off, base)
        raw_hex = buf[off:off + length].hex()
        comment = ""
        if "imm_hi" in info:
            rn, val = info["imm_hi"]
            reg_hi[rn] = val
            if rn in reg_lo:
                full = (val << 16) | reg_lo[rn]
                comment = annotate_addr(buf, full, base)
        elif "imm_lo" in info:
            rn, val = info["imm_lo"]
            reg_lo[rn] = val
            if rn in reg_hi:
                full = (reg_hi[rn] << 16) | val
                comment = annotate_addr(buf, full, base)
        elif "imm_full" in info:
            rn, val = info["imm_full"]
            reg_hi.pop(rn, None)
            reg_lo.pop(rn, None)
        lines.append(f"0x{base + off:06x} (file 0x{off:05x}): {raw_hex:<8s}  {mnem:<36s}{comment}")
        off += length
    return "\n".join(lines)


def annotate_addr(buf: bytes, addr: int, base: int) -> str:
    foff = addr - base
    if 0 <= foff < len(buf) - 4:
        # Check printable C string
        s = bytearray()
        for b in buf[foff:foff + 64]:
            if b == 0:
                break
            if 32 <= b < 127 or b in (9, 10, 13):
                s.append(b)
            else:
                s = None
                break
        if s and len(s) >= 3:
            txt = s.decode("ascii", errors="replace").replace("\n", "\\n").replace("\r", "\\r")
            return f"  // 0x{addr:08x} -> \"{txt}\""
        return f"  // 0x{addr:08x} (file 0x{foff:05x})"
    return f"  // 0x{addr:08x}"


if __name__ == "__main__":
    import sys
    path = Path(sys.argv[1])
    start = int(sys.argv[2], 0)
    end = int(sys.argv[3], 0)
    base = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0x20000
    print(disasm_range(path.read_bytes(), start, end, base))
