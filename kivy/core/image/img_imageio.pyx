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

from kivy.logger import Logger
from kivy.core.image import ImageLoaderBase, ImageData, ImageLoader

from libcpp cimport bool
from libc.stdlib cimport free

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
    CFDataRef CFDataCreateWithBytesNoCopy(
                CFAllocatorRef, const unsigned char *, int length,
                CFAllocatorRef)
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
    CGImageRef CGImageSourceCreateWithData(
            CFDataRef data, CFDictionaryRef options)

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


def load_image_data(bytes _url, bytes _data=None):
    cdef size_t width, height
    cdef char *r_data = NULL
    cdef size_t datalen = 0
    cdef char *c_url = NULL
    cdef char *c_data = NULL
    if _url:
        c_url = _url
        datalen = len(_url)
    if _data:
        c_data = _data
        datalen = len(_data)
    c_load_image_data(c_url, c_data, datalen, &width, &height, &r_data)
    if r_data == NULL:
        raise ValueError("No image to load at {}".format(_url))
    py_data = r_data[:width * height * 4]
    free(r_data)
    return (width, height, 'rgba', py_data)


cdef void c_load_image_data(char *_url, char *_data, size_t datalen, size_t *width, size_t
        *height, char **r_data) nogil:
    # load an image from the _url with CoreGraphics, and output an RGBA string.
    cdef CFURLRef url = NULL
    cdef CGImageSourceRef myImageSourceRef
    cdef CFDataRef dataref = NULL

    width[0] = height[0] = 0
    r_data[0] = NULL

    if _data != NULL:
        dataref = CFDataCreateWithBytesNoCopy(
            NULL, <const unsigned char*>_data, datalen, NULL)
        myImageSourceRef = CGImageSourceCreateWithData(dataref, NULL)
        if not myImageSourceRef:
            CFRelease(dataref)
            return
    else:
        url = CFURLCreateFromFileSystemRepresentation(NULL, <unsigned char *>_url, datalen, 0)
        myImageSourceRef = CGImageSourceCreateWithURL(url, NULL)
        if not myImageSourceRef:
            CFRelease(url)
            return
    cdef CGImageRef myImageRef = CGImageSourceCreateImageAtIndex(myImageSourceRef, 0, NULL)
    width[0] = CGImageGetWidth(myImageRef)
    height[0] = CGImageGetHeight(myImageRef)
    if myImageRef == NULL:
        CFRelease(myImageSourceRef)
        return
    cdef CGRect rect = CGRectMake(0, 0, width[0], height[0])
    cdef CGColorSpaceRef space = CGColorSpaceCreateDeviceRGB()
    cdef vImage_Buffer src
    cdef vImage_Buffer dest
    dest.height = src.height = height[0]
    dest.width = src.width = width[0]
    dest.rowBytes = src.rowBytes = width[0] * 4
    src.data = calloc(width[0] * 4, height[0])
    dest.data = r_data[0] = <char *>calloc(width[0] * 4, height[0])

    # endianness:  kCGBitmapByteOrder32Little = (2 << 12)
    # (2 << 12) | kCGImageAlphaPremultipliedLast)
    cdef CGContextRef myBitmapContext = CGBitmapContextCreate(
            src.data, width[0], height[0], 8, width[0] * 4, space,
            kCGBitmapByteOrder32Host | kCGImageAlphaNoneSkipFirst)

    CGContextSetBlendMode(myBitmapContext, kCGBlendModeCopy)
    CGContextDrawImage(myBitmapContext, rect, myImageRef)

    # convert to RGBA using Accelerate framework
    cdef unsigned char *pmap = [2, 1, 0, 3]
    vImagePermuteChannels_ARGB8888(&src, &dest, pmap, 0)

    # release everything
    CGImageRelease(<CGImageRef>myImageSourceRef)
    CFRelease(myImageRef)
    CGContextRelease(myBitmapContext)
    CGColorSpaceRelease(space)
    free(src.data)
    #free(dest.data)  # this part is freed by the caller.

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
            ret = load_image_data(None, data)
        else:
            ret = load_image_data(filename.encode('utf-8'))
        if ret is None:
            Logger.warning('Image: Unable to load image <%s>' % filename)
            raise Exception('Unable to load image')
        w, h, imgtype, data = ret
        return [ImageData(w, h, imgtype, data, source=filename)]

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
