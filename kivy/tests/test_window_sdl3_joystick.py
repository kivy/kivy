"""WindowSDL must open the joysticks that are connected when it starts."""
import os
import subprocess
import sys

from kivy.tests.common import requires_graphics

# Attaches two of SDL's virtual joysticks, which need no hardware, and then
# creates the window. Uses ctypes to call the SDL3 library that Kivy loaded.
SCRIPT = """
import ctypes
import sys

import kivy
kivy.kivy_options['window'] = ()  # don't create the window on import
from kivy.core.window import _window_sdl3
from kivy.core.window.window_sdl3 import WindowSDL

# Only Windows can't look up SDL's functions through the extension module.
sdl = ctypes.CDLL(
    'SDL3.dll' if sys.platform == 'win32' else _window_sdl3.__file__)
sdl.SDL_GetError.restype = ctypes.c_char_p
sdl.SDL_Init.argtypes = [ctypes.c_uint32]
sdl.SDL_Init.restype = ctypes.c_bool
sdl.SDL_AttachVirtualJoystick.argtypes = [ctypes.c_void_p]
sdl.SDL_AttachVirtualJoystick.restype = ctypes.c_uint32
sdl.SDL_GetJoystickFromID.argtypes = [ctypes.c_uint32]
sdl.SDL_GetJoystickFromID.restype = ctypes.c_void_p


class VirtualJoystickDesc(ctypes.Structure):
    _fields_ = [
        ('version', ctypes.c_uint32),
        ('type', ctypes.c_uint16),
        ('padding', ctypes.c_uint16),
        ('vendor_id', ctypes.c_uint16),
        ('product_id', ctypes.c_uint16),
        ('naxes', ctypes.c_uint16),
        ('nbuttons', ctypes.c_uint16),
        ('nballs', ctypes.c_uint16),
        ('nhats', ctypes.c_uint16),
        ('ntouchpads', ctypes.c_uint16),
        ('nsensors', ctypes.c_uint16),
        ('padding2', ctypes.c_uint16 * 2),
        ('button_mask', ctypes.c_uint32),
        ('axis_mask', ctypes.c_uint32),
        # name, touchpads, sensors, userdata and 8 callbacks
        ('pointers', ctypes.c_void_p * 12),
    ]


SDL_INIT_JOYSTICK = 0x200
SDL_JOYSTICK_TYPE_GAMEPAD = 1
assert sdl.SDL_Init(SDL_INIT_JOYSTICK), sdl.SDL_GetError()
desc = VirtualJoystickDesc(
    version=ctypes.sizeof(VirtualJoystickDesc),
    type=SDL_JOYSTICK_TYPE_GAMEPAD, naxes=2, nbuttons=1)
joysticks = []
for _ in range(2):
    joysticks.append(sdl.SDL_AttachVirtualJoystick(ctypes.byref(desc)))
    assert joysticks[-1], sdl.SDL_GetError()
assert not any(map(sdl.SDL_GetJoystickFromID, joysticks))

WindowSDL()
opened = [bool(sdl.SDL_GetJoystickFromID(joy)) for joy in joysticks]
assert opened == [True, True], opened
"""


@requires_graphics
def test_connected_joysticks_are_opened():
    # In a new process, as the joysticks must be there before the window.
    subprocess.run(
        [sys.executable, '-X', 'faulthandler', '-c', SCRIPT],
        env=dict(os.environ, KIVY_NO_ARGS='1'), check=True, timeout=60)
