# distutils: language = c++
include '../../lib/sdl3.pxi'

import io
from kivy.logger import Logger
from libc.string cimport memset
from libcpp cimport bool


cdef str _get_sdl_error():
    return (<bytes>SDL_GetError()).decode('utf-8', 'replace')


cdef class _StreamWriter:
    # SDL can't pass on an exception of the stream, so save() raises it.
    cdef object stream
    cdef object error

    def __init__(self, stream):
        self.stream = stream


cdef size_t rwops_bytesio_like_write(void *userdata, const void *ptr, size_t size, SDL_IOStatus *status) noexcept:
    cdef char *c_string = <char *>ptr
    writer = <_StreamWriter>userdata
    if writer.error is None:
        try:
            writer.stream.write(c_string[:size])
            return size
        except BaseException as e:
            writer.error = e
    status[0] = SDL_IO_STATUS_ERROR
    return 0


cdef bool rwops_bytesio_like_close(void *userdata) noexcept:
    writer = <_StreamWriter>userdata
    if writer.error is None:
        writer.stream.seek(0)
    return 1


cdef SDL_IOStream *rwops_bridge_to_bytesio_like(_StreamWriter writer):
    cdef SDL_IOStreamInterface io_interface
    cdef SDL_IOStream *rwops

    # works only for write.
    SDL_INIT_INTERFACE(&io_interface)
    io_interface.write = &rwops_bytesio_like_write
    io_interface.close = &rwops_bytesio_like_close

    rwops = SDL_OpenIO(&io_interface, <void *>writer)

    return rwops


cdef _write_file(bytes c_filename, bytes data):
    cdef size_t written
    cdef bint closed
    cdef SDL_IOStream *rwops = SDL_IOFromFile(c_filename, "wb")

    if rwops == NULL:
        raise OSError(f'Unable to save image: {_get_sdl_error()}')

    written = SDL_WriteIO(rwops, <const char *>data, len(data))
    # The end of the file may only be written now, so this can fail too.
    closed = SDL_CloseIO(rwops)
    if written != len(data) or not closed:
        # SDL gives no reason if a part of the data was written.
        error = _get_sdl_error() or f'{written} of {len(data)} bytes written'
        raise OSError(f'Unable to save image: {error}')


def save(filename, w, h, pixelfmt, pixels, flipped, imagefmt, quality=90):
    cdef bytes c_filename = None
    cdef SDL_IOStream *rwops
    cdef _StreamWriter writer
    cdef bint saved = False
    if not hasattr(filename, 'read'):
        c_filename = filename.encode('utf-8')
    cdef int pitch

    if pixelfmt == "rgb":
        pitch = w * 3
    elif pixelfmt == "rgba":
        pitch = w * 4
    else:
        raise Exception("IMG SDL3 supports only pixelfmt rgb and rgba")

    cdef int lng, top, bot
    cdef list rng
    if flipped:
        # if flipped upside down
        # switch bytes(array) to list
        pixels = list(pixels)
        lng = <int>len(pixels)
        rng = list(range(0, lng, pitch))

        while len(rng):
            try:
                top = rng.pop(0)
                bot = rng.pop()
            except IndexError:
                # odd height, single line remains, no swap
                break
            temp = pixels[top:top + pitch]
            pixels[top:top + pitch] = pixels[bot:bot + pitch]
            pixels[bot:bot + pitch] = temp

        # return to bytes(array) for sdl
        pixels = bytes(bytearray(pixels))

    cdef char *c_pixels = pixels
    cdef SDL_Surface *image = NULL
    cdef SDL_PixelFormat fmt
    cdef int depth

    if pixelfmt == "rgba":
        depth = 32
        fmt = SDL_GetPixelFormatForMasks(
            depth, 0x000000FF, 0x0000FF00, 0x00FF0000, 0xFF000000
        )
    elif pixelfmt == "rgb":
        depth = 24
        fmt = SDL_GetPixelFormatForMasks(
            depth, 0x0000FF, 0x00FF00, 0xFF0000, 0
        )

    image = SDL_CreateSurfaceFrom(w, h, fmt, c_pixels, pitch)

    if image == NULL:
        raise OSError(f'Unable to save image: {_get_sdl_error()}')

    # SDL_image doesn't notice a failed write. So a file is created in memory
    # first, and _write_file() checks that all of it is written.
    writer = _StreamWriter(filename if c_filename is None else io.BytesIO())
    rwops = rwops_bridge_to_bytesio_like(writer)
    if imagefmt == "png":
        saved = IMG_SavePNG_IO(image, rwops, 0)
    elif imagefmt == "jpg":
        saved = IMG_SaveJPG_IO(image, rwops, 0, quality)

    # Read the error before the cleanup can replace it.
    error = _get_sdl_error()
    SDL_CloseIO(rwops)
    SDL_DestroySurface(image)

    if writer.error is not None:
        raise writer.error
    if not saved:
        raise OSError(f'Unable to save image: {error}')
    if c_filename is not None:
        _write_file(c_filename, writer.stream.getvalue())


# NOTE: This must be kept up to date with ImageData supported formats. If you
# add support for converting/uploading (for example) ARGB, you must ensure
# that it is returned unmodified below to avoid converting to RGB/RGBA.
#
# FIXME:
# - Some PNG48 images with binary transparency load incorrectly
# - (Some?) 8/16 bit grayscale PNGs load incorrectly (likely SDL_Image problem)
cdef load_from_surface(SDL_Surface *image):
    cdef SDL_Surface *image2 = NULL
    cdef SDL_Surface *fimage = NULL
    cdef SDL_Palette *sfc_palette = NULL
    cdef const SDL_PixelFormatDetails *sfc_fmt_details = NULL
    cdef Uint32 want_rgba = 0, want_bgra = 0, target_fmt = 0
    cdef int n = 0
    cdef bytes pixels

    if image == NULL:
        Logger.warn('ImageSDL3: load_from_surface() with NULL surface')
        return None

    # SDL 2.0.5 now has endian-agnostic 32-bit pixel formats like RGB24,
    # but we can't count on that yet (RGB24 is available since 2.0)
    if SDL_BYTEORDER == SDL_BIG_ENDIAN:
        want_rgba = SDL_PIXELFORMAT_RGBA8888
        want_bgra = SDL_PIXELFORMAT_BGRA8888
    else:
        want_rgba = SDL_PIXELFORMAT_ABGR8888
        want_bgra = SDL_PIXELFORMAT_ARGB8888

    # Output format (string) - supported by ImageData. If the surface is
    # already in a supported pixel format, no conversion is done.
    fmt = ''

    sfc_palette = SDL_GetSurfacePalette(image)
    sfc_fmt_details = SDL_GetPixelFormatDetails(image.format)

    # 32-bit rgba and bgra can be used directly
    if image.format == want_rgba:
        fmt = 'rgba'
    elif image.format == want_bgra:
        fmt = 'bgra'

    # Alpha mask or colorkey must be converted to rgba
    elif sfc_fmt_details.Amask or SDL_GetSurfaceColorKey(image, NULL) == 0:
        fmt = 'rgba'
        target_fmt = want_rgba

    # Palette with alpha is converted to rgba
    elif sfc_palette != NULL:
        for n in xrange(0, sfc_palette.ncolors):
            if sfc_palette.colors[n].a < 0xFF:
                fmt = 'rgba'
                target_fmt = want_rgba
                break

    # 24bpp RGB/BGR without colorkey can be used directly.
    elif image.format == SDL_PIXELFORMAT_RGB24:
        fmt = 'rgb'
    elif image.format == SDL_PIXELFORMAT_BGR24:
        fmt = 'bgr'

    # Everything else is converted to RGB
    if not fmt:
        fmt = 'rgb'
        target_fmt = SDL_PIXELFORMAT_RGB24

    # Convert if needed, and return a copy of the raw pixel data
    try:
        fimage = image
        if target_fmt != 0:
            with nogil:
                image2 = SDL_ConvertSurface(image, <SDL_PixelFormat>target_fmt)
            if image2 == NULL:
                Logger.warn('ImageSDL3: error converting {} to {}: {}'.format(
                        SDL_GetPixelFormatName(image.format),
                        SDL_GetPixelFormatName(<SDL_PixelFormat>target_fmt),
                        SDL_GetError()))
                return None
            else:
                fimage = image2

        pixels = (<char *>fimage.pixels)[:fimage.pitch * fimage.h]
        return (fimage.w, fimage.h, fmt, pixels, fimage.pitch)
    finally:
        if image2:
            SDL_DestroySurface(image2)


def load_from_filename(filename):
    cdef bytes c_filename = filename.encode('utf-8')
    cdef SDL_Surface *image = IMG_Load(c_filename)
    if image == NULL:
        return
    try:
        return load_from_surface(image)
    finally:
        if image:
            SDL_DestroySurface(image)

def load_from_memory(bytes data):
    cdef SDL_IOStream *rw = NULL
    cdef SDL_Surface *image = NULL
    cdef char *c_data = data

    rw = SDL_IOFromMem(c_data, <int>len(data))
    if rw == NULL:
        return

    image = IMG_Load_IO(rw, 0)
    if image == NULL:
        return

    try:
        return load_from_surface(image)
    finally:
        if image:
            SDL_DestroySurface(image)
        if rw:
            SDL_CloseIO(rw)
