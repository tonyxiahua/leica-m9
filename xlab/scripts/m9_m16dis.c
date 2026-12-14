/* M16C disassembler for a raw image (research tool; the controller firmware is never modified).
 *   m9_m16dis FILE VMA START END      (hex; FILE = flat image, VMA = address of file offset 0, 0xc0000 for BODY)
 * Uses the m32c decoder sources of the emulator's gdb-16.3 tree. Build:
 *   E=third_party/leica-m9-lijianle/emu; O=$E/src/gdb-16.3/opcodes
 *   cc -O1 -w -DHAVE_CONFIG_H -Dbfd_lookup_arch=my_lookup -o emu_lab/bin/m9_m16dis scripts/m9_m16dis.c \
 *      $O/m32c-dis.c $O/m32c-desc.c $O/m32c-ibld.c $O/m32c-opc.c $O/m32c-asm.c $O/cgen-dis.c $O/cgen-opc.c \
 *      $O/cgen-bitset.c $O/cgen-asm.c -I$E/build-sim/opcodes -I$O -I$E/build-sim/bfd -I$E/src/gdb-16.3/bfd \
 *      -I$E/src/gdb-16.3/include $E/build-sim/opcodes/libopcodes.a $E/build-sim/bfd/.libs/libbfd.a \
 *      $E/build-sim/libiberty/libiberty.a $E/build-sim/libsframe/.libs/libsframe.a -lz
 */
#define PACKAGE "m9_m16dis"
#define PACKAGE_VERSION "1"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bfd.h"
#include "dis-asm.h"
typedef struct cgen_bitset CGEN_BITSET; CGEN_BITSET *cgen_bitset_create(unsigned); void cgen_bitset_set(CGEN_BITSET *, unsigned);
#define ISA_M16C 0
#define ISA_MAX 2
extern int print_insn_m32c (bfd_vma, disassemble_info *);
static bfd_arch_info_type fake = { 16, 24, 8, bfd_arch_m32c, bfd_mach_m16c, "m32c", "m16c" };
const bfd_arch_info_type *my_lookup(enum bfd_architecture a, unsigned long m) { (void)a; (void)m; return &fake; }
static int pf(void *s, const char *f, ...) { va_list a; va_start(a, f); int n = vfprintf((FILE *)s, f, a); va_end(a); return n; }
static int pfs(void *s, enum disassembler_style st, const char *f, ...) { (void)st; va_list a; va_start(a, f); int n = vfprintf((FILE *)s, f, a); va_end(a); return n; }
int main(int argc, char **argv) {
    if (argc != 5) { fprintf(stderr, "usage: m9_m16dis FILE VMA START END\n"); return 2; }
    FILE *fp = fopen(argv[1], "rb"); if (!fp) { perror(argv[1]); return 1; }
    fseek(fp, 0, SEEK_END); long len = ftell(fp); fseek(fp, 0, SEEK_SET);
    unsigned char *buf = malloc(len); if (fread(buf, 1, len, fp) != (size_t)len) return 1;
    unsigned long vma = strtoul(argv[2], 0, 16), a = strtoul(argv[3], 0, 16), e = strtoul(argv[4], 0, 16);
    struct disassemble_info di;
    init_disassemble_info(&di, stdout, pf, pfs);
    di.arch = bfd_arch_m32c; di.mach = bfd_mach_m16c; di.endian = BFD_ENDIAN_BIG; di.endian_code = BFD_ENDIAN_BIG;
    { CGEN_BITSET *isa = cgen_bitset_create(ISA_MAX); cgen_bitset_set(isa, ISA_M16C); di.private_data = isa; }
    di.buffer = buf; di.buffer_vma = vma; di.buffer_length = len;
    while (a < e && a < vma + len) {
        printf("%6lx:\t", a);
        int n = print_insn_m32c(a, &di);
        if (n <= 0) { printf("??\n"); n = 1; }
        printf("\t;");
        for (int i = 0; i < n; i++) printf(" %02x", buf[a - vma + i]);
        printf("\n");
        a += n;
    }
    return 0;
}
