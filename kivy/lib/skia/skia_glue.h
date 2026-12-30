/* The C interface between _skia.pyx and Skia.
 *
 * Only plain C types cross it. On Windows, Skia and this glue use the static C
 * runtime, while Python uses the shared one. So memory, FILE pointers and
 * exceptions must stay on the side that created them. */
#ifndef KIVY_SKIA_GLUE_H
#define KIVY_SKIA_GLUE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The Skia milestone this was built with, such as 159. */
int kivy_skia_milestone(void);

/* Loads ICU's data. Returns 1 if it worked, 0 if the data wasn't found. */
int kivy_skia_init_icu(void);

/* Pixels for Skia to draw into, rows from the top, with no gaps between them.
 * They belong to the caller. */
typedef struct {
    void* pixels;
    int32_t width, height;
    int32_t is_mask;    /* 1: one byte per pixel, the coverage.
                         * 0: four, RGBA with straight alpha. */
} kivy_skia_target;

/* Gives all pixels of an RGBA target one color. color is ARGB. */
void kivy_skia_fill(const kivy_skia_target* rgba, uint32_t color);

/* Draws one line of UTF-8 text. font is the content of a font file. x, y is
 * where the baseline starts. color is ARGB; a mask ignores its alpha.
 * Returns 1 if it worked, 0 if Skia can't load the font, -1 if it can't draw
 * into the target. */
int kivy_skia_draw_text(const kivy_skia_target* target, const void* font,
                        size_t font_size, const char* text, size_t text_size,
                        float size, float x, float y, uint32_t color);

/* Replaces the pixels of rgba with the color, where the mask is its alpha.
 * Both have the same width and height. */
void kivy_skia_expand(const kivy_skia_target* mask,
                      const kivy_skia_target* rgba, uint32_t color);

/* How many font families of the system Skia can use. 0 on Linux without
 * fontconfig. */
int kivy_skia_count_system_families(void);

#ifdef __cplusplus
}
#endif

#endif
