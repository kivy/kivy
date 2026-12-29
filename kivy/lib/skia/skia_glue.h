/* The C interface between _skia.pyx and Skia.
 *
 * Only plain C types cross it. On Windows, Skia and this glue use the static C
 * runtime, while Python uses the shared one. So memory, FILE pointers and
 * exceptions must stay on the side that created them. */
#ifndef KIVY_SKIA_GLUE_H
#define KIVY_SKIA_GLUE_H

#ifdef __cplusplus
extern "C" {
#endif

/* The Skia milestone this was built with, such as 159. */
int kivy_skia_milestone(void);

/* Loads ICU's data. Returns 1 if it worked, 0 if the data wasn't found. */
int kivy_skia_init_icu(void);

/* How many font families of the system Skia can use. 0 on Linux without
 * fontconfig. */
int kivy_skia_count_system_families(void);

#ifdef __cplusplus
}
#endif

#endif
