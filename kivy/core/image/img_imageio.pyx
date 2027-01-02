# distutils: language = c++

'''
ImageIO OSX framework
=====================

Image loader implementation based on CoreGraphics OSX framework.

.. todo::

    clean all unused definitions
    handle all errors cases
    add documentation

'''

__all__ = ('ImageLoaderImageIO', )

from io import BytesIO

from kivy.config import Config
from kivy.core.image import (
    ImageLoaderBase, ImageData, ImageLoader, _is_animated_webp)
from kivy.logger import Logger

from libcpp cimport bool
from libc.stdlib cimport free
from libc.string cimport memcmp, memcpy, memset

ctypedef unsigned long size_t
ctypedef signed long CFIndex

cdef unsigned int kCFStringEncodingUTF8 = 0x08000100

cdef extern from "stdlib.h" nogil:
    void* calloc(size_t, size_t)

cdef extern from "CoreGraphics/CGDataProvider.h" nogil:
    ctypedef void *CFDataRef
    unsigned char *CFDataGetBytePtr(CFDataRef)

    ctypedef struct CGPoint:
        float x
        float y

    ctypedef struct CGSize:
        float width
        float height

    ctypedef struct CGRect:
        CGPoint origin
        CGSize size

    CGRect CGRectMake(float, float, float, float)

cdef extern from "CoreFoundation/CFBase.h" nogil:
    ctypedef void *CFAllocatorRef
    ctypedef void *CFStringRef
    ctypedef void *CFTypeRef
    CFStringRef CFStringCreateWithCString(CFAllocatorRef alloc, char *cStr,
            int encoding)

    void CFRelease(CFTypeRef cf)

cdef extern from "CoreFoundation/CFURL.h" nogil:
    ctypedef void *CFURLRef
    CFURLRef CFURLCreateFromFileSystemRepresentation(
            CFAllocatorRef, unsigned char *, CFIndex, bool)

cdef extern from "CoreFoundation/CFDictionary.h":
    ctypedef void *CFDictionaryRef

cdef extern from "CoreFoundation/CoreFoundation.h" nogil:
    CFDataRef CFDataCreate(
                CFAllocatorRef, const unsigned char *, CFIndex length)
    ctypedef void *CFMutableDataRef
    CFMutableDataRef CFDataCreateMutable(CFAllocatorRef, CFIndex capacity)
    CFIndex CFDataGetLength(CFDataRef)

cdef extern from "CoreGraphics/CGImage.h" nogil:
    ctypedef void *CGImageRef
    void CGImageRelease(CGImageRef image)
    size_t CGImageGetWidth(CGImageRef)
    size_t CGImageGetHeight(CGImageRef)
    int kCGImageAlphaNone
    int kCGImageAlphaNoneSkipLast
    int kCGImageAlphaNoneSkipFirst
    int kCGImageAlphaFirst
    int kCGImageAlphaLast
    int kCGImageAlphaPremultipliedLast
    int kCGImageAlphaPremultipliedFirst
    int kCGBitmapByteOrder32Host

cdef extern from "CoreGraphics/CGColorSpace.h" nogil:
    ctypedef void *CGColorSpaceRef
    CGColorSpaceRef CGColorSpaceCreateDeviceRGB()
    void CGColorSpaceRelease(CGColorSpaceRef cs)

cdef extern from "CoreGraphics/CGImage.h" nogil:
    ctypedef void *CGDataProviderRef
    ctypedef unsigned int CGBitmapInfo
    ctypedef int CGColorRenderingIntent
    CGColorRenderingIntent kCGRenderingIntentDefault
    CGDataProviderRef CGDataProviderCreateWithCFData(CFDataRef data)
    void CGDataProviderRelease(CGDataProviderRef provider)
    CFDataRef CGDataProviderCopyData(CGDataProviderRef provider)
    CGDataProviderRef CGImageGetDataProvider(CGImageRef image)
    CGImageRef CGImageCreate(
        size_t width, size_t height, size_t bitsPerComponent,
        size_t bitsPerPixel, size_t bytesPerRow, CGColorSpaceRef space,
        CGBitmapInfo bitmapInfo, CGDataProviderRef provider,
        const double *decode, bool shouldInterpolate,
        CGColorRenderingIntent intent)

cdef extern from "CoreGraphics/CGContext.h" nogil:
    ctypedef void *CGContextRef
    void CGContextRelease(CGContextRef c)
    void CGContextDrawImage(CGContextRef, CGRect, CGImageRef)
    int kCGBlendModeCopy
    int kCGBlendModeNormal
    void CGContextSetBlendMode(CGContextRef, int)

cdef extern from "CoreGraphics/CGBitmapContext.h" nogil:
    CGContextRef CGBitmapContextCreate(
       void *data, size_t width, size_t height, size_t bitsPerComponent,
       size_t bytesPerRow, CGColorSpaceRef colorspace, unsigned int bitmapInfo)

cdef extern from "ImageIO/CGImageSource.h" nogil:
    ctypedef void *CGImageSourceRef
    CGImageSourceRef CGImageSourceCreateWithURL(
            CFURLRef, CFDictionaryRef)
    CGImageRef CGImageSourceCreateImageAtIndex(
            CGImageSourceRef, size_t, CFDictionaryRef)
    CGImageSourceRef CGImageSourceCreateWithData(
            CFDataRef data, CFDictionaryRef options)
    size_t CGImageSourceGetCount(CGImageSourceRef)

cdef extern from "ImageIO/CGImageDestination.h" nogil:
    ctypedef void *CGImageDestinationRef
    CGImageDestinationRef CGImageDestinationCreateWithData(
        CFMutableDataRef, CFStringRef, size_t, CFDictionaryRef)
    void CGImageDestinationAddImage(CGImageDestinationRef idst,
        CGImageRef image, CFDictionaryRef properties)
    int CGImageDestinationFinalize(CGImageDestinationRef idst)

cdef extern from "Accelerate/Accelerate.h" nogil:
    ctypedef struct vImage_Buffer:
        void *data
        int width
        int height
        size_t rowBytes

    int vImagePermuteChannels_ARGB8888(
            vImage_Buffer *src, vImage_Buffer *dst, unsigned char *permuteMap,
            int flags)


cdef extern from "img_imageio_implem.mm":
    cppclass KivyImageIOProviderSupportedExtensionList:
        int count()
        char* get(int index)

    cppclass KivyImageIOProvider:
        KivyImageIOProvider()
        KivyImageIOProviderSupportedExtensionList* supported_source_image_extensions

    bool kivy_imageio_is_gif(CGImageSourceRef source) nogil


def is_too_large(count, width, height, name):
    # All frames of an animation are in memory at once, and they aren't
    # compressed there. If they need too much, only the first frame is loaded.
    limit = Config.getdefaultint('image', 'max_animation_size', 256)
    size = -(-count * width * height * 4 // 1024 ** 2)  # in MB, rounded up
    if count == 1 or limit <= 0 or size <= limit:
        return False
    Logger.warning(
        f'Image: imageio only loads the first frame of the animation <{name}>, '
        f'because all {count} frames need {size} MB of memory. The limit is '
        f'{limit} MB, see [image] max_animation_size in the configuration. '
        "image_provider='pil' has no limit, but needs Pillow."
    )
    return True


def load_image_data(bytes _url, bytes _data=None, name=None):
    # Return a list of (width, height, format, pixels), one for each frame.
    cdef size_t width, height, index, count = 1
    cdef char *r_data = NULL
    cdef CGImageSourceRef source = c_create_image_source(_url, _data)
    if source == NULL:
        raise ValueError("No image to load at {}".format(_url))

    frames = []
    # Other formats also have files with many images, but those are pages
    # (tiff) or sizes (ico). For webp, there is load_animated_webp().
    if kivy_imageio_is_gif(source):
        count = CGImageSourceGetCount(source)
    try:
        for index in range(count):
            with nogil:
                c_load_image_data(source, index, &width, &height, &r_data)
            if r_data == NULL:
                # Keep the frames before a damaged one.
                break
            frames.append((width, height, 'rgba', r_data[:width * height * 4]))
            free(r_data)
            if index == 0 and is_too_large(count, width, height, name):
                break
    finally:
        CFRelease(source)
    if not frames:
        raise ValueError("No image to load at {}".format(_url))
    return frames


def load_animated_webp(bytes _data, name=None):
    # Return a list of frames like load_image_data().
    # ImageIO can load them too, but it decodes all earlier frames again for
    # each frame. So give it one frame after the other, and draw them over
    # each other here.
    cdef size_t x, y, width, height, length
    cdef size_t canvas_width = int.from_bytes(_data[24:27], 'little') + 1
    cdef size_t canvas_height = int.from_bytes(_data[27:30], 'little') + 1
    cdef size_t stride = canvas_width * 4
    cdef bool blend
    cdef char *pixels = NULL
    cdef char *canvas
    cdef char *corner
    cdef CGImageSourceRef source

    images = list(split_animated_webp(_data))
    if is_too_large(len(images), canvas_width, canvas_height, name):
        del images[1:]

    frames = []
    length = stride * canvas_height
    canvas = <char *>calloc(length, 1)
    if canvas == NULL:
        raise MemoryError()
    try:
        for x, y, flags, image in images:
            source = c_create_image_source(None, image)
            if source == NULL:
                break
            with nogil:
                c_load_image_data(source, 0, &width, &height, &pixels)
                CFRelease(source)
            if pixels == NULL:
                # Keep the frames before a damaged one.
                break
            if x + width > canvas_width or y + height > canvas_height:
                free(pixels)
                break
            corner = canvas + y * stride + x * 4
            blend = not flags & 2
            with nogil:
                c_draw_frame(corner, stride, pixels, width, height, blend)
                free(pixels)
            frames.append(
                (canvas_width, canvas_height, 'rgba', canvas[:length]))
            if flags & 1:
                for y in range(height):
                    memset(corner + y * stride, 0, width * 4)
    finally:
        free(canvas)
    if not frames:
        raise ValueError("No image to load")
    return frames


def split_animated_webp(data):
    # Yield the position and the flags of each frame, and an animated webp
    # file with this frame only:
    # https://developers.google.com/speed/webp/docs/riff_container
    def number(position, size):
        return int.from_bytes(data[position:position + size], 'little')

    header = None
    start = 12
    while True:
        size = number(start + 4, 4)
        end = start + 8 + size + size % 2
        if end > len(data):
            return
        if data[start:start + 4] == b'ANMF':
            if header is None:
                # What comes before the first frame, like a color profile.
                header = data[30:start]
            frame_size = data[start + 14:start + 20]
            image = b''.join((
                b'WEBP', data[12:24], frame_size, header,
                data[start:start + 8], bytes(6), data[start + 14:end]))
            yield (
                number(start + 8, 3) * 2, number(start + 11, 3) * 2,
                number(start + 23, 1),
                b'RIFF' + len(image).to_bytes(4, 'little') + image)
        start = end


cdef void c_draw_frame(
        char *canvas, size_t stride, const char *pixels, size_t width,
        size_t height, bool blend) noexcept nogil:
    # The colors are already multiplied by the alpha value.
    cdef size_t row, i
    cdef unsigned int rest
    for row in range(height):
        if blend:
            for i in range(width * 4):
                rest = 255 - <unsigned char>pixels[i | 3]
                canvas[i] = <char>(<unsigned char>pixels[i] + (
                    <unsigned char>canvas[i] * rest + 127) // 255)
        else:
            memcpy(canvas, pixels, width * 4)
        canvas += stride
        pixels += width * 4


cdef CGImageSourceRef c_create_image_source(bytes _url, bytes _data):
    cdef CFTypeRef origin
    cdef CGImageSourceRef source = NULL

    if _data is not None:
        # The copy belongs to CoreFoundation, which frees it when it's done.
        origin = CFDataCreate(NULL, _data, len(_data))
        if origin != NULL:
            source = CGImageSourceCreateWithData(<CFDataRef>origin, NULL)
    else:
        origin = CFURLCreateFromFileSystemRepresentation(
            NULL, _url, len(_url), False)
        if origin != NULL:
            source = CGImageSourceCreateWithURL(<CFURLRef>origin, NULL)
    if origin != NULL:
        CFRelease(origin)
    return source


cdef void c_load_image_data(
        CGImageSourceRef myImageSourceRef, size_t index, size_t *width,
        size_t *height, char **r_data) noexcept nogil:
    # load an image of the source with CoreGraphics, and output an RGBA string.
    width[0] = height[0] = 0
    r_data[0] = NULL

    cdef CGImageRef myImageRef = CGImageSourceCreateImageAtIndex(
        myImageSourceRef, index, NULL)
    if myImageRef == NULL:
        return
    width[0] = CGImageGetWidth(myImageRef)
    height[0] = CGImageGetHeight(myImageRef)
    cdef CGRect rect = CGRectMake(0, 0, width[0], height[0])
    cdef CGColorSpaceRef space = CGColorSpaceCreateDeviceRGB()
    cdef vImage_Buffer src
    cdef vImage_Buffer dest
    dest.height = src.height = height[0]
    dest.width = src.width = width[0]
    dest.rowBytes = src.rowBytes = width[0] * 4
    src.data = calloc(width[0] * 4, height[0])

    # endianness:  kCGBitmapByteOrder32Little = (2 << 12)
    # (2 << 12) | kCGImageAlphaPremultipliedLast)
    cdef CGContextRef myBitmapContext = CGBitmapContextCreate(
            src.data, width[0], height[0], 8, width[0] * 4, space,
            kCGBitmapByteOrder32Host | kCGImageAlphaNoneSkipFirst)

    CGContextSetBlendMode(myBitmapContext, kCGBlendModeCopy)
    CGContextDrawImage(myBitmapContext, rect, myImageRef)

    # convert to RGBA using Accelerate framework
    cdef unsigned char *pmap = [2, 1, 0, 3]
    if c_is_drawn(myImageRef, <char *>src.data, width[0] * height[0] * 4):
        dest.data = r_data[0] = <char *>calloc(width[0] * 4, height[0])
        vImagePermuteChannels_ARGB8888(&src, &dest, pmap, 0)

    # release everything
    CFRelease(myImageRef)
    CGContextRelease(myBitmapContext)
    CGColorSpaceRelease(space)
    free(src.data)
    #free(dest.data)  # this part is freed by the caller.


cdef bool c_is_drawn(
        CGImageRef image, const char *pixels, size_t length) noexcept nogil:
    # ImageIO also returns an image for a damaged frame, but doesn't draw
    # anything then. A transparent frame looks the same, but its data exists.
    if pixels == NULL:
        return False
    if pixels[0] != 0 or memcmp(pixels, pixels + 1, length - 1) != 0:
        return True
    cdef CFDataRef data = CGDataProviderCopyData(CGImageGetDataProvider(image))
    if data == NULL:
        return False
    CFRelease(data)
    return True


def save_image_rgba(filename, width, height, data, flipped):
    # compatibility, could be removed i guess
    save_image(filename, width, height, 'rgba', data, flipped)


def save_image(filenm, width, height, fmt, data, flipped):
    # save a RGBA string into filename using CoreGraphics

    # FIXME only png output are accepted.
    # the day we want to support another output format, we need to adapt the
    # ctype variable: "public.png" is not a name, but a domain that represent
    # the type of the output file. So we need to map the extension of the
    # filename into a CoreGraphics image domain type.

    cdef bytes fileformat = b'public.png'
    cdef bytes filename = <bytes>filenm.encode('utf-8')
    if filename.endswith(b'.png'):
        fileformat = b'public.png'
    if filename.endswith(b'.jpg') or filename.endswith(b'.jpeg'):
        fileformat = b'public.jpeg'

    cdef int fmt_length = 3
    cdef int alpha_info = kCGImageAlphaNone
    if fmt == 'rgba':
        fmt_length = 4
        if fileformat == b'public.jpeg':
            # JPEG has no alpha channel: keep the colors, ignore the alpha.
            alpha_info = kCGImageAlphaNoneSkipLast
        else:
            alpha_info = kCGImageAlphaLast

    cdef bytes pixels = bytes(data)
    cdef int row_length = fmt_length * width
    if flipped:
        pixels = b''.join([
            pixels[row * row_length:(row + 1) * row_length]
            for row in reversed(range(height))])

    # Create the image directly from the pixels. A CGBitmapContext supports
    # neither straight (not premultiplied) alpha nor 24 bits per pixel.
    cdef CGColorSpaceRef colorSpace = CGColorSpaceCreateDeviceRGB()
    cdef CFDataRef pixelData = CFDataCreate(
        NULL, <const unsigned char *><char *>pixels, len(pixels))
    cdef CGDataProviderRef provider = CGDataProviderCreateWithCFData(pixelData)
    cdef CGImageRef cgImage = CGImageCreate(
        width, height,
        8, # bitsPerComponent
        8 * fmt_length, # bitsPerPixel
        row_length, # bytesPerRow
        colorSpace,
        <CGBitmapInfo>alpha_info,
        provider, NULL, False, kCGRenderingIntentDefault)

    cdef CFStringRef ctype = CFStringCreateWithCString(NULL,
            fileformat, kCFStringEncodingUTF8)

    # ImageIO doesn't notice if only a part of a file is written. So the file
    # is created in memory first.
    cdef CFMutableDataRef encoded = CFDataCreateMutable(NULL, 0)
    cdef CGImageDestinationRef dest = CGImageDestinationCreateWithData(
        encoded, ctype, 1, NULL)
    cdef bytes result = None

    if dest != NULL:
        CGImageDestinationAddImage(dest, cgImage, NULL)
        if CGImageDestinationFinalize(dest):
            result = (<char *>CFDataGetBytePtr(encoded))[:CFDataGetLength(encoded)]
        CFRelease(dest)

    # Release everything
    CFRelease(encoded)
    CFRelease(ctype)
    CGImageRelease(cgImage)
    CGDataProviderRelease(provider)
    CFRelease(pixelData)
    CGColorSpaceRelease(colorSpace)

    if result is None:
        raise OSError(f'Unable to save image: {filenm}')
    with open(filenm, 'wb') as file:
        file.write(result)


cdef class _ImageIOInterface:
    cdef KivyImageIOProvider* _provider

    def __cinit__(self):
        self._provider = new KivyImageIOProvider()

    def __dealloc__(self):
        del self._provider

    cdef list get_supported_source_extensions(self):
        cdef list ret = []
        for i in range(self._provider.supported_source_image_extensions.count()):
            ret.append(self._provider.supported_source_image_extensions.get(i).decode('utf-8'))
        return ret

# A list of the supported source extensions is served by the static method
# extensions() of the ImageLoaderImageIO class.
# To avoid the creation of a new _ImageIOInterface object each time we need to
# get the list of supported extensions, we create a single use object and get
# the list of supported extensions at the module level.
cdef list _supported_source_extensions = _ImageIOInterface().get_supported_source_extensions()

class ImageLoaderImageIO(ImageLoaderBase):
    '''Image loader based on ImageIO OS X Framework
    '''
    _provider_name = 'imageio'

    @staticmethod
    def extensions():
        return _supported_source_extensions

    def load(self, filename):
        # FIXME: if the filename is unicode, the loader is failing.
        if self._inline:
            data = filename.read()
            if _is_animated_webp(None, BytesIO(data), 0):
                frames = load_animated_webp(data, self.filename)
            else:
                frames = load_image_data(None, data, self.filename)
        elif _is_animated_webp(filename, None, None):
            with open(filename, 'rb') as file:
                frames = load_animated_webp(file.read(), filename)
        else:
            frames = load_image_data(filename.encode('utf-8'), None, filename)
        return [ImageData(*frame, source=filename) for frame in frames]

    @staticmethod
    def can_save(fmt, is_bytesio_like):
        if is_bytesio_like:
            return False
        return fmt in ImageLoaderImageIO.extensions()

    @staticmethod
    def can_load_memory():
        return True

    @staticmethod
    def save(filename, width, height, pixelfmt, pixels, flipped=False,
             imagefmt=None):
        save_image(filename, width, height, pixelfmt, pixels, flipped)
        return True

# register
ImageLoader.register(ImageLoaderImageIO)
