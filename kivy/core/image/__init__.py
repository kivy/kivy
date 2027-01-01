'''
Image
=====

Core classes for loading images and converting them to a
:class:`~kivy.graphics.texture.Texture`. The raw image data can be keep in
memory for further access.

.. versionchanged:: 1.11.0

    Add support for argb and abgr image data

In-memory image loading
-----------------------

.. versionadded:: 1.9.0

    Official support for in-memory loading. Not all the providers support it,
    but currently SDL3, pil and imageio work.

To load an image with a filename, you would usually do::

    from kivy.core.image import Image as CoreImage
    im = CoreImage("image.png")

You can also load the image data directly from a memory block. Instead of
passing the filename, you'll need to pass the data as a BytesIO object
together with an "ext" parameter. Both are mandatory::

    import io
    from kivy.core.image import Image as CoreImage
    data = io.BytesIO(open("image.png", "rb").read())
    im = CoreImage(data, ext="png")

By default, the image will not be cached as our internal cache requires a
filename. If you want caching, add a filename that represents your file (it
will be used only for caching)::

    import io
    from kivy.core.image import Image as CoreImage
    data = io.BytesIO(open("image.png", "rb").read())
    im = CoreImage(data, ext="png", filename="image.png")

Data URI loading
----------------

Images can be loaded directly from data URIs without needing to save them to disk first.
This is useful for embedding small images directly in your code or loading images
from web APIs that return base64-encoded data.

Data URIs must follow the standard format::

    data:image/<type>[;<options>],<data>

Where:
    - `<type>`: The image format (e.g., 'png', 'jpeg', 'gif', 'webp')
    - `<options>`: Optional parameters, separated by semicolons. Currently, supports:
        - `base64`: Indicates the data is base64-encoded (recommended)
    - `<data>`: The image data, either as raw bytes or base64-encoded string

Typical usage with Image widget
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The most common way to use data URIs is with the :class:`~kivy.uix.image.Image` widget,
which handles positioning, scaling, and other display logic::

    from kivy.uix.image import Image

    # Load a base64-encoded PNG image
    data_uri = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAUA..."
    img = Image(source=data_uri)

In KV language::

    Image:
        source: 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAUA...'

Advanced usage with CoreImage
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

For custom canvas instructions or more control over texture rendering,
you can use CoreImage directly::

    from kivy.core.image import Image as CoreImage

    # Load and get the texture
    data_uri = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAUA..."
    core_img = CoreImage(data_uri)
    texture = core_img.texture

In KV language for custom widgets::

    <MyWidget>:
        canvas:
            Rectangle:
                pos: self.pos
                size: self.size
                texture: CoreImage('data:image/png;base64,iVBORw0KGg...').texture

**Important notes:**

- Images loaded from data URIs are automatically set to `nocache=True` and will not be
cached
- The image type must be supported by one of Kivy's image providers
(png, jpeg, gif, etc.)
- Base64 encoding is recommended for binary image formats (PNG, JPEG, etc.)
- For large images, consider using the BytesIO method instead for better memory
efficiency

Converting a file to a data URI
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Here's how to convert an existing image file to a data URI::

    import base64
    from kivy.uix.image import Image

    # Read and encode an image file
    with open("image.png", "rb") as f:
        encoded = base64.b64encode(f.read()).decode('utf-8')

    # Create data URI and load
    data_uri = f"data:image/png;base64,{encoded}"
    img = Image(source=data_uri)


Saving an image
---------------

A CoreImage can be saved to a file::

    from kivy.core.image import Image as CoreImage
    image = CoreImage(...)
    image.save("/tmp/test.png")

Or you can get the bytes (new in `1.11.0`):

    import io
    from kivy.core.image import Image as CoreImage
    data = io.BytesIO()
    image = CoreImage(...)
    image.save(data, fmt="png")
    png_bytes = data.read()

Provider selection
------------------

.. versionadded:: 3.0.0

By default, Kivy automatically selects an image provider based on platform
defaults and file type. You can override this to use a specific provider.

Querying available providers
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

To see which providers are available on your system::

    from kivy.core.image import Image as CoreImage
    print(CoreImage.available_providers())  # e.g., ['sdl3', 'pil', 'imageio']

Using ``image_provider`` parameter
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Specify a provider when loading an image::

    from kivy.core.image import Image as CoreImage

    # Load with PIL provider
    img = CoreImage.load('photo.jpg', image_provider='pil')

    # Or when creating an Image directly
    img = CoreImage('photo.jpg', image_provider='sdl3')

Provider URI scheme
~~~~~~~~~~~~~~~~~~~

For graphics instructions (Rectangle, BorderImage, etc.) where you cannot pass
extra parameters, use the ``@image_provider:`` URI scheme::

    @image_provider:providername(path/to/image.ext)

An optional parameter block in square brackets can appear between the provider
name and the path. Parameters are ``key=value`` pairs separated by commas::

    @image_provider:providername[key=value,key2=value2](path/to/image.ext)

The ``size`` parameter sets the minimum rasterization size in pixels for
``thorvg_svg`` and ``resvg_svg``, overriding the ``[svg] default_size``
configuration setting. The result is still capped at ``[svg] max_size``
(``4096`` by default), so a request that would exceed the cap, either
because ``size`` is larger or because the aspect ratio pushes the longer
side past it, is scaled down and a debug message reports the capped size.
Set ``[svg] max_size`` to ``0`` to remove the cap.

For example, to rasterize at a minimum of 256 pixels::

    @image_provider:thorvg_svg[size=256](icons/house.svg)
    @image_provider:resvg_svg[size=256](icons/house.svg)

The ``resvg_svg`` provider is available after installing ``kivy[resvg]``.

Example in Python::

    from kivy.graphics import Rectangle

    with widget.canvas:
        Rectangle(source='@image_provider:pil(images/photo.png)')

    # SVG rasterized with 128 px minimum floor (scales up if native size is
    # smaller; leaves native size unchanged if it already exceeds 128)
    with widget.canvas:
        Rectangle(source='@image_provider:thorvg_svg[size=128](icons/house.svg)')

Example in KV language::

    <MyWidget>:
        canvas:
            Rectangle:
                source: '@image_provider:sdl3(images/background.png)'
                pos: self.pos
                size: self.size

The path inside the parentheses is resolved using :func:`~kivy.resources.resource_find`.

SVG images and mipmap
~~~~~~~~~~~~~~~~~~~~~

The ``@image_provider:`` URI controls rasterization size but not mipmap
generation. To create an SVG texture with mipmaps for use in canvas
instructions, load it explicitly via :class:`~kivy.core.image.Image`::

    from kivy.core.image import Image as CoreImage
    from kivy.graphics import Rectangle

    tex = CoreImage('icons/house.svg', mipmap=True).texture

    with widget.canvas:
        Rectangle(texture=tex, pos=self.pos, size=self.size)

The texture is cached (keyed by filename, mipmap flag, and any explicit provider
or render size), so repeated calls with the same arguments return the cached
result without re-rasterizing.

Strict mode
~~~~~~~~~~~

By default, if a requested provider is unavailable or fails, Kivy logs a warning
and falls back to other providers. Enable strict mode to raise exceptions instead::

    import os
    os.environ['KIVY_PROVIDER_STRICT'] = '1'
    import kivy

In strict mode:

- Invalid provider names raise ``ValueError``
- Provider load failures raise ``Exception``
- No fallback to other providers occurs

This is useful during development to catch configuration errors immediately.

Zip file image sequences
~~~~~~~~~~~~~~~~~~~~~~~~

Kivy can load multiple images from a zip file as an animated sequence. When you
load a zip file, all images inside are extracted and combined into a single
Image object with multiple frames::

    from kivy.core.image import Image as CoreImage
    anim = CoreImage('sprites.zip')

If you specify an ``image_provider``, it will be applied to **all** images
within the zip archive::

    # All images in the zip will be loaded using PIL
    anim = CoreImage('sprites.zip', image_provider='pil')

Note that in strict mode, if the specified provider cannot load any image in
the zip, a ``ValueError`` will be raised immediately.

Animated webp files
~~~~~~~~~~~~~~~~~~~

The ``sdl3`` and ``imageio`` providers only load the first frame of an animated
``webp`` file, and both come before ``pil`` in the default order. To play the
animation, install Pillow and request its provider::

    from kivy.core.image import Image as CoreImage
    anim = CoreImage('anim.webp', image_provider='pil')

In KV language::

    Image:
        source: 'anim.webp'
        image_provider: 'pil'

If only the first frame was loaded, Kivy logs a warning.

'''
import os
import re
from base64 import b64decode
from urllib.parse import unquote_to_bytes
from filetype import guess_extension

__all__ = ('Image', 'ImageLoader', 'ImageData')


def _parse_uri_params(params_str):
    """Parse a URI parameter string into a dict of typed values.

    Accepts a comma-separated list of ``key=value`` pairs, e.g.
    ``"size=512"`` → ``{"size": 512}``.  Integer-looking values are
    converted to ``int``; all others remain strings.  Returns an empty
    dict for *None* or empty input.
    """
    if not params_str:
        return {}
    result = {}
    for token in params_str.split(','):
        token = token.strip()
        if '=' not in token:
            continue
        key, _, val = token.partition('=')
        key = key.strip()
        val = val.strip()
        try:
            result[key] = int(val)
        except ValueError:
            result[key] = val
    return result

from kivy.event import EventDispatcher
from kivy.core import core_register_libs, load_with_provider_selection, \
    get_provider_modules, make_provider_tuple
from kivy.logger import Logger
from kivy.cache import Cache
from kivy.clock import Clock
from kivy.atlas import Atlas
from kivy.resources import resource_find, _provider_uri_re
from kivy.utils import platform, path_to_str
from kivy.setupconfig import USE_SDL3
import zipfile
from collections.abc import Sequence
from functools import partial
from io import BytesIO

# late binding
Texture = TextureRegion = None

# register image caching only for keep_data=True
Cache.register('kv.image', timeout=60)
Cache.register('kv.atlas')


class ImageData(object):
    '''Container for images and mipmap images.
    The container will always have at least the mipmap level 0.
    '''

    __slots__ = ('fmt', 'mipmaps', 'source', 'flip_vertical', 'source_image')
    _supported_fmts = ('rgb', 'bgr', 'rgba', 'bgra', 'argb', 'abgr',
                       's3tc_dxt1', 's3tc_dxt3', 's3tc_dxt5', 'pvrtc_rgb2',
                       'pvrtc_rgb4', 'pvrtc_rgba2', 'pvrtc_rgba4', 'etc1_rgb8')

    def __init__(self, width, height, fmt, data, source=None,
                 flip_vertical=True, source_image=None,
                 rowlength=0):
        assert fmt in ImageData._supported_fmts

        #: Decoded image format, one of a available texture format
        self.fmt = fmt

        #: Data for each mipmap.
        self.mipmaps = {}
        self.add_mipmap(0, width, height, data, rowlength)

        #: Image source, if available
        self.source = source

        #: Indicate if the texture will need to be vertically flipped
        self.flip_vertical = flip_vertical

        # the original image, which we might need to save if it is a memoryview
        self.source_image = source_image

    def release_data(self):
        mm = self.mipmaps
        for item in mm.values():
            item[2] = None
            self.source_image = None

    @property
    def width(self):
        '''Image width in pixels.
        (If the image is mipmapped, it will use the level 0)
        '''
        return self.mipmaps[0][0]

    @property
    def height(self):
        '''Image height in pixels.
        (If the image is mipmapped, it will use the level 0)
        '''
        return self.mipmaps[0][1]

    @property
    def data(self):
        '''Image data.
        (If the image is mipmapped, it will use the level 0)
        '''
        return self.mipmaps[0][2]

    @property
    def rowlength(self):
        '''Image rowlength.
        (If the image is mipmapped, it will use the level 0)

        .. versionadded:: 1.9.0
        '''
        return self.mipmaps[0][3]

    @property
    def size(self):
        '''Image (width, height) in pixels.
        (If the image is mipmapped, it will use the level 0)
        '''
        mm = self.mipmaps[0]
        return mm[0], mm[1]

    @property
    def have_mipmap(self):
        return len(self.mipmaps) > 1

    def __repr__(self):
        return ('<ImageData width=%d height=%d fmt=%s '
                'source=%r with %d images>' % (
                    self.width, self.height, self.fmt,
                    self.source, len(self.mipmaps)))

    def add_mipmap(self, level, width, height, data, rowlength=0):
        '''Add a image for a specific mipmap level.

        .. versionadded:: 1.0.7
        '''
        self.mipmaps[level] = [int(width), int(height), data, rowlength]

    def get_mipmap(self, level):
        '''Get the mipmap image at a specific level if it exists

        .. versionadded:: 1.0.7
        '''
        if level == 0:
            return self.width, self.height, self.data, self.rowlength
        assert level < len(self.mipmaps)
        return self.mipmaps[level]

    def iterate_mipmaps(self):
        '''Iterate over all mipmap images available.

        .. versionadded:: 1.0.7
        '''
        mm = self.mipmaps
        for x in range(len(mm)):
            item = mm.get(x, None)
            if item is None:
                raise Exception('Invalid mipmap level, found empty one')
            yield x, item[0], item[1], item[2], item[3]


def _build_cache_key_suffix(image_provider=None, render_size=None):
    parts = []
    if image_provider:
        parts.append(f'provider={image_provider.lower()}')
    if render_size is not None:
        parts.append(f'size={render_size}')
    if not parts:
        return ''
    return '|' + '|'.join(parts)


class ImageLoaderBase(object):
    '''Base to implement an image loader.'''

    _provider_name = None
    # Internal provider name used for registration.
    # This must be set by provider implementations. Use
    # Image.available_providers() to query available provider names.

    _reload_filename = None
    # Where Texture.reload() finds the image, if that isn't `filename`.

    def __init__(self, filename, **kwargs):
        self._mipmap = kwargs.get('mipmap', False)
        self.keep_data = kwargs.get('keep_data', False)
        self._nocache = kwargs.get('nocache', False)
        self._ext = kwargs.get('ext')
        self._inline = kwargs.get('inline')
        self._cache_key_suffix = ''
        self.filename = filename
        if self._inline:
            self._data = self.load(kwargs.get('rawdata'))
        else:
            self._data = self.load(filename)
        self._textures = None

    def load(self, filename):
        '''Load an image'''
        return None

    @staticmethod
    def can_save(fmt, is_bytesio_like=False):
        '''Indicate if the loader can save the Image object

        .. versionchanged:: 1.11.0
            Parameter `fmt` and `is_bytesio_like` added
        '''
        return False

    @staticmethod
    def can_load_memory():
        '''Indicate if the loader can load an image by passing data
        '''
        return False

    @staticmethod
    def save(*largs, **kwargs):
        raise NotImplementedError()

    def _get_texture(self, count, imagedata_provider):
        fname = self.filename
        options = f'{self._mipmap:d}|{count:d}{self._cache_key_suffix}'
        uid = f'{fname}|{options}'
        texture = Cache.get('kv.texture', uid)

        if texture is None:
            imagedata = imagedata_provider()
            if imagedata is None:
                return None
            # Texture.reload() loads the image again with these values
            imagedata.source = (
                f"{'zip|' if fname.endswith('.zip') else ''}{self._nocache}|"
                f'{self._reload_filename or fname}|{options}')
            texture = Texture.create_from_data(
                imagedata, mipmap=self._mipmap)
            if not self._nocache:
                Cache.append('kv.texture', uid, texture)
            if imagedata.flip_vertical:
                texture.flip_vertical()
            if not self.keep_data:
                imagedata.release_data()
        elif (not self.keep_data and count < len(self._data) and
              self._data[count] is not None):
            self._data[count].release_data()

        return texture

    def populate(self):
        self._textures = []
        fname = self.filename
        if __debug__:
            Logger.trace('Image: %r, populate to textures (%d)' %
                         (fname, len(self._data)))

        for count in range(len(self._data)):
            texture = self._get_texture(
                count, partial(self._data.__getitem__, count))
            self._textures.append(texture)

    @property
    def width(self):
        '''Image width
        '''
        return self._data[0].width

    @property
    def height(self):
        '''Image height
        '''
        return self._data[0].height

    @property
    def size(self):
        '''Image size (width, height)
        '''
        return self._data[0].width, self._data[0].height

    @property
    def texture(self):
        '''Get the image texture (created on the first call)
        '''
        if self._textures is None:
            self.populate()
        if self._textures is None:
            return None
        return self._textures[0]

    @property
    def textures(self):
        '''Get the textures list (for mipmapped image or animated image)

        .. versionadded:: 1.0.8

        .. versionchanged:: 3.0.0
            For zip image sequences, this returns a read-only
            :class:`collections.abc.Sequence` that decodes and uploads
            frames lazily on first access.
        '''
        if self._textures is None:
            self.populate()
        return self._textures

    @property
    def nocache(self):
        '''Indicate if the texture will not be stored in the cache

        .. versionadded:: 1.6.0
        '''
        return self._nocache


def _is_ignored_zip_entry(zfilename):
    if zfilename.endswith('/') or zfilename.startswith('__MACOSX/'):
        return True
    name = zfilename.rsplit('/', 1)[-1]
    return not name or name.startswith('.')


def _is_animated_webp(filename, rawdata, start):
    # `rawdata` is None for a file, `start` for a stream that can't seek.
    if rawdata is None:
        try:
            with open(filename, 'rb') as f:
                header = f.read(21)
        except OSError:
            return False
    elif start is None:
        return False
    else:
        rawdata.seek(start)
        header = rawdata.read(21)
    # The animation flag is in the VP8X chunk, always the first one:
    # https://developers.google.com/speed/webp/docs/riff_container
    return (len(header) == 21 and header[:4] == b'RIFF' and
            header[8:16] == b'WEBPVP8X' and bool(header[20] & 0x02))


def _copy_imagedata(src):
    w, h, data, rowlength = src.mipmaps[0]
    copy = ImageData(
        w, h, src.fmt, data,
        source=src.source,
        flip_vertical=src.flip_vertical,
        source_image=src.source_image,
        rowlength=rowlength,
    )
    for level, (mw, mh, mdata, mrowlen) in src.mipmaps.items():
        if level != 0:
            copy.add_mipmap(level, mw, mh, mdata, mrowlen)
    return copy


def _decode_zip_entry(zfile, zfilename, archive_name, image_provider=None,
                      raise_value_error=True, **kwargs):
    try:
        tmpfile = BytesIO(zfile.read(zfilename))
        ext = zfilename.split('.')[-1].lower()
        im = ImageLoader._load_single(
            zfilename, ext,
            image_provider=image_provider,
            rawdata=tmpfile,
            inline=True,
            require_memory=True,
            **kwargs
        )
        if im is not None:
            return im
    except ValueError:
        if raise_value_error:
            raise
    except Exception:
        pass
    Logger.warning('Image: Unable to load image'
                   '<%s> in zip <%s> trying to continue...'
                   % (zfilename, archive_name))
    return None


class _LazyZipTextures(Sequence):
    '''Sequence of textures loaded lazily from a zip archive.'''

    def __init__(self, loader, zfile, frame_names, image_provider=None,
                 load_kwargs=None):
        self._loader = loader
        self._zip = zfile
        self._frame_names = frame_names
        self._image_provider = image_provider
        self._load_kwargs = load_kwargs or {}
        self._textures = [None] * len(frame_names)
        if len(frame_names) <= 1 and self._zip is not None:
            self._zip.close()
            self._zip = None

    def __len__(self):
        return len(self._frame_names)

    def _load_imagedata(self, idx):
        if idx == 0:
            return self._loader._data[0]
        if self._zip is None:
            return None
        zfilename = self._frame_names[idx]
        im = _decode_zip_entry(
            self._zip, zfilename, self._loader.filename,
            image_provider=self._image_provider,
            raise_value_error=False,
            **self._load_kwargs
        )
        if im is not None:
            if self._loader.keep_data:
                self._loader._data[idx] = im._data[0]
            return im._data[0]
        return None

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(len(self)))]
        if index < 0:
            index += len(self._frame_names)
        if index < 0 or index >= len(self._frame_names):
            raise IndexError('texture index out of range')

        if self._textures[index] is not None:
            return self._textures[index]

        texture = self._loader._get_texture(
            index, partial(self._load_imagedata, index))
        if texture is None:
            texture = self[index - 1]
        elif (self._loader.keep_data and
                self._loader._data[index] is None):
            self._load_imagedata(index)
        self._textures[index] = texture

        if (self._zip is not None and
                all(t is not None for t in self._textures[1:])):
            self._zip.close()
            self._zip = None

        return texture

    def __del__(self):
        z = getattr(self, '_zip', None)
        if z is not None:
            z.close()
            self._zip = None


class ImageLoader(object):
    loaders = []
    loaders_by_name = {}

    @staticmethod
    def zip_loader(filename, **kwargs):
        '''Read images from a zip file.

        .. versionadded:: 1.0.8

        Returns an ImageLoaderBase with the first frame decoded in ``_data``
        and remaining frames lazy-loaded on first access via ``textures``.
        '''
        # extract requested provider and internal _lazy flag (if any)
        image_provider = kwargs.pop('image_provider', None)
        lazy = kwargs.pop('_lazy', True)

        # read zip in memory for faster access
        with open(filename, 'rb') as f:
            _file = BytesIO(f.read())
        z = zipfile.ZipFile(_file)
        znamelist = sorted(z.namelist())

        all_image_exts = set()
        all_memory_exts = set()
        for loader in ImageLoader.loaders:
            exts = loader.extensions()
            all_image_exts.update(exts)
            if loader.can_load_memory():
                all_memory_exts.update(exts)

        strict = os.environ.get(
            'KIVY_PROVIDER_STRICT', ''
        ).lower() in ('1', 'true', 'yes')
        provider_exts = None
        if image_provider and strict:
            provider_cls = ImageLoader.loaders_by_name.get(
                image_provider.lower()
            )
            if provider_cls is not None and provider_cls.can_load_memory():
                provider_exts = set(provider_cls.extensions())

        image = None
        first_zfilename = None
        first_idx = -1

        for idx, zfilename in enumerate(znamelist):
            if _is_ignored_zip_entry(zfilename):
                continue
            try:
                im = _decode_zip_entry(
                    z, zfilename, filename,
                    image_provider=image_provider,
                    raise_value_error=True,
                    **kwargs
                )
            except ValueError:
                # Re-raise ValueError (from strict mode provider validation)
                z.close()
                raise
            if im is not None:
                image = im
                first_zfilename = zfilename
                first_idx = idx
                break

        if image is None:
            z.close()
            raise Exception('no images in zip <%s>' % filename)

        frame_names = [first_zfilename]
        for zfilename in znamelist[first_idx + 1:]:
            if _is_ignored_zip_entry(zfilename):
                continue
            ext = zfilename.split('.')[-1].lower()
            if provider_exts is not None and ext in all_image_exts:
                if ext not in provider_exts:
                    z.close()
                    raise ValueError(
                        f"Image provider '{image_provider}' does not support "
                        f"'{ext}' files (from '{zfilename}')"
                    )
            if ext not in all_memory_exts:
                continue
            frame_names.append(zfilename)

        image.filename = filename
        if not lazy:
            image_data = [image._data[0]]
            for zfilename in frame_names[1:]:
                im = _decode_zip_entry(
                    z, zfilename, filename,
                    image_provider=image_provider,
                    raise_value_error=False,
                    **kwargs
                )
                image_data.append(
                    im._data[0] if im is not None
                    else _copy_imagedata(image_data[-1])
                )
            z.close()
            image._data = image_data
            return image

        image._data = [image._data[0]] + [None] * (len(frame_names) - 1)
        image._textures = _LazyZipTextures(
            image, z, frame_names,
            image_provider=image_provider,
            load_kwargs=kwargs
        )
        return image

    @staticmethod
    def register(defcls):
        # Require explicit _provider_name attribute (validate BEFORE adding to list)
        name = getattr(defcls, '_provider_name', None)
        if name is None:
            raise ValueError(
                f'{defcls.__name__} must define a _provider_name class attribute'
            )

        ImageLoader.loaders.append(defcls)
        ImageLoader.loaders_by_name[name.lower()] = defcls

    @staticmethod
    def _load_single(filename, ext, image_provider=None,
                     rawdata=None, inline=False, require_memory=False,
                     **kwargs):
        # (internal) Load a single image with provider selection.

        # This is the core loading logic shared by load() and zip_loader().

        # :param filename: The filename (used for logging and cache keys)
        # :param ext: The file extension (e.g., 'png', 'jpg')
        # :param image_provider: Optional specific provider to use
        # :param rawdata: Optional BytesIO for in-memory loading
        # :param inline: Whether this is an inline/memory load
        # :param require_memory: If True, only use loaders that support memory loading
        # :param kwargs: Additional arguments passed to the loader
        # :returns: Loaded image or None if all loaders fail (in lenient mode)
        # :raises ValueError: If provider not found or doesn't support format
        #                     (strict mode)
        # :raises Exception: If provider fails to load (strict mode)

        def check_compatibility(loader, extension):
            """Check if loader can handle this file."""
            if extension not in loader.extensions():
                return False
            if require_memory and not loader.can_load_memory():
                return False
            return True

        # Every loader gets the same stream, and one tried earlier may have
        # read it, so each loader starts where the caller left it.
        start = None
        if inline and hasattr(rawdata, 'seek'):
            start = rawdata.tell()

        def try_load(loader, fname):
            """Try to load image with the given loader."""
            try:
                Logger.debug(f'Image{loader.__name__[11:]}: Load <{fname}>')
                if inline and rawdata is not None:
                    if start is not None:
                        rawdata.seek(start)
                    return loader(fname, ext=ext, rawdata=rawdata,
                                  inline=True, **kwargs)
                else:
                    return loader(fname, **kwargs)
            except Exception as e:
                Logger.warning(
                    f'Image{loader.__name__[11:]}: Failed to load '
                    f'<{fname}>: {e}'
                )
                return None

        def fallback_load():
            """Load using default priority order."""
            for loader in ImageLoader.loaders:
                if not check_compatibility(loader, ext):
                    continue
                result = try_load(loader, filename)
                if result is not None:
                    return result
            Logger.warning(f'Image: Unknown <{ext}> type, no loader found.')
            return None

        result = load_with_provider_selection(
            filename=filename,
            extension=ext,
            provider_name=image_provider,
            providers_by_name=ImageLoader.loaders_by_name,
            category_name='Image',
            check_compatibility=check_compatibility,
            try_load=try_load,
            fallback_load=fallback_load
        )
        if result is not None:
            result._cache_key_suffix = _build_cache_key_suffix(
                image_provider, kwargs.get('render_size')
            )
            # SDL3 and ImageIO only load the first frame of an animated webp.
            if (ext == 'webp' and len(result._data) == 1 and
                    result._provider_name != 'pil' and
                    _is_animated_webp(filename, rawdata, start)):
                Logger.warning(
                    f'Image: {result._provider_name} only loads the first '
                    f'frame of the animated webp <{filename}>. To play it, '
                    "use image_provider='pil', which needs Pillow."
                )
        return result

    @staticmethod
    def _load_atlas(filename):
        # Load an image from an atlas:// URI.

        # :param filename: The atlas URI (e.g., 'atlas://path/to/atlas/id')
        # :returns: Image if this is an atlas URI, None otherwise
        # :raises ValueError: If the atlas URI format is invalid
        # :raises Exception: If the atlas file cannot be found

        if not filename.startswith('atlas://'):
            return None

        # remove the url prefix
        rfn = filename[8:]
        # last field is the ID
        try:
            rfn, uid = rfn.rsplit('/', 1)
        except ValueError:
            raise ValueError(
                'Image: Invalid %s name for atlas' % filename)

        # search if we already got the atlas loaded
        atlas = Cache.get('kv.atlas', rfn)

        # atlas already loaded, so reupload the missing texture in cache,
        # because when it's not in use, the texture can be removed from the
        # kv.texture cache.
        if atlas:
            texture = atlas[uid]
            fn = f'atlas://{rfn}/{uid}'
            cid = f'{fn}|0|0'
            Cache.append('kv.texture', cid, texture)
            return Image(texture)

        # search with resource
        afn = rfn
        if not afn.endswith('.atlas'):
            afn += '.atlas'
        afn = resource_find(afn)
        if not afn:
            raise Exception('Unable to find %r atlas' % afn)
        atlas = Atlas(afn)
        Cache.append('kv.atlas', rfn, atlas)
        # first time, fill our texture cache.
        for nid, texture in atlas.textures.items():
            fn = f'atlas://{rfn}/{nid}'
            cid = f'{fn}|0|0'
            Cache.append('kv.texture', cid, texture)
        return Image(atlas[uid])

    @staticmethod
    def load(filename, **kwargs):
        # Coerce os.PathLike -> str before any URI/extension string parsing.
        filename = path_to_str(filename)
        # Handle atlas:// URIs
        result = ImageLoader._load_atlas(filename)
        if result is not None:
            return result

        image_provider = kwargs.pop('image_provider', None)
        lazy = kwargs.pop('_lazy', True)

        # Handle @image_provider:providername[params](path) URI scheme.
        # Must be checked BEFORE resource_find so the URI is not passed to it.
        provider_match = _provider_uri_re.match(filename)
        if provider_match:
            # Groups: (provider, optional_params, path)
            image_provider = provider_match.group(1)
            uri_params = _parse_uri_params(provider_match.group(2))
            inner_path = provider_match.group(3)
            # Resolve the inner path, then derive extension from it.
            filename = resource_find(inner_path) or inner_path
            ext = filename.split('.')[-1].lower()
            # Pass recognised URI params as loader kwargs (provider-specific).
            if 'size' in uri_params:
                kwargs.setdefault('render_size', uri_params['size'])
        else:
            # extract extensions
            ext = filename.split('.')[-1].lower()

            # prevent url querystrings
            if filename.startswith(('http://', 'https://')):
                ext = ext.split('?')[0]

            filename = resource_find(filename)

        # Get actual image format instead of extension if possible
        ext = guess_extension(filename) or ext

        # special case. When we are trying to load a "zip" file with image, we
        # will use the special zip_loader in ImageLoader. This might return a
        # sequence of images contained in the zip.
        if ext == 'zip':
            return ImageLoader.zip_loader(
                filename, image_provider=image_provider, _lazy=lazy, **kwargs
            )

        return ImageLoader._load_single(
            filename, ext, image_provider=image_provider, **kwargs
        )


class Image(EventDispatcher):
    '''Load an image and store the size and texture.

    .. versionchanged:: 1.0.7

        `mipmap` attribute has been added. The `texture_mipmap` and
        `texture_rectangle` have been deleted.

    .. versionchanged:: 1.0.8

        An Image widget can change its texture. A new event 'on_texture' has
        been introduced. New methods for handling sequenced animation have been
        added.

    :Parameters:
        `arg`: can be a string (str), Texture, BytesIO or Image object
            A string path to the image file or data URI to be loaded; or a
            Texture object, which will be wrapped in an Image object; or a
            BytesIO object containing raw image data; or an already existing
            image object, in which case, a real copy of the given image object
            will be returned.
        `keep_data`: bool, defaults to False
            Keep the image data when the texture is created.
        `mipmap`: bool, defaults to False
            Create mipmap for the texture.
        `anim_delay`: float, defaults to .25
            Delay in seconds between each animation frame. Lower values means
            faster animation.
        `ext`: str, only with BytesIO `arg`
            File extension to use in determining how to load raw image data.
        `filename`: str, only with BytesIO `arg`
            Filename to use in the image cache for raw image data.
        `image_provider`: str, defaults to None
            Name of the image provider to use for loading (e.g., 'sdl3', 'pil').
            If None, the default provider selection order is used.
            Use :meth:`available_providers` to get a list of valid provider names.

            .. versionadded:: 3.0.0
    '''

    copy_attributes = ('_size', '_filename', '_texture', '_image',
                       '_mipmap', '_nocache', '_image_provider',
                       '_kv_image_uid')

    data_uri_re = re.compile(r'^data:image/([^;,]*)(;[^,]*)?,(.*)$')

    _anim_ev = None
    # True once a frame was shown, also after a load that failed
    _was_shown = False

    def __init__(self, arg, **kwargs):
        # this event should be fired on animation of sequenced img's
        self.register_event_type('on_texture')

        super(Image, self).__init__()

        self._mipmap = kwargs.get('mipmap', False)
        self._keep_data = kwargs.get('keep_data', False)
        self._nocache = kwargs.get('nocache', False)
        self._size = [0, 0]
        self._image = None
        self._filename = None
        self._texture = None
        self._anim_available = False
        self._anim_autoplay = True
        self._anim_index = 0
        self._anim_delay = 0
        self.anim_delay = kwargs.get('anim_delay', .25)
        # indicator of images having been loded in cache
        self._iteration_done = False
        self._image_provider = kwargs.get('image_provider', None)
        self._kv_image_uid = None

        # Accept os.PathLike (e.g. pathlib.Path) as a filename argument by
        # coercing to str; non-path args (Image, Texture, BytesIO, ...) are
        # left untouched.
        arg = path_to_str(arg)

        if isinstance(arg, Image):
            for attr in Image.copy_attributes:
                self.__setattr__(attr, arg.__getattribute__(attr))
        elif type(arg) in (Texture, TextureRegion):
            if not hasattr(self, 'textures'):
                self.textures = []
                self.textures.append(arg)
            self._texture = arg
            self._size = self.texture.size
        elif isinstance(arg, ImageLoaderBase):
            self.image = arg
        elif isinstance(arg, BytesIO):
            ext = kwargs.get('ext', None)
            if not ext:
                raise Exception('Inline loading require "ext" parameter')
            filename = kwargs.get('filename')
            if not filename:
                self._nocache = True
                filename = '__inline__'
            self.load_memory(arg, ext, filename)
        elif isinstance(arg, str):
            groups = self.data_uri_re.findall(arg)
            if groups:
                self._nocache = True
                imtype, optstr, data = groups[0]
                options = [o for o in optstr.split(';') if o]
                ext = imtype
                isb64 = 'base64' in options
                if data:
                    if isb64:
                        data = b64decode(data)
                    else:
                        data = unquote_to_bytes(data)
                    self.load_memory(BytesIO(data), ext)
            else:
                self.filename = arg
        else:
            raise Exception('Unable to load image type {0!r}'.format(arg))

    def remove_from_cache(self):
        '''Remove the Image from cache. This facilitates re-loading of
        images from disk in case the image content has changed.

        .. versionadded:: 1.3.0

        Usage::

            im = CoreImage('1.jpg')
            # -- do something --
            im.remove_from_cache()
            im = CoreImage('1.jpg')
            # this time image will be re-loaded from disk

        '''
        uid = getattr(self, '_kv_image_uid', None)
        if uid is None:
            uid = f'{self.filename}|{self._mipmap:d}|0'
            if self._image_provider:
                uid += f'|provider={self._image_provider.lower()}'
        Cache.remove("kv.image", uid)
        tex_fname = self._image.filename if self._image else self.filename
        if self._image:
            suffix = getattr(self._image, '_cache_key_suffix', '')
        else:
            suffix = _build_cache_key_suffix(self._image_provider)
        if self._image and getattr(self._image, '_textures', None) is not None:
            for count in range(len(self._image._textures)):
                Cache.remove(
                    "kv.texture",
                    f'{tex_fname}|{self._mipmap:d}|{count:d}{suffix}'
                )
        else:
            count = 0
            tex_uid = f'{tex_fname}|{self._mipmap:d}|0{suffix}'
            while Cache.get("kv.texture", tex_uid):
                Cache.remove("kv.texture", tex_uid)
                count += 1
                tex_uid = f'{tex_fname}|{self._mipmap:d}|{count:d}{suffix}'

    def _anim(self, *largs):
        if not self._image:
            return
        self._show_frame((self._anim_index + 1) % len(self._image.textures))

    def _show_frame(self, index):
        if not self._image:
            return
        # Update everything before dispatching: a handler may call anim_reset.
        self._anim_index = index
        self._texture = self._image.textures[index]
        self.dispatch('on_texture')

    def anim_reset(self, allow_anim):
        '''Reset an animation if available.

        .. versionadded:: 1.0.8

        .. versionchanged:: 3.0.0
            Before the first access to :attr:`texture`, starting playback
            loads the first frame and stopping prevents autoplay.
            `anim_reset(True)` always restarts from the first frame, so
            `anim_reset(False)` followed by `anim_reset(True)` no longer works
            as pause and resume. To pause in place, set :attr:`anim_delay` to
            -1, then set it back to resume.

        :Parameters:
            `allow_anim`: bool
                Indicate whether the animation should restart playing or not.

        Usage::

            # start/reset animation
            image.anim_reset(True)

            # or stop the animation
            image.anim_reset(False)

        You can change the animation speed whilst it is playing::

            # Set to 20 FPS
            image.anim_delay = 1 / 20.

        '''
        # stop animation
        if self._anim_ev is not None:
            self._anim_ev.cancel()
            self._anim_ev = None

        self._anim_autoplay = allow_anim
        if (not self._iteration_done and self.anim_available
                and allow_anim and self._anim_delay >= 0):
            self._img_iterate()

        if allow_anim and self._anim_available:
            if self._anim_delay >= 0:
                self._anim_ev = Clock.schedule_interval(self._anim,
                                                        self.anim_delay)
            self._show_frame(0)

    def _get_anim_delay(self):
        return self._anim_delay

    def _set_anim_delay(self, x):
        if self._anim_delay == x:
            return
        self._anim_delay = x
        if x >= 0:
            # a non-negative delay resumes an animation that was stopped
            self._anim_autoplay = True
        if self._anim_available:
            if self._anim_ev is not None:
                self._anim_ev.cancel()
                self._anim_ev = None

            if self._anim_delay >= 0:
                self._anim_ev = Clock.schedule_interval(self._anim,
                                                        self._anim_delay)

    anim_delay = property(_get_anim_delay, _set_anim_delay)
    '''Delay between each animation frame. A lower value means faster
    animation.

    .. versionadded:: 1.0.8
    '''

    @property
    def anim_available(self):
        '''Return True if this Image instance has animation available.

        .. versionadded:: 1.0.8

        .. versionchanged:: 3.0.0
            Available before the first access to :attr:`texture`.
        '''
        loader = self._image
        if not self._iteration_done and isinstance(loader, ImageLoaderBase):
            # The loader has one entry per frame, even for lazy zip
            # sequences. Reading textures here would upload them.
            return len(loader._data) > 1
        return self._anim_available

    @property
    def anim_index(self):
        '''Return the index number of the image currently in the texture.

        .. versionadded:: 1.0.8
        '''
        return self._anim_index

    def _img_iterate(self, *largs):
        if not self.image or self._iteration_done:
            return
        self._iteration_done = True
        self._was_shown = True
        textures = self.image.textures
        self._anim_available = len(textures) > 1
        self._texture = textures[0]

    def on_texture(self, *largs):
        '''This event is fired when the texture reference or content has
           changed. It is normally used for sequenced images.

        .. versionadded:: 1.0.8
        '''
        pass

    @staticmethod
    def load(filename, **kwargs):
        '''Load an image

        :Parameters:
            `filename`: str or os.PathLike
                Filename of the image.
            `keep_data`: bool, defaults to False
                Keep the image data when the texture is created.

        .. versionchanged:: 3.0.0
            `filename` may be a :class:`os.PathLike` (e.g. :class:`pathlib.Path`)
            in addition to a ``str``.
        '''
        kwargs.setdefault('keep_data', False)
        return Image(filename, **kwargs)

    @staticmethod
    def available_providers():
        '''Return a list of available image provider names.

        .. versionadded:: 3.0.0

        :Returns:
            list: A list of strings representing the names of available
            image providers (e.g., ['sdl3', 'pil']).

        Usage::

            from kivy.core.image import Image as CoreImage
            providers = CoreImage.available_providers()
            print(providers)  # e.g., ['sdl3', 'pil']
        '''
        return list(ImageLoader.loaders_by_name.keys())

    def _get_image(self):
        return self._image

    def _set_image(self, image):
        changed = image is not self._image
        self._replace_image(image)
        if changed and image and self._was_shown:
            # reading the texture in a handler starts the new animation
            self.dispatch('on_texture')

    def _replace_image(self, image):
        # Set the image without dispatching on_texture.
        if image is not self._image:
            # the animation state belongs to the image being replaced
            if self._anim_ev is not None:
                self._anim_ev.cancel()
                self._anim_ev = None
            self._anim_index = 0
            self._anim_available = False
            self._iteration_done = False
        self._image = image
        self._kv_image_uid = None
        if hasattr(image, 'filename'):
            self._filename = image.filename
        if image:
            self._size = (self.image.width, self.image.height)

    image = property(_get_image, _set_image,
                     doc='Get/set the data image object')

    def _get_filename(self):
        return self._filename

    def _set_filename(self, value):
        value = path_to_str(value)
        if value is None or value == self._filename:
            return
        self._load_filename(value)
        if self._was_shown:
            # reading the texture in a handler starts the new animation
            self.dispatch('on_texture')

    def _load_filename(self, value):
        self._filename = value

        # construct uid as a key for Cache
        f = self.filename
        uid = f'{f}|{self._mipmap:d}|0'
        if self._image_provider:
            uid += f'|provider={self._image_provider.lower()}'
        self._kv_image_uid = uid

        # in case of Image have been asked with keep_data
        # check the kv.image cache instead of texture.
        image = Cache.get('kv.image', uid)
        if image:
            # we found an image, yeah ! but reset the texture now.
            self._replace_image(image)
            self._kv_image_uid = uid
            # if image.__class__ is core image then it's a texture
            # from atlas or other sources and has no data so skip
            if (image.__class__ != self.__class__ and
                    not image.keep_data and self._keep_data):
                self.remove_from_cache()
                self._filename = ''
                self._load_filename(value)
            else:
                self._texture = None
            return
        else:
            # if we already got a texture, it will be automatically reloaded.
            _texture = Cache.get('kv.texture', uid)
            if _texture:
                self._texture = _texture
                # drop any loader left from a previous filename
                self._image = None
                self._size = _texture.size
                return

        # if image not already in cache then load
        tmpfilename = self._filename
        image = ImageLoader.load(
            self._filename, keep_data=self._keep_data,
            mipmap=self._mipmap, nocache=self._nocache,
            image_provider=self._image_provider)
        self._filename = tmpfilename
        # put the image into the cache if needed
        if isinstance(image, Texture):
            self._texture = image
            self._size = image.size
        else:
            self._replace_image(image)
            self._kv_image_uid = uid
            if not self._nocache:
                Cache.append('kv.image', uid, self.image)

    filename = property(_get_filename, _set_filename,
                        doc='Get/set the filename of image')

    def load_memory(self, data, ext, filename='__inline__'):
        '''(internal) Method to load an image from raw data.
        '''
        self._filename = filename

        image = ImageLoader._load_single(
            filename, ext,
            image_provider=self._image_provider,
            rawdata=data,
            inline=True,
            require_memory=True,
            nocache=self._nocache,
            mipmap=self._mipmap,
            keep_data=self._keep_data
        )
        if image is None:
            raise Exception(f'No inline loader found to load {ext}')
        if isinstance(image, Texture):
            self._texture = image
            self._size = image.size
        else:
            self.image = image

    @property
    def size(self):
        '''Image size (width, height)
        '''
        return self._size

    @property
    def width(self):
        '''Image width
        '''
        return self._size[0]

    @property
    def height(self):
        '''Image height
        '''
        return self._size[1]

    @property
    def texture(self):
        '''Texture of the image'''
        if self.image and not self._iteration_done:
            self._img_iterate()
            if (self._anim_available and self._anim_autoplay
                    and self._anim_delay >= 0):
                self.anim_reset(True)
        return self._texture

    @property
    def nocache(self):
        '''Indicate whether the texture will not be stored in the cache or not.

        .. versionadded:: 1.6.0
        '''
        return self._nocache

    def save(self, filename, flipped=False, fmt=None):
        '''Save image texture to file.

        The filename should have the '.png' extension because the texture data
        read from the GPU is in the RGBA format. '.jpg' might work but has not
        been heavily tested so some providers might break when using it.
        Any other extensions are not officially supported.

        The flipped parameter flips the saved image vertically, and
        defaults to False.

        Example::

            # Save an core image object
            from kivy.core.image import Image
            img = Image('hello.png')
            img.save('hello2.png')

            # Save a texture
            texture = Texture.create(...)
            img = Image(texture)
            img.save('hello3.png')

        .. versionadded:: 1.7.0

        .. versionchanged:: 1.8.0
            Parameter `flipped` added to flip the image before saving, default
            to False.

        .. versionchanged:: 1.11.0
            Parameter `fmt` added to force the output format of the file
            Filename can now be a BytesIO object.

        .. versionchanged:: 3.0.0
            `filename` may be a :class:`os.PathLike` (e.g. :class:`pathlib.Path`)
            in addition to a ``str`` or a BytesIO-like object.

            An exception is raised if the image can't be written, for example
            because the folder doesn't exist or the disk is full. Before,
            most image providers returned True.

        '''
        # Coerce os.PathLike -> str (BytesIO-like objects pass through).
        filename = path_to_str(filename)
        is_bytesio_like = False
        if callable(getattr(filename, 'read', None)):
            # BytesIO like(RawIO, RawIOBase, BytesIO..)
            is_bytesio_like = True
            if not fmt:
                raise Exception(
                    "You must specify a format to save into a BytesIO like object")
        elif fmt is None:
            fmt = self._find_format_from_filename(filename)

        pixels = None
        size = None
        loaders = [
            x for x in ImageLoader.loaders
            if x.can_save(fmt, is_bytesio_like=is_bytesio_like)
        ]
        if not loaders:
            return False
        loader = loaders[0]

        if self.image:
            # we might have a ImageData object to use
            data = self.image._data[0]
            if data.data is not None:
                if data.fmt in ('rgba', 'rgb'):
                    # fast path, use the "raw" data when keep_data is used
                    size = data.width, data.height
                    pixels = data.data

                else:
                    # the format is not rgba, we need to convert it.
                    # use texture for that.
                    self.populate()

        if pixels is None and self._texture:
            # use the texture pixels
            size = self._texture.size
            pixels = self._texture.pixels

        if pixels is None:
            return False

        l_pixels = len(pixels)
        if l_pixels == size[0] * size[1] * 3:
            pixelfmt = 'rgb'
        elif l_pixels == size[0] * size[1] * 4:
            pixelfmt = 'rgba'
        else:
            raise Exception('Unable to determine the format of the pixels')
        return loader.save(
            filename, size[0], size[1], pixelfmt, pixels, flipped, fmt)

    def _find_format_from_filename(self, filename):
        ext = filename.rsplit(".", 1)[-1].lower()
        if (ext in
                {'bmp', 'jpe', 'lbm', 'pcx', 'png', 'pnm', 'tga',
                 'tiff', 'webp', 'xcf', 'xpm', 'xv'}):
            return ext
        elif ext in ('jpg', 'jpeg'):
            return 'jpg'
        elif ext in ('b64', 'base64'):
            return 'base64'
        return None

    def read_pixel(self, x, y):
        '''For a given local x/y position, return the pixel color at that
        position.

        .. warning::
            This function can only be used with images loaded with the
            keep_data=True keyword. For example::

                m = Image.load('image.png', keep_data=True)
                color = m.read_pixel(150, 150)

        :Parameters:
            `x`: int
                Local x coordinate of the pixel in question.
            `y`: int
                Local y coordinate of the pixel in question.
        '''
        data = self.image._data[0]

        # can't use this function without ImageData
        if data.data is None:
            raise EOFError('Image data is missing, make sure that image is'
                           'loaded with keep_data=True keyword.')

        # check bounds
        x, y = int(x), int(y)
        if not (0 <= x < data.width and 0 <= y < data.height):
            raise IndexError(f'Position ({x:d}, {y:d}) is out of range.')

        assert data.fmt in ImageData._supported_fmts
        size = 3 if data.fmt in ('rgb', 'bgr') else 4
        index = y * data.width * size + x * size
        raw = bytearray(data.data[index:index + size])
        color = [c / 255.0 for c in raw]

        bgr_flag = False
        if data.fmt == 'argb':
            color.reverse()  # bgra
            bgr_flag = True
        elif data.fmt == 'abgr':
            color.reverse()  # rgba

        # conversion for BGR->RGB, BGRA->RGBA format
        if bgr_flag or data.fmt in ('bgr', 'bgra'):
            color[0], color[2] = color[2], color[0]

        return color


def load(filename):
    '''Load an image'''
    return Image.load(filename)


def _apply_min_raster_size(w, h, min_size=512, max_size=4096):
    """Clamp raster dimensions to ``[min_size, max_size]`` preserving aspect ratio.

    Applies the ``min_size`` floor first (scaling up if either axis is smaller
    than ``min_size``), then caps the longest axis at ``max_size`` when
    ``max_size`` is positive, returning integer dimensions of at least 1.
    """
    if w <= 0 or h <= 0:
        w, h = int(min_size), int(min_size)
    elif w < min_size or h < min_size:
        scale = max(min_size / w, min_size / h)
        # round(), not int(): min_size / w * w can land just below min_size.
        w, h = round(w * scale), round(h * scale)
    else:
        w, h = int(w), int(h)

    if max_size is not None and max_size > 0 and max(w, h) > max_size:
        scale = max_size / max(w, h)
        w = max(1, min(max_size, round(w * scale)))
        h = max(1, min(max_size, round(h * scale)))

    return w, h


# load image loaders
# Build platform-specific list from registry
all_providers = get_provider_modules('image')
image_libs = []

if platform in ('macosx', 'ios'):
    image_libs.append(make_provider_tuple('imageio', all_providers))

image_libs.append(make_provider_tuple('dds', all_providers))

if USE_SDL3:
    image_libs.append(make_provider_tuple('sdl3', all_providers))

image_libs.append(make_provider_tuple('ffpy', all_providers))
image_libs.append(make_provider_tuple('pil', all_providers))
image_libs.append(make_provider_tuple('thorvg_svg', all_providers))
image_libs.append(make_provider_tuple('resvg_svg', all_providers))

libs_loaded = core_register_libs('image', image_libs)

from os import environ

if 'KIVY_DOC' not in environ and not libs_loaded:
    import sys

    Logger.critical('App: Unable to get any Image provider, abort.')
    sys.exit(1)

# resolve binding.
from kivy.graphics.texture import Texture, TextureRegion  # noqa: F811
