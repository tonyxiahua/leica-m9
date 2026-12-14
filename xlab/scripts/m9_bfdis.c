/* Blackfin disassembler for raw images, built on the libopcodes that the emulator build
 * (third_party/leica-m9-lijianle/emu/build-sim) already produced. Same decoder as objdump -m bfin.
 *   m9_bfdis FILE VMA START END      (hex addresses; VMA = load address of file offset 0)
 */
#define PACKAGE "m9_bfdis"
#define PACKAGE_VERSION "1"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "bfd.h"
#include "dis-asm.h"

static int pf(void *s, const char *f, ...) { va_list a; va_start(a, f); int n = vfprintf((FILE *)s, f, a); va_end(a); return n; }
static int pfs(void *s, enum disassembler_style st, const char *f, ...) { (void)st; va_list a; va_start(a, f); int n = vfprintf((FILE *)s, f, a); va_end(a); return n; }

int main(int argc, char **argv) {
    if (argc != 5) { fprintf(stderr, "usage: m9_bfdis FILE VMA START END\n"); return 2; }
    FILE *fp = fopen(argv[1], "rb"); if (!fp) { perror(argv[1]); return 1; }
    fseek(fp, 0, SEEK_END); long len = ftell(fp); fseek(fp, 0, SEEK_SET);
    unsigned char *buf = malloc(len); if (fread(buf, 1, len, fp) != (size_t)len) return 1;
    unsigned long vma = strtoul(argv[2], 0, 16), a = strtoul(argv[3], 0, 16), e = strtoul(argv[4], 0, 16);
    struct disassemble_info di;
    init_disassemble_info(&di, stdout, pf, pfs);
    di.arch = bfd_arch_bfin; di.mach = bfd_mach_bfin; di.endian = BFD_ENDIAN_LITTLE;
    di.buffer = buf; di.buffer_vma = vma; di.buffer_length = len;
    disassemble_init_for_target(&di);
    disassembler_ftype d = disassembler(bfd_arch_bfin, 0, bfd_mach_bfin, NULL);
    while (a < e && a < vma + len) {
        printf("%6lx:\t", a);
        int n = d(a, &di);
        if (n <= 0) { printf("??\n"); break; }
        printf("\t;");
        for (int i = 0; i < n; i++) printf(" %02x", buf[a - vma + i]);
        printf("\n");
        a += n;
    }
    return 0;
}
