#include "skia_glue.h"

#include "include/core/SkMilestone.h"
#include "modules/skunicode/include/SkUnicode.h"
#include "modules/skunicode/include/SkUnicode_icu.h"

#ifdef KIVY_SKIA_ICU_DATA
// Android only: ICU data with just what text layout needs, from the file that
// tools/fetch_skia.sh adds. The linker finds ICU's symbol here, so it leaves out
// the much larger data in Skia's library. If ICU's version, the number in the
// symbol, changes with a Skia update, .ci/check_skia_symbols.py reports it.
__asm__(
    ".pushsection .rodata.icudt, \"a\", %progbits\n"
    ".balign 16\n"
    ".globl icudt_skiko78_dat\n"
    ".hidden icudt_skiko78_dat\n"
    ".type icudt_skiko78_dat, %object\n"
    "icudt_skiko78_dat:\n"
    ".incbin \"" KIVY_SKIA_ICU_DATA "\"\n"
    ".size icudt_skiko78_dat, . - icudt_skiko78_dat\n"
    ".popsection\n");
#endif

int kivy_skia_milestone(void) { return SK_MILESTONE; }

int kivy_skia_init_icu(void) { return SkUnicodes::ICU::Make() ? 1 : 0; }
