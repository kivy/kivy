// Linux only: the fontconfig functions that Skia calls, forwarded to the
// system's libfontconfig, which is opened the first time it's needed.
//
// Linking to libfontconfig isn't an option. The manylinux rules don't allow
// it, so auditwheel would put a private copy into the wheel, and that copy
// would read the configuration and caches of a system it doesn't match. This
// way Kivy also runs on a system without fontconfig, with fonts from files.
//
// Call kivy_fontconfig_available() first. Skia must not get as far as calling
// one of these when it returned 0. If .ci/check_skia_symbols.py reports a missing
// Fc function after a Skia update, add it to the list.
#ifdef SK_BUILD_FOR_UNIX

#include "fontconfig_shim.h"

#include <dlfcn.h>

// From fontconfig.h, which isn't needed to build Kivy this way. These are part
// of fontconfig's stable binary interface.
typedef unsigned char FcChar8;
typedef unsigned int FcChar32;
typedef int FcBool;
struct FcCharSet;
struct FcConfig;
struct FcFontSet;
struct FcLangSet;
struct FcMatrix;
struct FcObjectSet;
struct FcPattern;
// Enums in fontconfig.h
typedef int FcMatchKind;
typedef int FcResult;
typedef int FcSetName;
typedef int FcValueBinding;
struct FcValue {
    int type;
    union {
        const void *p;
        int i;
        double d;
    } u;
};

// F(return type, name, parameters, arguments)
#define FONTCONFIG_FUNCTIONS(F) \
    F(FcBool, FcCharSetAddChar, (FcCharSet *a, FcChar32 b), (a, b)) \
    F(FcCharSet *, FcCharSetCreate, (), ()) \
    F(void, FcCharSetDestroy, (FcCharSet *a), (a)) \
    F(FcBool, FcCharSetHasChar, (const FcCharSet *a, FcChar32 b), (a, b)) \
    F(FcChar32, FcCharSetNextPage, \
      (const FcCharSet *a, FcChar32 *b, FcChar32 *c), (a, b, c)) \
    F(void, FcConfigDestroy, (FcConfig *a), (a)) \
    F(FcFontSet *, FcConfigGetFonts, (FcConfig *a, FcSetName b), (a, b)) \
    F(const FcChar8 *, FcConfigGetSysRoot, (const FcConfig *a), (a)) \
    F(FcBool, FcConfigSubstitute, \
      (FcConfig *a, FcPattern *b, FcMatchKind c), (a, b, c)) \
    F(void, FcDefaultSubstitute, (FcPattern *a), (a)) \
    F(FcPattern *, FcFontMatch, \
      (FcConfig *a, FcPattern *b, FcResult *c), (a, b, c)) \
    F(FcPattern *, FcFontRenderPrepare, \
      (FcConfig *a, FcPattern *b, FcPattern *c), (a, b, c)) \
    F(FcBool, FcFontSetAdd, (FcFontSet *a, FcPattern *b), (a, b)) \
    F(FcFontSet *, FcFontSetCreate, (), ()) \
    F(void, FcFontSetDestroy, (FcFontSet *a), (a)) \
    F(FcPattern *, FcFontSetMatch, \
      (FcConfig *a, FcFontSet **b, int c, FcPattern *d, FcResult *e), \
      (a, b, c, d, e)) \
    F(FcFontSet *, FcFontSetSort, \
      (FcConfig *a, FcFontSet **b, int c, FcPattern *d, FcBool e, \
       FcCharSet **f, FcResult *g), (a, b, c, d, e, f, g)) \
    F(int, FcGetVersion, (), ()) \
    F(FcConfig *, FcInitLoadConfigAndFonts, (), ()) \
    F(FcBool, FcLangSetAdd, (FcLangSet *a, const FcChar8 *b), (a, b)) \
    F(FcLangSet *, FcLangSetCreate, (), ()) \
    F(void, FcLangSetDestroy, (FcLangSet *a), (a)) \
    F(FcChar8 *, FcNameUnparse, (FcPattern *a), (a)) \
    F(FcBool, FcObjectSetAdd, (FcObjectSet *a, const char *b), (a, b)) \
    F(FcObjectSet *, FcObjectSetCreate, (), ()) \
    F(void, FcObjectSetDestroy, (FcObjectSet *a), (a)) \
    F(FcBool, FcPatternAddCharSet, \
      (FcPattern *a, const char *b, const FcCharSet *c), (a, b, c)) \
    F(FcBool, FcPatternAddInteger, \
      (FcPattern *a, const char *b, int c), (a, b, c)) \
    F(FcBool, FcPatternAddLangSet, \
      (FcPattern *a, const char *b, const FcLangSet *c), (a, b, c)) \
    F(FcBool, FcPatternAddString, \
      (FcPattern *a, const char *b, const FcChar8 *c), (a, b, c)) \
    F(FcBool, FcPatternAddWeak, \
      (FcPattern *a, const char *b, FcValue c, FcBool d), (a, b, c, d)) \
    F(FcPattern *, FcPatternCreate, (), ()) \
    F(void, FcPatternDestroy, (FcPattern *a), (a)) \
    F(FcPattern *, FcPatternDuplicate, (const FcPattern *a), (a)) \
    F(FcBool, FcPatternEqual, \
      (const FcPattern *a, const FcPattern *b), (a, b)) \
    F(FcPattern *, FcPatternFilter, \
      (FcPattern *a, const FcObjectSet *b), (a, b)) \
    F(FcResult, FcPatternGetBool, \
      (const FcPattern *a, const char *b, int c, FcBool *d), (a, b, c, d)) \
    F(FcResult, FcPatternGetCharSet, \
      (const FcPattern *a, const char *b, int c, FcCharSet **d), \
      (a, b, c, d)) \
    F(FcResult, FcPatternGetInteger, \
      (const FcPattern *a, const char *b, int c, int *d), (a, b, c, d)) \
    F(FcResult, FcPatternGetMatrix, \
      (const FcPattern *a, const char *b, int c, FcMatrix **d), \
      (a, b, c, d)) \
    F(FcResult, FcPatternGetString, \
      (const FcPattern *a, const char *b, int c, FcChar8 **d), \
      (a, b, c, d)) \
    F(FcResult, FcPatternGetWithBinding, \
      (const FcPattern *a, const char *b, int c, FcValue *d, \
       FcValueBinding *e), (a, b, c, d, e)) \
    F(void, FcPatternReference, (FcPattern *a), (a)) \
    F(FcBool, FcPatternRemove, \
      (FcPattern *a, const char *b, int c), (a, b, c)) \
    F(int, FcStrCmpIgnoreCase, \
      (const FcChar8 *a, const FcChar8 *b), (a, b)) \
    F(void, FcStrFree, (FcChar8 *a), (a))

#define DEFINE(type, name, parameters, arguments) \
    static type (*name##_)parameters; \
    extern "C" type name parameters { return name##_ arguments; }
FONTCONFIG_FUNCTIONS(DEFINE)
#undef DEFINE

static bool load() {
    void *library = dlopen("libfontconfig.so.1", RTLD_LAZY | RTLD_LOCAL);
    if (!library) return false;
#define LOAD(type, name, parameters, arguments) \
    name##_ = reinterpret_cast<type (*)parameters>(dlsym(library, #name)); \
    if (!name##_) return false;
    FONTCONFIG_FUNCTIONS(LOAD)
#undef LOAD
    // Never closed: Skia's font managers can live as long as the process.
    return true;
}

int kivy_fontconfig_available(void) {
    static const bool available = load();  // C++ makes this thread-safe
    return available;
}

#endif
