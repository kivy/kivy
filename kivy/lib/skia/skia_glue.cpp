#include "skia_glue.h"

#include "include/core/SkMilestone.h"
#include "modules/skunicode/include/SkUnicode.h"
#include "modules/skunicode/include/SkUnicode_icu.h"

int kivy_skia_milestone(void) { return SK_MILESTONE; }

int kivy_skia_init_icu(void) { return SkUnicodes::ICU::Make() ? 1 : 0; }
