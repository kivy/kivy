/* See fontconfig_shim.cpp. */
#ifndef KIVY_FONTCONFIG_SHIM_H
#define KIVY_FONTCONFIG_SHIM_H

/* Loads the system's fontconfig, once. Returns 0 if it's missing or too old. */
int kivy_fontconfig_available(void);

#endif
