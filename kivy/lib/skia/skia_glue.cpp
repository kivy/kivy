#include "skia_glue.h"

#include "include/core/SkFontMgr.h"
#include "include/core/SkMilestone.h"
#if defined(_WIN32)
#include "include/ports/SkTypeface_win.h"
#elif defined(__APPLE__)
#include "include/ports/SkFontMgr_mac_ct.h"
#else
#include "include/ports/SkFontScanner_FreeType.h"
#include "fontconfig_shim.h"
// Declared here because Skia's header needs fontconfig.h
struct _FcConfig;
SK_API sk_sp<SkFontMgr> SkFontMgr_New_FontConfig(
    _FcConfig *, std::unique_ptr<SkFontScanner>);
#endif
#include "modules/skunicode/include/SkUnicode.h"
#include "modules/skunicode/include/SkUnicode_icu.h"

int kivy_skia_milestone(void) { return SK_MILESTONE; }

int kivy_skia_init_icu(void) { return SkUnicodes::ICU::Make() ? 1 : 0; }

static sk_sp<SkFontMgr> make_system_fonts() {
#if defined(_WIN32)
    return SkFontMgr_New_DirectWrite();
#elif defined(__APPLE__)
    return SkFontMgr_New_CoreText(nullptr);
#else
    if (!kivy_fontconfig_available()) return nullptr;
    return SkFontMgr_New_FontConfig(nullptr, SkFontScanner_Make_FreeType());
#endif
}

int kivy_skia_count_system_families(void) {
    sk_sp<SkFontMgr> fonts = make_system_fonts();
    return fonts ? fonts->countFamilies() : 0;
}
