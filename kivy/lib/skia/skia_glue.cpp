#include "skia_glue.h"

#include "include/core/SkCanvas.h"
#include "include/core/SkData.h"
#include "include/core/SkFont.h"
#include "include/core/SkFontMgr.h"
#include "include/core/SkMilestone.h"
#include "include/core/SkSurface.h"
#include "include/core/SkSurfaceProps.h"
#include "include/core/SkTypeface.h"
#if defined(_WIN32)
#include "include/ports/SkTypeface_win.h"
#elif defined(__APPLE__)
#include "include/ports/SkFontMgr_mac_ct.h"
#else
#include "include/ports/SkFontMgr_empty.h"
#include "include/ports/SkFontScanner_FreeType.h"
#if defined(__ANDROID__)
#include "include/ports/SkFontMgr_android.h"
#else
#include "fontconfig_shim.h"
// Declared here because Skia's header needs fontconfig.h
struct _FcConfig;
SK_API sk_sp<SkFontMgr> SkFontMgr_New_FontConfig(
    _FcConfig *, std::unique_ptr<SkFontScanner>);
#endif
#endif
#include "modules/skunicode/include/SkUnicode.h"
#include "modules/skunicode/include/SkUnicode_icu.h"

#include <algorithm>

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

static sk_sp<SkFontMgr> make_system_fonts() {
#if defined(_WIN32)
    return SkFontMgr_New_DirectWrite();
#elif defined(__APPLE__)
    return SkFontMgr_New_CoreText(nullptr);
#elif defined(__ANDROID__)
    return SkFontMgr_New_Android(nullptr, SkFontScanner_Make_FreeType());
#else
    if (!kivy_fontconfig_available()) return nullptr;
    return SkFontMgr_New_FontConfig(nullptr, SkFontScanner_Make_FreeType());
#endif
}

int kivy_skia_count_system_families(void) {
    sk_sp<SkFontMgr> fonts = make_system_fonts();
    return fonts ? fonts->countFamilies() : 0;
}

// Skia makes light text heavier and dark text lighter. The contrast and gamma
// say how much. Windows uses the ClearType settings of the user instead, because
// the Skia libraries are built with SK_FONT_HOST_USE_SYSTEM_SETTINGS. macOS and
// iOS have the defaults of Skia. With those, FreeType makes white text much too
// heavy, so Linux has the values that Skia itself uses on Android
// (skia_use_fixed_gamma_text in its build files).
static SkSurfaceProps text_props() {
#if defined(__linux__)
    return SkSurfaceProps(0, kUnknown_SkPixelGeometry, 0, 1.4f);
#else
    return SkSurfaceProps();
#endif
}

static sk_sp<SkSurface> wrap(const kivy_skia_target* target) {
    const SkSurfaceProps props = text_props();
    if (target->is_mask)
        return SkSurfaces::WrapPixels(
            SkImageInfo::MakeA8(target->width, target->height),
            target->pixels, target->width, &props);
    return SkSurfaces::WrapPixels(
        SkImageInfo::Make(target->width, target->height,
                          kRGBA_8888_SkColorType, kUnpremul_SkAlphaType),
        target->pixels, (size_t)target->width * 4, &props);
}

// RGBA in memory. Every platform Kivy has Skia for is little-endian.
static uint32_t rgba_pixel(uint32_t color) {
    return SkColorGetR(color) | SkColorGetG(color) << 8 |
           SkColorGetB(color) << 16 | SkColorGetA(color) << 24;
}

void kivy_skia_fill(const kivy_skia_target* rgba, uint32_t color) {
    uint32_t* pixels = static_cast<uint32_t*>(rgba->pixels);
    std::fill_n(pixels, (size_t)rgba->width * rgba->height, rgba_pixel(color));
}

// Loads fonts from files.
static SkFontMgr* font_loader() {
    // Never deleted: at exit, the system libraries it uses may be gone.
    static SkFontMgr* loader =
#if defined(_WIN32)
        SkFontMgr_New_DirectWrite().release();
#elif defined(__APPLE__)
        SkFontMgr_New_CoreText(nullptr).release();
#else
        SkFontMgr_New_Custom_Empty().release();
#endif
    return loader;
}

int kivy_skia_draw_text(const kivy_skia_target* target, const void* font,
                        size_t font_size, const char* text, size_t text_size,
                        float size, float x, float y, uint32_t color) {
    SkFontMgr* loader = font_loader();
    sk_sp<SkTypeface> face = loader
        ? loader->makeFromData(SkData::MakeWithCopy(font, font_size))
        : nullptr;
    if (!face) return 0;
    sk_sp<SkSurface> surface = wrap(target);
    if (!surface) return -1;

    SkFont settings(face, size);
    settings.setSubpixel(true);
    settings.setHinting(SkFontHinting::kSlight);
    SkPaint paint;
    paint.setAntiAlias(true);
    // Skia makes light text heavier than dark text, so a mask needs the color
    // too.
    paint.setColor(target->is_mask ? SkColorSetA(color, 0xFF) : color);
    surface->getCanvas()->drawSimpleText(
        text, text_size, SkTextEncoding::kUTF8, x, y, settings, paint);
    return 1;
}

void kivy_skia_expand(const kivy_skia_target* mask,
                      const kivy_skia_target* rgba, uint32_t color) {
    const uint8_t* from = static_cast<const uint8_t*>(mask->pixels);
    uint32_t* to = static_cast<uint32_t*>(rgba->pixels);
    const uint32_t rgb = rgba_pixel(SkColorSetA(color, 0));
    const uint32_t alpha = SkColorGetA(color);
    const size_t count = (size_t)mask->width * mask->height;
    for (size_t i = 0; i < count; i++)
        to[i] = rgb | (from[i] * alpha + 127) / 255 << 24;
}
