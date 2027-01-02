.. _migration:

Migrating from Kivy 2.x.x to Kivy 3.x.x
========================================

Introduction
------------

Kivy 3.x.x introduces several changes and improvements compared to Kivy 2.x.x. This guide will help you migrate your existing Kivy 2.x.x codebase to Kivy 3.x.x.

Renamed modules and environment variables
------------------------------------------

*Migration from kivy.core.audio to kivy.core.audio_output*


In Kivy 3.x.x, the `kivy.core.audio` module has been renamed as `kivy.core.audio_output`. 

**Import Statement Changes**

To migrate your code, you need to update the import statements in your codebase. For example, if you have the following import statement in your code:

.. code-block:: python

    from kivy.core.audio import SoundLoader

You need to update it to:

.. code-block:: python

    from kivy.core.audio_output import SoundLoader

**Environment Variable Changes**

The environment variable has also been renamed from `KIVY_AUDIO` to `KIVY_AUDIO_OUTPUT`.

If you were using the `KIVY_AUDIO` environment variable to specify audio provider preferences, you need to update it to `KIVY_AUDIO_OUTPUT`. For example:

in Python before importing Kivy:

.. code-block:: python

    import os
    
    # Kivy 2.x.x
    os.environ['KIVY_AUDIO'] = 'sdl3,gstplayer'
    import kivy
    
    # Kivy 3.x.x
    os.environ['KIVY_AUDIO_OUTPUT'] = 'sdl3,gstplayer'
    import kivy


ScatterPlaneLayout children
---------------------------

:class:`~kivy.uix.scatterlayout.ScatterPlaneLayout` now places added widgets
in its inner layout so their size and position hints take effect. Use
``plane.content.children`` instead of ``plane.children`` to access those
widgets. Continue to call ``add_widget`` and ``remove_widget`` on the plane itself.


Errors when saving an image
---------------------------

:meth:`Image.save() <kivy.core.image.Image.save>` now raises an exception if the
image can't be written, for example because the folder doesn't exist or the disk
is full. In Kivy 2.x.x it returned ``True`` in these cases, unless Pillow was used
to save the image. The same goes for
:meth:`Texture.save() <kivy.graphics.texture.Texture.save>` and
:meth:`Widget.export_to_png() <kivy.uix.widget.Widget.export_to_png>`.

If your app should carry on without the image, catch the exception:

.. code-block:: python

    try:
        widget.export_to_png(filename)
    except OSError as error:
        print(f'The image was not saved: {error}')


Removals
--------

*Removal of `.play` property from `kivy.uix.video.Video` and `kivy.uix.videoplayer.VideoPlayer`*

In Kivy 3.x.x, the `.play` property has been removed from the `kivy.uix.video.Video` and `kivy.uix.videoplayer.VideoPlayer` classes.

To migrate your code, you need to update the references to the `.play` property in your codebase. For example, if you have the following code in your Kivy 2.x.x codebase:

.. code-block:: python

    video = Video(source='video.mp4')

    # Play the video
    video.play = True

    # Stop the video
    video.play = False

You need to update it to:

.. code-block:: python

    video = Video(source='video.mp4')

    # Play the video
    video.state = 'play'

    # Stop the video
    video.state = 'stop'

    # Pause the video
    video.state = 'pause'


*Removal of `padding_x` and `padding_y` Properties from `kivy.uix.textinput.TextInput`*

In Kivy 3.x.x the `padding_x` and `padding_y` properties have been **removed** from the `kivy.uix.textinput.TextInput` class. Instead, padding is now managed through the unified `padding` property.

To update your code, replace instances of `padding_x` and `padding_y` with the `padding` property.

The `padding` property accepts a list of values, allowing for more flexible padding configurations:

- `[horizontal, vertical]` — e.g., `[10, 10]`
- `[padding_left, padding_top, padding_right, padding_bottom]` — e.g., `[10, 5, 10, 5]`

For more details on how to use the `padding` property, please refer to the related documentation.

*Removal of `file_encodings` Property from `kivy.uix.filechooser.FileChooserController`*

In Kivy 3.x.x, the `file_encodings` property has been removed from the `kivy.uix.filechooser.FileChooserController` class.

The `file_encodings` property was deprecated and it was kept for backward compatibility, however it was just ignored and not used internally.

To migrate your code, you just need to remove any references to the `file_encodings` property in your codebase.


*Removal of deprecated `on_dropfile` Window event name*

In Kivy 3.x.x, the previously deprecated `on_dropfile` event name has been removed.
Use `on_drop_file` instead.

The event was renamed in Kivy 2.1.0, so any remaining compatibility code that still binds
to `on_dropfile` now needs to be updated.

.. code-block:: python

    # Kivy 2.x.x (legacy/deprecated name)
    from kivy.core.window import Window

    def handle_drop(window, filename):
        print(filename)

    Window.bind(on_dropfile=handle_drop)

    # Kivy 3.x.x
    from kivy.core.window import Window

    def handle_drop(window, filename, x, y, *args):
        print(filename, x, y)

    Window.bind(on_drop_file=handle_drop)

If you dispatch or override the event directly, also rename any `on_dropfile`
method implementations to `on_drop_file`.


*Removal of the Kv-lang Templates feature*

In Kivy 3.x.x, the deprecated Kivy language Templates feature (introduced in 1.0.5,
deprecated in 1.7.0) has been removed. The following are gone:

- The ``[Name@Base]:`` Kv-lang template syntax (any kv file that contains a
  ``[...]:`` selector will now raise a ``ParserException`` at load time).
- ``Builder.template(name, **ctx)`` and the ``Builder.templates`` dict.
- ``Factory.is_template()`` and the ``is_template=`` keyword argument of
  ``Factory.register()``.

Migrate to *dynamic classes* (``<Name@Base>:``). Dynamic classes have largely
superseded templates since Kivy 1.7.0 and support normal Kivy properties,
binding and inheritance.

**Migrating a template in `.kv`**

.. code-block:: kv

    # Kivy 2.x.x
    [IconItem@BoxLayout]:
        Image:
            source: ctx.image
        Label:
            text: ctx.title

    # Kivy 3.x.x
    <IconItem@BoxLayout>:
        image: ''
        title: ''
        Image:
            source: root.image
        Label:
            text: root.title

Note the two changes: ``[...]:`` becomes ``<...>:``, and ``ctx.foo`` references
become ``root.foo`` references against properties declared on the rule itself.

**Migrating `Builder.template(...)` instantiation**

.. code-block:: python

    # Kivy 2.x.x
    from kivy.lang import Builder
    icon = Builder.template('IconItem', title='Hello', image='myimage.png')

    # Kivy 3.x.x
    from kivy.factory import Factory
    icon = Factory.IconItem()
    icon.title = 'Hello'
    icon.image = 'myimage.png'

Because dynamic-class properties are added to the widget by the rule (rather
than declared on the class), they are not yet present when ``__init__``
processes its kwargs - so pass values via ``setattr`` (or property assignment)
after construction rather than as constructor kwargs. If you need
constructor-kwarg support, define the widget as a regular Python class with
explicit :class:`~kivy.properties.Property` declarations instead.


*AccordionItem: `title_template` and `title_args` replaced by `title_class`*

The :class:`~kivy.uix.accordion.AccordionItem` widget previously used the Kv-lang
templates feature to render its title bar via the ``title_template`` (string)
and ``title_args`` (dict) properties. Both properties have been removed.

The replacement is :attr:`~kivy.uix.accordion.AccordionItem.title_class`. It accepts
either a class object or a Factory-resolvable string. The class is instantiated
with two keyword arguments: ``title`` and ``item``.

To customise the appearance of the title widget, subclass
:class:`~kivy.uix.accordion.AccordionItemTitle` (or write any widget that
accepts ``title`` and ``item`` kwargs) and pass it via ``title_class``.

.. seealso::

    :attr:`~kivy.uix.accordion.AccordionItem.title_class` documentation.


*Removal of the experimental kivy.storage module*

In Kivy 3.x.x, the ``kivy.storage`` module (``JsonStore``, ``DictStore`` and
``RedisStore``) has been removed. It had been marked experimental since its
introduction in 1.7.0. Use the Python standard library instead: ``json`` for
simple data, or ``sqlite3`` for larger or queryable data.

.. code-block:: python

    # Kivy 2.x.x
    from kivy.storage.jsonstore import JsonStore

    store = JsonStore('settings.json')
    store.put('player', name='Ada', score=10)
    score = store.get('player')['score']

    # Kivy 3.x.x
    import json
    from pathlib import Path

    path = Path(app.user_data_dir) / 'settings.json'
    path.write_text(json.dumps({'player': {'name': 'Ada', 'score': 10}}))
    score = json.loads(path.read_text())['player']['score']

Save files in :attr:`App.user_data_dir <kivy.app.App.user_data_dir>`, or on
desktop use the `platformdirs <https://github.com/tox-dev/platformdirs>`_
package for other locations.

Existing data files remain readable: ``JsonStore`` files are plain JSON, and
``DictStore`` files are a pickled ``dict`` (only unpickle files you trust). For
``RedisStore``, use `redis-py <https://github.com/redis/redis-py>`_ directly.


*Removal of the .tex image provider*

In Kivy 3.x.x, the ``tex`` image provider and the ``texturecompress.py`` tool
that created ``.tex`` files have been removed. Neither has worked on Python 3.
Use a format that Kivy can load, such as PNG, instead. The ETC1 and PVRTC
formats in :class:`~kivy.graphics.texture.Texture` are unchanged.


*GestureSurface and the multistroke recognizer moved to the examples*

In Kivy 3.x.x, ``kivy.uix.gesturesurface`` (``GestureSurface`` and
``GestureContainer``) and ``kivy.multistroke`` (``Recognizer`` and related
classes) are no longer part of Kivy. They had been marked experimental since
their introduction in 1.9.0. Both modules are now part of the multistroke demo,
in ``examples/demo/multistroke``.

To keep using them, copy ``gesturesurface.py`` and ``multistroke.py`` from the
demo into your app and change the imports:

.. code-block:: python

    # Kivy 2.x.x
    from kivy.multistroke import Recognizer
    from kivy.uix.gesturesurface import GestureSurface

    # Kivy 3.x.x, with both files copied into your app
    from gesturesurface import GestureSurface
    from multistroke import Recognizer

The classes are also no longer registered in the
:class:`~kivy.factory.Factory`. If you use ``GestureSurface`` in kv, import the
module in Python before the kv is loaded, or add
``#:import GestureSurface gesturesurface.GestureSurface`` to the kv file.

Gesture databases that you saved with ``Recognizer.export_gesture`` can still
be loaded. The :mod:`kivy.gesture` module is unchanged.


*Widgets created with* ``focus=True`` *take the keyboard*

In Kivy 2.x.x, setting `focus` to `True` had no real effect if it was done by a
keyword argument, as in ``TextInput(focus=True)``, or by the kv rule of a class
that you create in Python. The widget did not get the keyboard, and clicking on
it did not help.

In Kivy 3.x.x, the widget takes the keyboard as soon as it is created, even if
it is not visible yet.

**Migration Impact**

- If you create several such widgets, for example one on each screen, the last
  one has the focus. On mobile, this can also open the on-screen keyboard when
  the app starts. Remove `focus` from the widgets that should not have it at
  the start, and set it when they are shown.
- Do not create such a widget from an `on_focus` handler of a widget that is
  losing the focus, as this raises an exception. See :ref:`focus-moving`.

==============
ButtonBehavior
==============

*Removal of `state`, `min_state_time`, `last_touch` Properties and `trigger_action()` Method*

In Kivy 3.x.x, the `ButtonBehavior` class has been significantly simplified and improved.
The `state` OptionProperty, `min_state_time` NumericProperty, and `last_touch` ObjectProperty
have been **removed**, along with the `trigger_action()` method. A simpler, read-only `pressed`
BooleanProperty is now used to indicate the button's state.

**Event Signature Changes**

The `on_press`, `on_release`, and `on_cancel` (new event) events now receive a `touch` argument containing
the :class:`~kivy.input.motionevent.MotionEvent` that triggered the event:

.. code-block:: python

    # Kivy 2.x.x
    class MyButton(ButtonBehavior, Label):
        def on_press(self):
            print("Button pressed")
        
        def on_release(self):
            print("Button released")
    
    # Kivy 3.x.x
    class MyButton(ButtonBehavior, Label):
        def on_press(self, touch):
            print(f"Button pressed at {touch.pos}")
        
        def on_release(self, touch):
            print(f"Button released at {touch.pos}")
        
        def on_cancel(self, touch):  # NEW event
            print(f"Button cancelled at {touch.pos}")

When binding to these events, the callback receives both the widget instance and the touch:

.. code-block:: python

    # Kivy 2.x.x
    def on_press_callback(instance):
        print(f"{instance} was pressed")
    
    button.bind(on_press=on_press_callback)
    
    # Kivy 3.x.x
    def on_press_callback(instance, touch):
        print(f"{instance} was pressed at {touch.pos}")
    
    button.bind(on_press=on_press_callback)


.. code-block:: python

    class MyButton(ButtonBehavior, Label):
        def on_press(self, touch):
            # Store press time for duration calculation
            self.press_time = touch.time_start
        
        def on_release(self, touch):
            # Calculate how long the button was pressed
            duration = touch.time_end - self.press_time
            print(f"Button pressed for {duration:.2f} seconds")
            
            # Access touch position
            print(f"Released at ({touch.x}, {touch.y})")

**Multi-Touch Touch Argument Behavior**

In multi-touch scenarios:

- **on_press**: Receives the **first touch** that triggered the press
- **on_release**: Receives the **last touch** being released
- **on_cancel**: Receives the **last touch** that moved outside bounds

.. code-block:: python

    class MyButton(ButtonBehavior, Label):
        def on_press(self, touch):
            # This is the first touch
            print(f"First touch ID: {touch.id}")
        
        def on_release(self, touch):
            # This is the last touch being released
            print(f"Last touch ID: {touch.id}")

**Migrating from `state` to `pressed`**

The `state` property that could be `'normal'` or `'down'` has been replaced with a boolean
`pressed` property. Note that `pressed` is **read-only** (an AliasProperty), unlike the old
`state` which could be set directly.

.. code-block:: python

    # Kivy 2.x.x
    if button.state == 'down':
        print("Button is pressed")
    
    button.state = 'down'  # Could set state directly
    
    # Kivy 3.x.x
    if button.pressed:
        print("Button is pressed")
    
    # button.pressed = True  # NOT ALLOWED - read-only property

In KV language:

.. code-block:: kv

    # Kivy 2.x.x
    Button:
        color: (1, 0, 0, 1) if self.state == 'down' else (1, 1, 1, 1)
    
    # Kivy 3.x.x
    Button:
        color: (1, 0, 0, 1) if self.pressed else (1, 1, 1, 1)

**Binding to State Changes**

Use the `on_pressed` property event instead of `on_state`:

.. code-block:: python

    # Kivy 2.x.x
    def on_state(self, instance, value):
        if value == 'down':
            print("Pressed")
        else:
            print("Released")
    
    # Kivy 3.x.x
    def on_pressed(self, instance, is_pressed):
        if is_pressed:
            print("Pressed")
        else:
            print("Released")

**Migrating from `min_state_time`**

The `min_state_time` property, which enforced a minimum duration for the 'down' state,
has been removed. If you need similar behavior, you can implement it manually using
`Clock.create_trigger()`:

.. code-block:: python

    from kivy.clock import Clock
    from kivy.uix.behaviors import ButtonBehavior
    from kivy.uix.label import Label
    
    class DelayedButton(ButtonBehavior, Label):
        MIN_STATE_TIME = 0.5  # seconds
        
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self._release_trigger = Clock.create_trigger(
                self._delayed_action,
                self.MIN_STATE_TIME
            )
            self.bind(pressed=self._pressed_changed)
        
        def _pressed_changed(self, instance, is_pressed):
            if is_pressed:
                self._release_trigger.cancel()
            else:
                self._release_trigger()  # schedule delayed action
        
        def _delayed_action(self, dt):
            # Your delayed logic here
            print("Action executed after minimum time")


**Removal of `trigger_action()` Method**

The `trigger_action()` method has been removed. This method was used to programmatically
simulate button presses, but it violated the principle of UI event simulation and wasn't
properly integrated with the touch system.

.. code-block:: python

    # Kivy 2.x.x
    button.trigger_action(duration=0.1)

If you need to programmatically trigger button actions in Kivy 3.x.x, you have two options:

**Option 1: Dispatch events directly (recommended for simple cases)**

Simply dispatch the `on_press` and `on_release` events. You'll need to provide a touch-like object:

.. code-block:: python

    # Kivy 3.x.x - Direct event dispatch
    # Create a simple object with touch attributes
    class TouchProxy:
        def __init__(self, pos):
            self.pos = pos
            self.x, self.y = pos
            self.id = 0
            self.time_start = 0
            self.time_end = 0
            self.ud = {}
    
    touch = TouchProxy(button.center)
    button.dispatch('on_press', touch)
    # ... your logic ...
    button.dispatch('on_release', touch)

Note that this approach does NOT update the `pressed` property or trigger internal state
changes, as those are tied to actual touch events.

**Option 2: Simulate touch events (for complete button state simulation)**

If you need the button to fully simulate touch behavior (including updating the `pressed`
property), you must simulate actual touch events:

.. code-block:: python

    from kivy.input.motionevent import MotionEvent
    from kivy.clock import Clock
    
    class MyButton(ButtonBehavior, Label):
        def simulate_press(self, duration=0.1):
            """Simulate a complete button press with touch events."""
            # Create a mock touch event
            touch = MotionEvent('mock', 0, {
                'x': self.center_x,
                'y': self.center_y,
                'pos': (self.center_x, self.center_y)
            })
            
            # Simulate touch down
            self.on_touch_down(touch)
            
            # Simulate touch up after duration
            def release_touch(dt):
                self.on_touch_up(touch)
            
            if duration > 0:
                Clock.schedule_once(release_touch, duration)
            else:
                release_touch(0)


Or create a helper method in your custom button class:

.. code-block:: python

    from kivy.clock import Clock
    from kivy.uix.behaviors import ButtonBehavior
    from kivy.uix.label import Label
    
    class TouchProxy:
        """Simple object that mimics touch attributes."""
        def __init__(self, pos):
            self.pos = pos
            self.x, self.y = pos
            self.id = 0
            self.time_start = 0
            self.time_end = 0
            self.ud = {}
    
    class MyButton(ButtonBehavior, Label):
        def trigger_action(self, duration=0.1):
            """Simulate button press/release."""
            # Create touch proxy
            touch = TouchProxy(self.center)
            
            self._do_press(touch)
            self.dispatch('on_press', touch)
            
            def trigger_release(dt):
                self._do_release(touch)
                self.dispatch('on_release', touch)
            
            if not duration:
                trigger_release(0)
            else:
                Clock.schedule_once(trigger_release, duration)

**Removal of `last_touch` Property**

The `last_touch` ObjectProperty has been **removed**. However, since events now receive
the touch as an argument, you can easily track it if needed:

.. code-block:: python

    # Kivy 2.x.x
    class MyButton(ButtonBehavior, Label):
        def on_press(self):
            print(f"Touch at: {self.last_touch.pos}")
    
    # Kivy 3.x.x - Option 1: Use touch argument directly
    class MyButton(ButtonBehavior, Label):
        def on_press(self, touch):
            print(f"Touch at: {touch.pos}")
    
    # Kivy 3.x.x - Option 2: Track manually if needed elsewhere
    class MyButton(ButtonBehavior, Label):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.last_touch = None
        
        def on_press(self, touch):
            self.last_touch = touch
            print(f"Touch at: {touch.pos}")

**Improved Multi-Touch Behavior**

The `on_release` event behavior has changed for multi-touch scenarios:

- **Kivy 2.x.x**: `on_release` fires when **the first touch** is released (even if other touches are still active)
- **Kivy 3.x.x**: `on_release` fires only after **all active touches** are released

.. code-block:: python

    # Example: Multi-touch behavior difference
    class MyButton(ButtonBehavior, Label):
        def on_release(self, touch):
            print(f"Button released - last touch ID: {touch.id}")
    
    # Scenario: User presses button with 3 fingers, then lifts them one by one
    # Kivy 2.x.x: "Button released" prints when the FIRST finger is lifted
    # Kivy 3.x.x: "Button released" prints only when ALL 3 fingers are lifted

If you need the old behavior (release on first touch up), override `on_touch_up`:

.. code-block:: python

    class LegacyButton(ButtonBehavior, Label):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self._first_touch_released = False
        
        def on_touch_down(self, touch):
            result = super().on_touch_down(touch)
            if result:
                self._first_touch_released = False
            return result
        
        def on_touch_up(self, touch):
            if touch.grab_current is self and not self._first_touch_released:
                self._first_touch_released = True
                self._do_release(touch)
                self.dispatch('on_release', touch)
            return super().on_touch_up(touch)

**New `on_cancel` Event**

A new event `on_cancel` is now dispatched when a touch moves outside the button bounds
during a drag operation. This only occurs when `always_release=False` (the default).

.. code-block:: python

    class MyButton(ButtonBehavior, Label):
        def on_press(self, touch):
            self.color = (1, 0, 0, 1)  # Red when pressed
            print(f"Pressed at {touch.pos}")
        
        def on_release(self, touch):
            self.color = (0, 1, 0, 1)  # Green on successful release
            print(f"Released at {touch.pos}")
            print("Button action executed")
        
        def on_cancel(self, touch):
            self.color = (1, 1, 1, 1)  # White when cancelled
            print(f"Cancelled at {touch.pos}")
            print("Button action cancelled")

This event allows you to provide visual feedback when the user drags their finger/pointer
outside the button, indicating the action will not be executed.

**Changed `always_release` Behavior**

The behavior when `always_release=False` (default) has been improved:

**Kivy 2.x.x**: When touch moved outside bounds, `on_release` didn't fire. However, if the
user moved the touch back inside the button bounds before releasing, `on_release` would
fire normally. This could cause unexpected side effects.

**Kivy 3.x.x**: When touch moves outside bounds during drag:
- `on_cancel` event fires immediately (NEW)
- Touch is marked as cancelled permanently
- `on_release` will NOT fire, even if touch moves back inside before release
- Provides explicit feedback about cancellation
- Now, canceled `on_release` are explicitly canceled `on_release`(`on_cancel`).

.. code-block:: python

    # Example: Standard button behavior (always_release=False)
    class StandardButton(ButtonBehavior, Label):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.always_release = False  # Default, but explicit here
        
        def on_press(self, touch):
            print("Action started")
            self.text = "Release here to confirm"
        
        def on_release(self, touch):
            print("Action confirmed!")
            self.text = "Confirmed"
        
        def on_cancel(self, touch):
            print("Action cancelled")
            self.text = "Cancelled - press again"

When `always_release=True`, the behavior remains the same - `on_release` always fires
and `on_cancel` never fires:

.. code-block:: python

    # Example: Always release (drag-and-drop style)
    class DragButton(ButtonBehavior, Label):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.always_release = True  # Release fires anywhere
        
        def on_release(self, touch):
            print(f"Released at {touch.pos} - on_cancel never fires")

**Internal Hooks for Subclassing**

The methods `_do_press()`, `_do_release()`, and `_do_cancel()` are now documented as
internal hooks for subclasses (like `ToggleButtonBehavior`). These are called before
the corresponding public events are dispatched and now also receive the `touch` argument.

.. note::
    Avoid using these methods, they are for internal state management in subclasses. Application code
    should use the `on_press`, `on_release`, and `on_cancel` events instead.

.. code-block:: python

    class CustomButton(ButtonBehavior, Label):
        def _do_press(self, touch):
            # Internal state changes before event dispatch (for internal use only)
            super()._do_press(touch)
            self._internal_state = "pressing"
            self._press_position = touch.pos
        
        def on_press(self, touch):
            # Public event handler for application logic
            print(f"Button pressed at {touch.pos} - use this for your logic")

**Summary of Breaking Changes**

+-------------------------+---------------------------+------------------------------------------+
| Removed/Changed         | Kivy 2.x.x                | Kivy 3.x.x                               |
+=========================+===========================+==========================================+
| `state` property        | `'normal'` or `'down'`    | Removed - use `pressed` (read-only)      |
+-------------------------+---------------------------+------------------------------------------+
| `min_state_time`        | NumericProperty (0.035)   | Removed - implement manually             |
+-------------------------+---------------------------+------------------------------------------+
| `last_touch`            | ObjectProperty            | Removed - events receive `touch` arg     |
+-------------------------+---------------------------+------------------------------------------+
| `trigger_action()`      | Method available          | Removed - dispatch events with mock      |
+-------------------------+---------------------------+------------------------------------------+
| Event signatures        | `on_press()`              | `on_press(touch)` - touch argument added |
|                         | `on_release()`            | `on_release(touch)`                      |
+-------------------------+---------------------------+------------------------------------------+
| `on_release` behavior   | Fires on first touch up   | Fires after all touches released         |
+-------------------------+---------------------------+------------------------------------------+
| `on_cancel` event       | Not available             | **New** - `on_cancel(touch)` fires on    |
|                         |                           | drag outside bounds                      |
+-------------------------+---------------------------+------------------------------------------+
| `always_release=False`  | Silent non-release        | Explicit `on_cancel` event with touch    |
+-------------------------+---------------------------+------------------------------------------+
| Internal hooks          | Undocumented              | Documented `_do_*(touch)` methods        |
+-------------------------+---------------------------+------------------------------------------+

====================
ToggleButtonBehavior
====================

*Replacement of `state` with `activated` and Major API Improvements*

In Kivy 3.x.x, `ToggleButtonBehavior` has undergone significant improvements and changes.
The most notable change is replacing the `state` OptionProperty with an `activated` boolean property (`AliasProperty`),
along with new features like scoped groups and the `toggle_on` property.

**Migrating from `state` to `activated`**

The `state` property (`'normal'` or `'down'`) has been replaced with a boolean `activated` property:

.. code-block:: python

    # Kivy 2.x.x
    if toggle.state == 'down':
        print("Toggle is active")
        toggle.state = 'normal'  # Deactivate
    
    # Kivy 3.x.x
    if toggle.activated:
        print("Toggle is active")
        toggle.activated = False  # Deactivate

In KV language:

.. code-block:: kv

    # Kivy 2.x.x
    ToggleButton:
        text: "ON" if self.state == 'down' else "OFF"
        color: (0, 1, 0, 1) if self.state == 'down' else (1, 1, 1, 1)
    
    # Kivy 3.x.x
    ToggleButton:
        text: "ON" if self.activated else "OFF"
        color: (0, 1, 0, 1) if self.activated else (1, 1, 1, 1)

**New `on_activated` Event**

Replace `on_state` bindings with `on_activated`:

.. code-block:: python

    # Kivy 2.x.x
    class MyToggle(ToggleButtonBehavior, Label):
        def on_state(self, instance, value):
            if value == 'down':
                print("Activated")
                self.background_color = (0, 1, 0, 1)
            else:
                print("Deactivated")
                self.background_color = (1, 1, 1, 1)
    
    # Kivy 3.x.x
    class MyToggle(ToggleButtonBehavior, Label):
        def on_activated(self, instance, value):
            if value:
                print("Activated")
                self.color = (0, 1, 0, 1)
            else:
                print("Deactivated")
                self.color = (1, 1, 1, 1)

In KV language, bind to property changes:

.. code-block:: kv

    # Kivy 2.x.x
    <MyToggle@ToggleButton>:
        on_state: app.handle_toggle(self, self.state)
    
    # Kivy 3.x.x
    <MyToggle@ToggleButton>:
        on_activated: app.handle_toggle(self, self.activated)

**New `toggle_on` Property**

A new `toggle_on` property controls when the toggle state changes - either on press
or on release (default):

.. code-block:: python

    # Kivy 3.x.x - Toggle immediately on press
    ToggleButton:
        toggle_on: 'press'
    
    # Kivy 3.x.x - Toggle on release (default)
    ToggleButton:
        toggle_on: 'release'

This is useful when you want instant visual feedback:

.. code-block:: python

    from kivy.uix.behaviors import ToggleButtonBehavior
    from kivy.uix.label import Label
    
    class InstantToggle(ToggleButtonBehavior, Label):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.toggle_on = 'press'  # Toggle immediately
        
        def on_activated(self, instance, value):
            self.text = "ON" if value else "OFF"

**Scoped Groups (New Tuple Syntax)**

Groups can now be scoped to specific widget owners using tuple syntax. This prevents
conflicts when creating reusable components:

.. code-block:: python

    # Kivy 2.x.x - Only global groups (string)
    ToggleButton:
        group: 'options'  # Global across entire application
    
    # Kivy 3.x.x - Global groups (still supported)
    ToggleButton:
        group: 'options'
    
    # Kivy 3.x.x - Scoped groups (NEW)
    ToggleButton:
        group: (root, 'options')  # Scoped to 'root' widget

**Scoped Group Format**: ``(owner, name)``

- **owner**: Any object to scope the group to (typically a widget)
- **name**: Hashable identifier (string, int, enum, etc.)

Example of reusable component with scoped groups:

.. code-block:: python

    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.togglebutton import ToggleButton
    
    class FilterPanel(BoxLayout):
        """Reusable panel with independent toggle groups."""
        
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            
            # Each FilterPanel instance has its own "size" group
            for size in ["Small", "Medium", "Large"]:
                btn = ToggleButton(
                    text=size,
                    group=(self, "size"),  # Scoped to this FilterPanel instance
                    allow_no_selection=False
                )
                self.add_widget(btn)
    
    # Multiple panels won't interfere with each other
    panel1 = FilterPanel()  # Has independent "size" group
    panel2 = FilterPanel()  # Has independent "size" group

In KV language:

.. code-block:: kv

    <FilterPanel@BoxLayout>:
        ToggleButton:
            text: "Small"
            group: (root, "size")  # Scoped to FilterPanel instance
        ToggleButton:
            text: "Medium"
            group: (root, "size")
        ToggleButton:
            text: "Large"
            group: (root, "size")
    
    # Each instance has independent groups
    BoxLayout:
        FilterPanel:  # Independent "size" group
        FilterPanel:  # Independent "size" group

**When to Use Scoped vs Global Groups**

Use **global groups** (string) when:
- You want all toggles across the app to share the same group
- Building simple single-instance interfaces

Use **scoped groups** (tuple) when:
- Creating reusable components with internal toggle groups
- Multiple instances of the same component shouldn't interfere
- Building complex layouts with nested toggle groups

**Method Changes: `get_widgets()` → `get_group()`**

The static method `get_widgets(groupname)` has been replaced with an instance method
`get_group()`:

.. code-block:: python

    # Kivy 2.x.x - Static method
    widgets = ToggleButtonBehavior.get_widgets('mygroup')
    for widget in widgets:
        print(widget.text)
    del widgets  # Always delete to prevent memory leaks
    
    # Kivy 3.x.x - Instance method
    widgets = my_toggle_button.get_group()
    for widget in widgets:
        print(widget.text)
    del widgets  # Still recommended to delete to prevent memory leaks

The new `get_group()` method:
- Returns widgets in the same group as the calling instance
- Works with both global and scoped groups automatically
- Includes the calling widget in the returned list

.. code-block:: python

    # Example usage
    from kivy.app import App
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.togglebutton import ToggleButton
    
    class MyApp(App):
        def build(self):
            layout = BoxLayout()
            
            btn1 = ToggleButton(text="Option 1", group="options")
            btn2 = ToggleButton(text="Option 2", group="options")
            btn3 = ToggleButton(text="Option 3", group="options")
            
            layout.add_widget(btn1)
            layout.add_widget(btn2)
            layout.add_widget(btn3)
            
            # Get all widgets in btn1's group
            group_widgets = btn1.get_group()
            print(f"Group has {len(group_widgets)} widgets")  # Prints: 3
            del group_widgets
            
            return layout

**Removal of `_clear_groups()` and `_release_group()`**

The static method `_clear_groups()` and instance method `_release_group()` have been
removed. Group management is now handled automatically through weak references.

.. code-block:: python

    # Kivy 2.x.x - Manual group management
    class MyToggle(ToggleButtonBehavior, Label):
        def custom_release(self):
            self._release_group(self)
            self.state = 'normal'
    
    # Kivy 3.x.x - Automatic group management
    class MyToggle(ToggleButtonBehavior, Label):
        def custom_release(self):
            self.activated = False  # Automatically manages group

**Improved Group Cleanup**

Group management now uses `WeakSet` for automatic cleanup when widgets are deleted.
You no longer need to manually clean up groups:

.. code-block:: python

    # Kivy 2.x.x - Potential memory leaks if not careful
    toggle = ToggleButton(group='mygroup')
    del toggle  # Weak reference might linger
    
    # Kivy 3.x.x - Automatic cleanup
    toggle = ToggleButton(group='mygroup')
    del toggle  # Automatically removed from group via WeakSet


**Summary of Breaking Changes**

+---------------------------+---------------------------+----------------------------------------+
| Removed/Changed           | Kivy 2.x.x                | Kivy 3.x.x                             |
+===========================+===========================+========================================+
| `state` property          | `'normal'` or `'down'`    | Replaced with `activated` (bool)       |
+---------------------------+---------------------------+----------------------------------------+
| `on_state` event          | Fired on state change     | Replaced with `on_activated`              |
+---------------------------+---------------------------+----------------------------------------+
| `toggle_on` property      | Not available             | **New** - 'press' or 'release'         |
+---------------------------+---------------------------+----------------------------------------+
| Group syntax              | String only               | String or (owner, name) tuple          |
+---------------------------+---------------------------+----------------------------------------+
| `get_widgets(group)`      | Static method             | Replaced with `get_group()` instance   |
+---------------------------+---------------------------+----------------------------------------+
| `_clear_groups()`         | Static method             | Removed - automatic cleanup            |
+---------------------------+---------------------------+----------------------------------------+
| `_release_group()`        | Instance method           | Removed - automatic via `activated`    |
+---------------------------+---------------------------+----------------------------------------+
| Group management          | Manual weak references    | Automatic with `WeakSet`               |
+---------------------------+---------------------------+----------------------------------------+


===================
CheckBox and Switch
===================

*`active` is renamed to `activated`*

`CheckBox` is built on `ToggleButtonBehavior`, so its `active` property and
`on_active` event became `activated` and `on_activated`. `Switch` is not a
`ToggleButtonBehavior` widget, but its `active` property and `on_active` event
are renamed the same way, so both on/off widgets use one name. No deprecated
aliases are kept: `active` and `on_active` no longer exist on these widgets.

.. code-block:: python

    # Kivy 2.x.x
    checkbox = CheckBox(active=True)
    switch = Switch(active=True)
    switch.bind(active=callback)

    # Kivy 3.x.x
    checkbox = CheckBox(activated=True)
    switch = Switch(activated=True)
    switch.bind(activated=callback)

.. code-block:: kv

    # Kivy 2.x.x
    Switch:
        active: True
        on_active: app.power(self.active)

    # Kivy 3.x.x
    Switch:
        activated: True
        on_activated: app.power(self.activated)


=========
Clipboard
=========

*The macOS nspaste clipboard provider is removed*

The ``nspaste`` provider, which needed pyobjus, is removed. The ``sdl3``
clipboard uses the same macOS pasteboard and is used instead. It handles
text the same way, including Unicode, large text and copying to and from
other apps.

**Migration Impact**

Replace ``KIVY_CLIPBOARD=nspaste`` with ``KIVY_CLIPBOARD=sdl3``.

=====
Clock
=====

*Improved @triggered Decorator Behavior, Instance Isolation and Debouncing*

In Kivy 3.x.x, the :func:`~kivy.clock.triggered` decorator has been significantly
improved. Previously, when used as a method decorator, it shared a single trigger
and state across all instances of a class. This meant that calling the method on
one instance would throttle calls on all other instances, and arguments from
different instances could overwrite each other.

**Behavior Changes**

* Improved **Instance Isolation**: Each instance now has its own isolated trigger and
  argument storage. Calling a triggered method on ``widget_a`` no longer affects
  ``widget_b``.
* Improved **Lazy Initialization**: Triggers are now created only when the decorated
  function is first called, improving initialization performance.
* New **is_triggered Property**: A new ``is_triggered`` property was added to the decorated
  function/method, allowing you to check if a call is currently pending.
* New **debounce Parameter**: A new ``debounce=False`` (default) parameter was
  added.

  * **Throttling** (default): Subsequent calls while a trigger is active
    update the arguments but do *not* reset the timer. The function fires once
    after the initial timeout.
  * **Debouncing** (``debounce=True``): Subsequent calls cancel any pending
    execution and reschedule it. The function only fires after the caller
    stops calling it for the duration of the ``timeout``.

**Migration Impact**

This is primarily a **bug fix** and a set of **new features**. It should not
require code changes for most applications. However, if your codebase
intentionally relied on the legacy shared throttling behavior across different
instances, you can restore this behavior by using the ``@classmethod`` 
decorator above ``@triggered``. 

This ensures the trigger is bound to the class object rather than individual 
instances, restoring the shared behavior in an idiomatic way.

.. code-block:: python

    class MyWidget(Widget):
        # Default in 3.x.x: Isolated per instance
        @triggered(0.1)
        def sync_ui(self, *args):
            pass

        # Shared behavior (same as legacy 2.x.x): Shared by all instances
        @classmethod
        @triggered(0.1)
        def sync_shared_data(cls, *args):
            pass

        # Optional: Debouncing (0.1s from the LAST call)
        @triggered(0.1, debounce=True)
        def search_input(self, text):
            pass


=============
AliasProperty
=============

*Consistent Dispatch for the First Change and for* ``None`` *Getter Results*

In Kivy 3.x.x, :class:`~kivy.properties.AliasProperty` follows these rules when
one of its ``bind`` properties changes (see
`#6901 <https://github.com/kivy/kivy/issues/6901>`_ and
`#9405 <https://github.com/kivy/kivy/issues/9405>`_):

* With ``cache=True``, it dispatches when the getter returns a new value. The
  first change to a ``bind`` property after the object is created always
  dispatches, even if the getter returns the same value.
* With ``cache=False``, it dispatches on every change to a ``bind`` property.

**Behavior Changes**

* **A read no longer suppresses the first dispatch** (``cache=True``). In
  Kivy 2.x.x, reading the property before its first ``bind`` change primed
  the cache, and that change was then dispatched only if the getter's value
  differed. The first change now dispatches whether or not the property was
  read.
* **Fixed missed dispatches when the getter returns** ``None``
  (``cache=False``). In Kivy 2.x.x, a ``bind`` change that made the getter
  return ``None`` was not dispatched.

.. code-block:: python

    from kivy.event import EventDispatcher
    from kivy.properties import NumericProperty, AliasProperty

    class Rect(EventDispatcher):
        width = NumericProperty(0)
        height = NumericProperty(0)

        def _get_aspect_ratio(self):
            return (self.width / self.height) if self.height else None

        aspect_ratio = AliasProperty(
            _get_aspect_ratio, None, bind=('width', 'height'), cache=False)

        def on_aspect_ratio(self, instance, value):
            print(f'aspect_ratio: {value}')

    # Kivy 2.x.x
    r = Rect(width=100)   # no dispatch
    r.height = 1   # prints "aspect_ratio: 100.0"
    r.height = 0   # missing dispatch - `on_aspect_ratio` is NOT called

    # Kivy 3.x.x
    r = Rect(width=100)   # prints "aspect_ratio: None"
    r.height = 1   # prints "aspect_ratio: 100.0"
    r.height = 0   # prints "aspect_ratio: None"

**Migration Impact**

These are bug fixes, and most applications need no changes. A callback on a
cached ``AliasProperty`` that reads the property before its first ``bind``
change may now be called once for that change even though the value did not
change. A callback on a non-cached ``AliasProperty`` is now also called when
the getter returns ``None``. If the callback should only run when the value
changes, compare against the previous value inside the callback.

============
EffectWidget
============

*Effects are redrawn only when needed*

In Kivy 2.x.x, an :class:`~kivy.uix.effectwidget.EffectWidget` redrew its
effects every frame. In Kivy 3.x.x, this only happens if an effect's shader uses
the ``time`` uniform. Any other effect is redrawn when its input, its shader or
its uniforms change, so an app that isn't changing no longer keeps drawing.

**Migration Impact**

Most apps need no changes, including those that only use the effects provided
with Kivy. If an effect of your own no longer updates, check for these cases:

* **The effect reads a second texture.** Kivy can't tell when the content of a
  texture changes. Ask for a redraw after each change.
* **A list in** ``uniforms`` **is changed in place.** Assign it again.
* **The shader is set directly.** Use ``set_fs()`` instead of ``shader.fs``.

.. code-block:: python

    # effect is an AdvancedEffectBase used by an EffectWidget

    # A second texture, bound with BindTexture in effect.fbo
    mask_texture.blit_buffer(data, colorfmt='rgb')
    effect.fbo.ask_update()

    # A uniform's list, changed in place
    position[0] = touch.x
    effect.uniforms['position'] = position

    # A new fragment shader
    effect.fbo.set_fs(fragment_shader)


====================
Mouse Input Provider
====================

*Multiple Mouse Buttons Can Now Be Held Down Simultaneously*

In Kivy 3.x.x, the mouse input provider
(:class:`~kivy.input.providers.mouse.MouseMotionEventProvider`) has been
fixed to correctly track multiple mouse buttons that are held down at the
same time when multitouch simulation is disabled (``disable_multitouch``)
(see `#3597 <https://github.com/kivy/kivy/issues/3597>`_).

**Behavior Changes**

* **Multiple simultaneous button-drags are now tracked independently.**
  Previously, the provider only tracked a single "current drag" at a time.
  If a second mouse button was pressed while a first button was still held
  down, the second button's press was silently ignored (no
  ``on_touch_down`` was dispatched for it) until the first button was
  released. Now, each button gets its own independent touch when
  ``disable_multitouch`` is set, so pressing a second (or third) button
  while another is held correctly dispatches its own
  ``on_touch_down``/``on_touch_move``/``on_touch_up`` sequence.
* This change only affects behavior when ``disable_multitouch`` is active.
  When multitouch simulation is enabled (the default), only one simulated
  touch (the red dot) is tracked at a time, as before.

.. code-block:: python

    from kivy.app import App
    from kivy.uix.widget import Widget


    class MainWindow(Widget):
        def on_touch_down(self, touch):
            print(f'{touch.button} is being pressed')


    class TestingApp(App):
        def build(self):
            return MainWindow()


    if __name__ == '__main__':
        TestingApp().run()

    # config: [input] mouse = mouse,disable_multitouch

    # Kivy 2.x.x
    # press and hold left -> "left is being pressed"
    # press right while left is still held -> (nothing printed)

    # Kivy 3.x.x
    # press and hold left -> "left is being pressed"
    # press right while left is still held -> "right is being pressed"

**Migration Impact**

This is primarily a **bug fix**. It should not require code changes for
most applications, and mainly benefits applications using
``disable_multitouch`` that need to respond to more than one mouse button
at a time (e.g. left + right held together).

========
Spelling
========

*The osxappkit spelling provider uses rubicon-objc*

**Behavior Changes**

- The macOS ``osxappkit`` provider uses
  `rubicon-objc <https://github.com/beeware/rubicon-objc>`_, which is
  installed with Kivy on macOS, instead of PyObjC, which wasn't. It no
  longer needs any extra package.
- It implements :meth:`~kivy.core.spelling.SpellingBase.check`, which
  raised ``NotImplementedError`` in Kivy 2.x.x.

**Migration Impact**

No code changes are needed. Apps that installed PyObjC only for spelling
can remove it.

=====
Image
=====

*Playing animated webp files*

**Behavior Changes**

- Kivy 2.x.x couldn't play an animated ``webp`` file with its default
  providers. In Kivy 3.x.x the ``pil`` provider plays it, if Pillow is
  installed.
- The ``sdl3`` and ``imageio`` (macOS and iOS) providers come first, but only
  load the first frame. Kivy logs a warning when that happens.

**Migration Impact**

To play the animation, request the ``pil`` provider for the image:

.. code-block:: kv

    Image:
        source: 'anim.webp'
        image_provider: 'pil'

*Restarting and pausing an animation*

**Behavior Changes**

- :meth:`Image.anim_reset(True) <kivy.core.image.Image.anim_reset>` now
  restarts the animation from the first frame. In Kivy 2.x.x it continued with
  the next frame.
- :attr:`Image.anim_index <kivy.core.image.Image.anim_index>` is now the index
  of the frame being shown. In Kivy 2.x.x it was the index of the next frame,
  except in an ``on_texture`` handler.

**Migration Impact**

If you used ``anim_reset(False)`` and ``anim_reset(True)`` to pause and resume
an animation, change ``anim_delay`` instead:

.. code-block:: python

    # Pause on the current frame
    image.anim_delay = -1

    # Resume
    image.anim_delay = 0.25

If you subtracted 1 from ``anim_index`` to get the current frame, use
``anim_index`` as it is.

===
SVG
===

*Removal of the experimental kivy.graphics.svg module*

In Kivy 3.x.x, the experimental ``Svg`` canvas instruction in
``kivy.graphics.svg`` has been removed, along with its example scripts under
``examples/svg/`` (``benchmark.py``, ``main.py``, ``main-smaa.py``) and its
Factory registration. The module had been marked experimental since its
introduction and is superseded by the new SVG support added in Kivy 3.x.x.

**Replacement: SvgWidget / AsyncSvgWidget**

For most use cases, drop in :class:`~kivy.uix.svg.SvgWidget` (local sources)
or :class:`~kivy.uix.svg.AsyncSvgWidget` (network sources):

.. code-block:: python

    # Kivy 2.x.x
    from kivy.graphics.svg import Svg

    with widget.canvas:
        Svg('image.svg')

    # Kivy 3.x.x
    from kivy.uix.svg import SvgWidget

    widget.add_widget(SvgWidget(source='image.svg'))

In KV language:

.. code-block:: kv

    # Kivy 3.x.x
    SvgWidget:
        source: 'image.svg'

**Replacement: kivy.core.svg image provider**

For loading SVGs through the standard image pipeline (for example as a
texture for :class:`~kivy.uix.image.Image`), the new ``kivy.core.svg``
provider is selected automatically when an ``.svg`` source is loaded; no
explicit import or Factory registration is required.

**Factory registration**

The ``Svg`` Factory entry that pointed at ``kivy.graphics.svg`` has been
removed. ``SvgWidget`` and ``AsyncSvgWidget`` are registered in the Factory
under their own names and can be used directly from KV.


================================
Application Storage Directories
================================

*Linux user_data_dir Path Change (XDG Compliance Fix)*

In Kivy 3.x.x, the ``App.user_data_dir`` path on Linux has been corrected to follow
the XDG Base Directory specification. Previously, it incorrectly used ``XDG_CONFIG_HOME``
(for configuration files); it now correctly uses ``XDG_DATA_HOME`` (for application data).

**Path Changes on Linux:**

+------------------------+------------------------------------------+----------------------------------------------+
| Property               | Kivy 2.x.x                               | Kivy 3.x.x                                   |
+========================+==========================================+==============================================+
| ``user_data_dir``      | ``~/.config/<app_name>`` (incorrect)     | ``~/.local/share/<app_name>`` (XDG-compliant)|
+------------------------+------------------------------------------+----------------------------------------------+

**Impact:**

If your Linux application uses ``App.user_data_dir`` to store user data, the data
will now be stored in a different location after upgrading to Kivy 3.x.x. This is
the correct XDG-compliant location, but existing apps may need to migrate their data.

**Migration Options:**

1. **Manual Migration** (Recommended for production apps)

   Move existing data from the old location to the new location during app startup:

**Note:** Windows, macOS, iOS, and Android paths are unchanged.


*New App.user_cache_dir Property*

Kivy 3.x.x introduces a new ``App.user_cache_dir`` property for temporary/cache data
that the system may delete at any time.

This is **not a breaking change** - it's a new optional property. Existing apps
continue to work unchanged.

**Platform Paths:**

- Windows: ``%APPDATA%\<app_name>\Cache``
- macOS: ``~/Library/Caches/<app_name>``
- Linux: ``~/.cache/<app_name>`` (respects ``$XDG_CACHE_HOME``)
- Android: ``Context.getCacheDir()``
- iOS: ``~/Library/Caches/<app_name>``

*New KIVY_DESKTOP_PATH_ID Environment Variable*

Kivy 3.x.x introduces ``KIVY_DESKTOP_PATH_ID`` to set user-friendly application
directory names on desktop platforms.

This is **not a breaking change** - it's opt-in. Existing apps continue to work
unchanged unless you explicitly set this environment variable.

**Key Feature:**

Setting ``KIVY_DESKTOP_PATH_ID`` creates an **application-specific** location for
the ``.kivy`` directory containing the config and log files. Without
``KIVY_DESKTOP_PATH_ID``, the config and logs are placed in a single global
``.kivy`` directory (``~/.kivy``).

This means multiple Kivy applications can now have their own isolated configuration
and log directories, preventing conflicts between different applications.

**When Set:**

The variable provides a human-readable application title for directories, making it
easier for end users to identify your app's directories when browsing their filesystem.

**Example:**

.. code-block:: python

    import os
    os.environ['KIVY_DESKTOP_PATH_ID'] = 'My Photo Editor'
    
    from kivy.app import App
    
    # On Windows, creates: %APPDATA%\My_Photo_Editor\.kivy
    # Instead of: %APPDATA%\photoeditor\.kivy

**Priority:**

``KIVY_DESKTOP_PATH_ID`` takes highest priority and affects:

- ``KIVY_HOME`` directory (overrides ``KIVY_HOME`` env var and venv detection)
- ``App.user_data_dir`` directory
- ``App.user_cache_dir`` directory

**Platform Behavior:**

- **Desktop platforms** (Windows, macOS, Linux): Uses normalized path_id for directory names
- **Mobile platforms** (iOS, Android): Ignored - uses ``App.name`` as before

**Desktop Path Examples with KIVY_DESKTOP_PATH_ID='My Photo Editor':**

+------------------+----------------------------------------------------+
| Directory        | Path                                               |
+==================+====================================================+
| KIVY_HOME        | ``~/Library/Application Support/My_Photo_Editor/`` |
|                  | ``.kivy`` (macOS)                                  |
+------------------+----------------------------------------------------+
| user_data_dir    | ``%APPDATA%\My_Photo_Editor`` (Windows)            |
+------------------+----------------------------------------------------+
| user_cache_dir   | ``%LOCALAPPDATA%\My_Photo_Editor\Cache``           |
|                  | (Windows)                                          |
+------------------+----------------------------------------------------+

**Warning:**

If you set ``KIVY_DESKTOP_PATH_ID`` in an existing app, your data will move to a new
location. You may need to migrate existing data (see Linux migration example above).

For complete documentation, see :ref:`environment` and ``examples/desktop_path_id/``.

Gestures

*Gesture matching is now rotation-invariant by default*

**Behavior Changes**

``GestureDatabase.find()`` and gesture equality (``==``) default to
``rotation_invariant=True``, and that flag now works as documented. Gestures
that differ only by rotation, such as a swipe right and a swipe left, now
match at the default ``minscore`` of 0.9 where they previously did not.

**Migration Impact**

Apps that relied on the old, uncompensated behavior should pass
``rotation_invariant=False`` to keep it.

Software Keyboard

*New: iPad floating keyboard support*

Kivy 3.x.x supports the iPad's floating and undocked keyboard. On iOS,
:attr:`Window.keyboard_height <kivy.core.window.WindowBase.keyboard_height>`
is how far the software keyboard covers the window from its bottom edge:

- A docked keyboard reports its height, as before.
- A floating or undocked keyboard covers none of the bottom edge, so
  ``keyboard_height`` is 0 and
  :attr:`~kivy.core.window.WindowBase.softinput_mode` leaves the window in
  place. Moving the floating keyboard around the screen does not move the
  window.

This matches the default behavior of UIKit's ``UIKeyboardLayoutGuide``, which
follows the keyboard only while it is docked (``followsUndockedKeyboard`` is
``NO``).

**Migration Impact**

This is **not a breaking change**, and no code changes are needed: apps that
use ``softinput_mode`` handle the floating keyboard automatically. A floating
keyboard can cover the focused widget; the user can drag it out of the way.

=============================
macOS and iOS native services
=============================

*rubicon-objc replaces pyobjus and PyObjC*

Kivy 2.x.x reached Apple APIs through pyobjus (the ``avplayer`` audio and
``nspaste`` clipboard providers) and PyObjC (the ``osxappkit`` spelling
provider). Neither was installed with Kivy, so on macOS those providers were
usually skipped. Kivy 3.x.x uses
`rubicon-objc <https://github.com/beeware/rubicon-objc>`_, a pure-Python
package installed with Kivy on macOS and iOS.

**Migration Impact**

Apps that installed pyobjus or PyObjC only for Kivy can remove them. Apps
that use them directly can keep them; they don't conflict with rubicon-objc.

Graphics

*Chained Matrix transformations apply in call order*

**Behavior Changes**

:meth:`Matrix.rotate() <kivy.graphics.transformation.Matrix.rotate>` now also
rotates the translation of the matrix, and
:meth:`Matrix.scale() <kivy.graphics.transformation.Matrix.scale>` scales the
whole matrix instead of only its diagonal. Like
:meth:`Matrix.translate() <kivy.graphics.transformation.Matrix.translate>`,
each call is applied after the transformation already in the matrix, so
``Matrix().translate(x, y, 0).rotate(angle, 0, 0, 1)`` now translates, then
rotates. Results for a new :class:`~kivy.graphics.transformation.Matrix` are
the same as before.

**Migration Impact**

Code that calls ``rotate()`` on a matrix with a translation, or ``scale()`` on
a matrix that is not diagonal, now gets a different result. To get the old
result, build each transformation from a new
:class:`~kivy.graphics.transformation.Matrix` and combine them with
:meth:`~kivy.graphics.transformation.Matrix.multiply`. For example, the old
result of ``Matrix().translate(x, y, 0).rotate(angle, 0, 0, 1)`` is
``Matrix().translate(x, y, 0).multiply(Matrix().rotate(angle, 0, 0, 1))``.

=================
OpenGL on Windows
=================

*The glew GL backend is removed; sdl3 is the default*

Kivy 2.x.x drew on Windows through GLEW by default: the ``glew`` GL backend,
from ``kivy_deps.glew``. Kivy 3.x.x removes it. SDL3, which already runs the
window, loads OpenGL instead, through the ``sdl3`` backend, now the default on
Windows. ``angle_sdl3`` stays available for machines whose OpenGL driver is
missing or older than 2.0.

**Behavior Changes**

- ``sdl3`` is the default GL backend on Windows. It uses the same graphics
  driver as ``glew`` did, and renders the same.
- ``KIVY_GL_BACKEND=glew`` logs a warning and uses the default backend.
- ``kivy_deps.glew`` and ``kivy_deps.glew_dev`` are no longer installed with
  Kivy or needed to build it, and the ``glew`` selector (``kivy[glew]``) is
  gone. If ``kivy_deps.glew`` is still installed, Kivy no longer imports it
  and logs a warning at startup.

**Migration Impact**

Most apps need no changes. Apps that set ``KIVY_GL_BACKEND=glew`` can remove
it, or set it to ``sdl3``. Remove the old packages with
``python -m pip uninstall kivy_deps.glew kivy_deps.glew_dev``. PyInstaller
spec files no longer import anything from ``kivy_deps`` (see
:ref:`migration-windows-deps`).
Cython extensions built against Kivy's headers on Windows no longer need the
GLEW headers.

See :mod:`kivy.graphics.cgl` for the GL backends.

.. _migration-windows-deps:

==========================
Native libraries (Windows)
==========================

*Kivy's Windows wheels include SDL3 and ANGLE; kivy_deps is gone*

On Windows, Kivy 2.x.x installed its native libraries as separate packages:
``kivy_deps.sdl2`` (SDL2 and its satellite libraries), ``kivy_deps.glew`` and
``kivy_deps.angle`` (ANGLE), and needed ``kivy_deps.sdl2_dev`` to build from
source. Kivy 3.x.x puts them in its own wheel, as it already did on macOS
and Linux: SDL3, SDL3_image, SDL3_mixer and SDL3_ttf in ``kivy.libs``, next
to the ``kivy`` package, and ANGLE in ``kivy\binary_deps\angle``.

**Behavior Changes**

- ``pip install kivy`` on Windows installs no ``kivy_deps.*`` packages, and
  the ``angle`` selector (``kivy[angle]``) is gone.
- Kivy no longer imports ``kivy_deps.*`` packages, so their DLLs don't load.
  It logs a warning at startup for each one that is still installed.
- ``kivy.deps``, the older name for these packages, is gone.
- :func:`~kivy.tools.packaging.pyinstaller_hooks.add_dep_paths` does nothing.
  It is only kept because PyInstaller's own hook for Kivy calls it.
- Building Kivy from source on Windows needs ``KIVY_DEPS_ROOT``, a folder
  built by ``tools/build_windows_dependencies.sh`` (see
  :ref:`kivy-source-install-windows-deps`). Without it the build stops with
  a message saying so.

**Migration Impact**

Remove the old packages with
``python -m pip uninstall kivy_deps.sdl2 kivy_deps.sdl2_dev kivy_deps.angle``,
and ``kivy_deps.sdl3`` and ``kivy_deps.sdl3_dev`` if you used a development
version of Kivy 3. In PyInstaller spec files, remove
``from kivy_deps import sdl2`` (and ``glew``, ``angle`` or ``sdl3``) and the
``*[Tree(p) for p in sdl2.dep_bins]`` entries: PyInstaller collects the
libraries from Kivy's wheel through Kivy's hook (see :ref:`packaging-win`).

If your app has a ``kivy_deps.*`` package of its own, import it yourself before
importing Kivy.


=====
Video
=====

*New default video provider on macOS and iOS: AVFoundation*

Kivy 3.x.x adds an ``avfoundation`` video provider, built on Apple's own
AVFoundation framework, and makes it the first choice on macOS and iOS. In
Kivy 2.x.x, playing video on macOS needed ffpyplayer (installed by the
``media`` or ``full`` selector) or GStreamer.

**Behavior Changes**

- Video plays with a plain ``pip install kivy``. No extra package is needed.
- Decoded frames are shared with OpenGL through ANGLE, with no copy through
  the CPU. ANGLE is the only GL backend on macOS and iOS in Kivy 3.x.x, so
  this needs no setup.
- Which formats play depends on AVFoundation, not on Kivy. MP4 and MOV files
  with H.264 or HEVC video play. Formats that ffpyplayer or GStreamer decoded
  with their own codecs and that AVFoundation can't open no longer play by
  default.
- If a video can't be shown without a CPU copy, typically because macOS
  decoded it in software, playback stops with a single log message and the
  ``on_error`` event (see *New on_error event for videos that can't play*
  below), rather than showing a black picture.
- The provider has one option, ``automatically_waits_to_minimize_stalling``,
  passed through :attr:`~kivy.uix.video.Video.options`. See that property
  for details.

**Migration Impact**

Most apps need no changes. Apps that installed ffpyplayer or GStreamer only
to play video on macOS can remove them. Keep them if the app also uses them
for audio.

To keep the Kivy 2.x.x behavior, for example to play a format AVFoundation
can't open, select the previous provider before importing Kivy:

.. code-block:: python

    import os

    os.environ['KIVY_VIDEO'] = 'ffpyplayer'  # or 'gstplayer'
    import kivy


*New default video provider on Windows: Media Foundation*

Kivy 3.x.x adds a ``mediafoundation`` video provider, built on Windows' own
Media Foundation framework, and makes it the first choice on Windows. In
Kivy 2.x.x, playing video on Windows needed GStreamer (``kivy_deps.gstreamer``,
installed by the ``media`` or ``full`` selector) or ffpyplayer.

**Behavior Changes**

- Video plays with a plain ``pip install kivy``. No extra package is needed.
- Decoded frames go straight from the GPU decoder into an OpenGL texture,
  with no copy through the CPU, on both Windows GL backends (``sdl3``
  and ``angle_sdl3``). If the graphics driver can't share textures
  that way, the provider copies each frame through the CPU instead, and
  playback still works.
- Which formats play depends on the decoders installed in Windows, not on
  Kivy. Standard MP4 files (H.264 video with AAC audio) play on any Windows
  PC. HEVC (H.265), AV1, VP9 and MPEG-2 play once Microsoft's matching video
  extension is installed from the Microsoft Store. The HEVC extension is not
  free on every PC. Formats that GStreamer or ffpyplayer decoded with their
  own codecs, and that Windows has no decoder for, no longer play by default.
- Windows "N" and "KN" editions ship without Media Foundation. There, Kivy
  skips this provider and uses the next one installed (``gstplayer`` or
  ``ffpyplayer``), or plays no video if neither is. Installing the Media
  Feature Pack (Settings > Apps > Optional features) makes Media Foundation
  available.

**Migration Impact**

Most apps need no changes. Apps that installed ``kivy_deps.gstreamer`` or
ffpyplayer only to play video on Windows can remove them. ``kivy_deps.gstreamer``
is no longer used at all: apps that still want GStreamer install
``kivy[gstreamer]`` instead (see *GStreamer provider rewritten* below).
Kivy no longer imports it either; if it is still installed, Kivy logs a
warning at startup. Remove it with
``python -m pip uninstall kivy_deps.gstreamer kivy_deps.gstreamer_dev``.
PyInstaller builds no longer need
``gstreamer.dep_bins`` for video either: Media Foundation is part of Windows,
and :func:`~kivy.tools.packaging.pyinstaller_hooks.get_deps_minimal` and
:func:`~kivy.tools.packaging.pyinstaller_hooks.get_deps_all` include the
``mediafoundation`` provider like any other.

To keep the Kivy 2.x.x behavior, for example to play a format Windows can't
decode, select the previous provider before importing Kivy:

.. code-block:: python

    import os

    os.environ['KIVY_VIDEO'] = 'gstplayer'  # or 'ffpyplayer'
    import kivy

See :ref:`environment` for the full list of ``KIVY_VIDEO`` values.


*GStreamer provider rewritten (Linux, Raspberry Pi, Windows)*

Kivy 3.x.x rewrites the ``gstplayer`` video and audio providers. GStreamer is
now loaded when Kivy runs instead of being linked when Kivy is built, so the
provider is part of every Linux, Raspberry Pi and Windows wheel. In Kivy 2.x.x
the Linux and Raspberry Pi wheels were built without it, and Windows needed
``kivy_deps.gstreamer``. ``gstplayer`` is the video provider on Linux and the
Raspberry Pi, and an optional one on Windows, after ``mediafoundation``. It is
no longer built for macOS.

**Behavior Changes**

- On Linux and the Raspberry Pi, video plays with ``pip install kivy`` plus
  the distribution's GStreamer runtime packages (see
  :ref:`install-gstreamer-linux`). No ``-dev`` packages are needed to build
  Kivy from source either.
- GStreamer 1.22 or newer is needed on Linux and 1.24 or newer on Windows.
  With an older one the provider is unavailable, and the log says why.
- On Windows, ``kivy_deps.gstreamer`` (GStreamer 1.18) is replaced by
  GStreamer's official wheels. The ``gstreamer``, ``media`` and ``full``
  selectors install them; the new ``gstreamer-restricted`` selector adds the
  restricted plugins, which include the MPEG-TS demuxer most HLS streams need
  and the MPEG-PS demuxer for ``.mpg`` files. ``kivy_deps.gstreamer`` had
  both, so an app that plays either with ``gstplayer`` on Windows needs
  ``kivy[gstreamer-restricted]``.
  GStreamer's official installer, or any build through
  ``KIVY_GSTREAMER_ROOT``, works too.
- Playback uses ``playbin3``: local files, HTTP, HLS and DASH.
- Frames are drawn from GStreamer's own GL texture when Kivy's GL context can
  share it (desktop GL on Windows; EGL or GLX on Linux). With EGL, Kivy's
  default on Linux, hardware decoders' frames are not copied at all: on the
  Raspberry Pi 5, 4K HEVC plays at full rate. Otherwise frames are uploaded as
  two NV12 planes and converted to RGB by a shader, instead of converted on
  the CPU. The ``render`` option (see :attr:`~kivy.uix.video.Video.options`)
  chooses.
- The first frame is shown when the video is loaded, before ``play()``, and
  appears again after a seek while paused. Video at more than 30 fps is no
  longer capped by the provider's polling.
- A video that can't play fires ``on_error`` with GStreamer's reason, or
  ``missing GStreamer plugin: <name>`` when a decoder or demuxer isn't
  installed.
- For audio, ``gstplayer`` is now tried after ``sdl3``, so on a machine with
  GStreamer installed sounds keep playing through SDL3 as before.
- ``kivy.lib.gstplayer`` is internal and has changed completely;
  ``glib_iteration`` and the callback-based ``GstPlayer`` are gone.

**Migration Impact**

On Linux, install GStreamer's runtime packages if video doesn't play: the log
names the missing plugin. On Windows, replace ``kivy_deps.gstreamer`` with
``kivy[gstreamer]``. To keep using GStreamer for audio:

.. code-block:: python

    import os

    os.environ['KIVY_AUDIO_OUTPUT'] = 'gstplayer'
    import kivy


*Android video provider rebuilt on Media3 ExoPlayer*

Kivy 3.x.x replaces the ``android`` video provider, which was built on
``android.media.MediaPlayer``, with one built on androidx.media3 ExoPlayer, and
makes it the video provider on Android.

**Behavior Changes**

- The app has to add ExoPlayer to its Android build as a Maven dependency,
  ``androidx.media3:media3-exoplayer``, and compile against API 36, which
  Media3 1.11 requires. Without the dependency, every video fires ``on_error``
  with a message that names it. See :ref:`packaging_android_video`.
- Frames are drawn from the decoder into an OpenGL texture without a copy
  through the CPU, as before. The crop and rotation the decoder reports are now
  applied, so portrait videos recorded on a phone play upright.
- HLS (``.m3u8``) and DASH (``.mpd``) streams play when the app also adds
  ``androidx.media3:media3-exoplayer-hls`` or ``media3-exoplayer-dash``.
- ``content://`` URIs (MediaStore, the Storage Access Framework, a share intent)
  play, in addition to paths and ``http(s)://`` URLs.
- A video that can't be played fires ``on_error`` (see *New on_error event for
  videos that can't play* below).
- Playback pauses when the app is paused and resumes with it. The player
  requests audio focus, so it pauses for a phone call.
- :meth:`~kivy.core.video.VideoBase.generate_thumbnail` is supported.

**Migration Impact**

Add the dependency, and raise the compile SDK, in the app's build. With
Buildozer, in ``buildozer.spec``:

.. code-block:: ini

    android.api = 36
    android.gradle_dependencies = androidx.media3:media3-exoplayer:1.11.1

With kivyforge, in ``pyproject.toml``:

.. code-block:: toml

    [tool.kivy.android]
    compile_sdk = 36

    [tool.kivy.android.gradle]
    dependencies = ["androidx.media3:media3-exoplayer:1.11.1"]

Apps that play network sources also need the ``INTERNET`` permission. Apps whose
release builds run R8 need a keep rule for Media3; see
:ref:`packaging_android_video`.


*New on_error event for videos that can't play*

Kivy 3.x.x adds an ``on_error`` event to :class:`~kivy.core.video.VideoBase`,
:class:`~kivy.uix.video.Video` and :class:`~kivy.uix.videoplayer.VideoPlayer`.
It fires when a video can't be loaded or played: a missing file, a format with
no installed decoder, a corrupt file, an invalid URL, or a stream that fails
during playback. In Kivy 2.x.x such a video logged an error at most, and
:attr:`~kivy.uix.video.Video.loaded` stayed ``False`` with no event, so an app
couldn't tell a failed video from one that was still loading.

**Behavior Changes**

- When a video fails, playback stops: :attr:`~kivy.uix.video.Video.state`
  becomes ``'stop'``, :attr:`~kivy.uix.video.Video.buffering` becomes
  ``False``, and then ``on_error`` fires once, with a message describing the
  failure. :attr:`~kivy.uix.video.Video.loaded` stays ``False``.
- Nothing is raised. An app that doesn't bind ``on_error`` keeps running; the
  only visible difference is that ``state`` changes to ``'stop'``.
- A missing local file is now reported too. In Kivy 2.x.x
  :class:`~kivy.uix.video.Video` passed no filename to the provider when the
  file couldn't be found, and nothing reported it.
- The Media Foundation (Windows), AVFoundation (macOS, iOS), Android and
  GStreamer providers fire ``on_error``. The ``ffpyplayer`` provider doesn't
  yet: with it, only a missing local file is reported.

**Migration Impact**

Apps that waited for :attr:`~kivy.uix.video.Video.loaded` with a timeout to
detect a failed video can bind ``on_error`` instead. Code that sets ``state``
back to ``'play'`` whenever it changes to ``'stop'``, for example to replay a
video, should check for an error first, so it doesn't keep restarting a video
that can't play.

.. code-block:: python

    from kivy.uix.video import Video

    def on_video_error(video, error):
        print('Video failed:', error)  # for example, show a message instead

    video = Video(source='movie.mp4', state='play')
    video.bind(on_error=on_video_error)

=====
Audio
=====

*sdl3 is tried first on every platform*

In Kivy 2.x.x the default audio order was ``gstplayer``, ``ffpyplayer``,
``sdl2``, ``avplayer``, and the ``android`` provider was only used if the app
selected it. Kivy 3.x.x tries ``sdl3`` first on every platform, then the
platform's own provider (``avplayer`` on macOS and iOS, ``mediafoundation``
on Windows, ``android`` on Android), then ``gstplayer``, then
``ffpyplayer``. A file goes to the first
of these that claims its extension.

**Behavior Changes**

- Windows, Linux and the Raspberry Pi with GStreamer installed: wav, ogg,
  flac and mp3 play through ``sdl3`` instead of ``gstplayer``. GStreamer
  plays the formats SDL3 doesn't, such as m4a and aac. On Windows and Linux,
  ``sdl3`` also plays opus, tracker modules (mod, xm, it, s3m and others)
  and game music formats (spc, nsf, vgm and others).
- Desktop apps with ffpyplayer installed: ffpyplayer came before SDL2 and
  played every format it reads. It is now tried last, for formats no other
  provider claims.
- macOS: wav, ogg, flac and mp3 already played through SDL2 ahead of
  AVFoundation, so nothing changes unless ffpyplayer was installed.
- iOS: Kivy 2.x.x played everything through SDL2 (kivy-ios sets
  ``KIVY_AUDIO=sdl2``, which Kivy 3.x.x ignores). m4a, aac, caf and aiff now
  play through ``avplayer``.
- Android: apps without ffpyplayer played everything through SDL2. m4a, aac,
  opus and MIDI now play through the ``android`` provider. Apps that bundled
  ffpyplayer had all their audio played by it; in Kivy 3.x.x they get
  ``sdl3`` unless they select ffpyplayer, whose recipe must then be built
  against SDL3.

**Migration Impact**

Most apps need no changes. To keep a provider that came first in Kivy
2.x.x, select it before importing Kivy, or pass ``audio_output_provider``
to :meth:`~kivy.core.audio_output.SoundLoader.load` for one sound:

.. code-block:: python

    import os

    os.environ['KIVY_AUDIO_OUTPUT'] = 'gstplayer,sdl3'  # or 'ffpyplayer,sdl3'
    import kivy

*Looping and events with the sdl3 audio provider*

**Behavior Changes**

- Looping sounds (``loop = True``) are looped by SDL_mixer itself, with no
  gap between passes. In Kivy 2.x.x, Kivy restarted the sound after it
  ended, which left a gap of up to about 100 ms and dispatched ``on_stop``
  and ``on_play`` on every pass. Now ``on_play`` is dispatched once, and
  ``on_stop`` only when the sound is stopped or ``loop`` is turned off and
  the sound reaches its end.
- :meth:`~kivy.core.audio_output.Sound.play` and
  :meth:`~kivy.core.audio_output.Sound.stop` dispatch ``on_stop`` only if
  the sound was playing, as in Kivy 2.x.x.
- :meth:`~kivy.core.audio_output.Sound.seek` and
  :meth:`~kivy.core.audio_output.Sound.get_pos` work. Kivy 2.x.x's ``sdl2``
  provider didn't implement them.
- ``sdl3`` doesn't play MIDI (``.mid``), which Kivy 2.x.x could play
  through SDL2_mixer's music API depending on how SDL2_mixer was built.
  Tracker formats (``.mod``, ``.xm``, ``.s3m``, ``.it`` and others) play
  through ``sdl3`` on Windows and Linux, whose SDL3_mixer builds include
  libxmp, but not on macOS, iOS or Android.

**Migration Impact**

Code that counted ``on_stop`` or ``on_play`` events to track loop passes
needs another approach, such as checking
:meth:`~kivy.core.audio_output.Sound.get_pos`. Apps that play MIDI files
(except on Android, where the ``android`` provider plays them), or tracker
files on macOS, iOS or Android, need to convert them, for example to Ogg
or MP3.

*Choosing the iOS audio session category*

On iOS, the ``sdl3`` provider sets the app's audio session category when it
opens the audio device. As in Kivy 2.x.x, SDL's default plays sound even
when the silent switch is on, and lowers other apps' audio while Kivy plays.
The new ``KIVY_AUDIO_CATEGORY`` environment variable selects another
category, for example ``ambient`` for games and UI sounds that should
respect the silent switch and mix with music from other apps:

.. code-block:: python

    import os

    os.environ['KIVY_AUDIO_CATEGORY'] = 'ambient'
    import kivy

The device now opens when the first ``sdl3`` sound is created, rather than
when Kivy checks which formats ``sdl3`` supports. If an ``avplayer`` sound
is created first, it sets the same category, so the category doesn't depend
on which provider is used first. See :ref:`environment` for all values.

*New on_eos and on_error events, and pausing*

Kivy 3.x.x adds two events and a state to :class:`~kivy.core.audio_output.Sound`.
In Kivy 2.x.x a sound that reached its end and one that was stopped both
dispatched only ``on_stop``, a sound that failed during playback at most logged
an error, and a sound could not be paused.

**Behavior Changes**

- ``on_eos`` is dispatched when a sound reaches its end and
  :attr:`~kivy.core.audio_output.Sound.loop` is ``False``, just before
  ``on_stop``. ``on_stop`` alone now means the sound was stopped before its end.
- ``on_error`` is dispatched, with a message, when a loaded sound can't be
  played: its audio data turns out to be damaged, the audio device is lost, a
  stream drops, or a new :attr:`~kivy.core.audio_output.Sound.source` can't be
  opened. :attr:`~kivy.core.audio_output.Sound.state` is already ``'stop'``,
  and ``on_stop`` is not dispatched. A sound that ends almost as soon as it
  starts, having played under a tenth of its length, is reported this way, as
  probably damaged.
- :meth:`~kivy.core.audio_output.Sound.pause` and
  :meth:`~kivy.core.audio_output.Sound.resume` are new, and
  :attr:`~kivy.core.audio_output.Sound.state` can be ``'pause'``. No event is
  dispatched for either; bind ``state`` to follow them.
- Setting :attr:`~kivy.core.audio_output.Sound.source` on an existing sound no
  longer raises when the new file can't be opened; ``on_error`` is dispatched
  instead.

**Migration Impact**

Code that bound ``on_stop`` to react to a sound finishing can bind ``on_eos``
instead, so it doesn't also run when the app stops the sound. Code that
restarts a sound whenever ``state`` becomes ``'stop'`` should bind ``on_error``
too, so it doesn't keep restarting a sound that can't play. Code that compares
``state`` with ``'play'`` and ``'stop'`` only should handle ``'pause'``.

.. code-block:: python

    from kivy.core.audio_output import SoundLoader

    def on_sound_error(sound, error):
        print('Sound failed:', error)

    sound = SoundLoader.load('music.ogg')
    if sound:
        sound.bind(on_eos=lambda sound: print('finished'),
                   on_error=on_sound_error)
        sound.play()

*SoundLoader.load() tries the next provider when one fails*

In Kivy 2.x.x :meth:`~kivy.core.audio_output.SoundLoader.load` gave a file to
the first provider that claimed its extension, and if that provider couldn't
open it, no other provider was tried.

**Behavior Changes**

- When a provider can't open a file, the next provider that claims its
  extension is tried. If none can, one warning names each provider tried and
  its reason, and ``None`` is returned::

      Audio: Unable to load song.m4a: sdl3: <reason>; gstplayer: <reason>

- With ``KIVY_PROVIDER_STRICT=1``, a file no provider can open raises
  :class:`~kivy.core.audio_output.SoundLoadError` (a subclass of
  ``Exception``, which strict mode raised before).
- ``audio_output_provider=`` is tried first, then the other providers, without
  trying it a second time.
- ``file://`` URLs are converted to local paths. Other URLs (for example
  ``http://`` or ``content://``) go to the one provider that opens their scheme
  on the platform (see :meth:`~kivy.core.audio_output.Sound.schemes`); the
  extension is not checked, and no other provider is tried.

**Migration Impact**

None for most apps: files that loaded before load the same way, and some that
didn't now load through another provider. Apps that caught a bare
``Exception`` from ``SoundLoader.load()`` in strict mode still do; they can
catch :class:`~kivy.core.audio_output.SoundLoadError` instead.

*Stopping, unloading and changing source*

Kivy 3.x.x gives every audio provider the same rules for stopping a sound,
unloading it and changing its :attr:`~kivy.core.audio_output.Sound.source`. In
Kivy 2.x.x each provider behaved differently.

**Behavior Changes**

The rules, for every provider:

- :meth:`~kivy.core.audio_output.Sound.play` on a playing or paused sound
  restarts it from the beginning: ``on_stop``, then ``on_play``. Use
  :meth:`~kivy.core.audio_output.Sound.resume` to continue a paused sound.
- :meth:`~kivy.core.audio_output.Sound.stop` on a stopped sound does nothing
  and dispatches nothing.
- :meth:`~kivy.core.audio_output.Sound.unload`, and setting
  :attr:`~kivy.core.audio_output.Sound.source`, stop a playing or paused sound
  with exactly one ``on_stop`` and leave ``state`` at ``'stop'``. On a stopped
  sound they dispatch nothing.
- After :meth:`~kivy.core.audio_output.Sound.unload`, no event arrives for the
  old source, and the provider releases its native player at once rather than
  when the sound is garbage collected.

What changes, depending on the provider a Kivy 2.3.1 app used:

- SDL2 (most 2.x apps, and all iOS and Android apps without ffpyplayer): no
  change. SDL2's ``stop()`` already did nothing on a stopped sound, and its
  ``play()`` stopped first.
- GStreamer (``gstplayer``): ``unload()`` and ``source`` changes on a playing
  sound now dispatch ``on_stop`` and set ``state`` to ``'stop'``; 2.3.1 did
  neither. ``stop()`` on a stopped sound no longer dispatches ``on_stop``.
- AVFoundation (``avplayer``): ``unload()`` and ``source`` changes no longer
  dispatch ``on_stop`` when the sound was already stopped.
- ffpyplayer: ``unload()`` now dispatches ``on_stop`` when the sound was
  playing (2.3.1 set ``state`` without an event) and closes the player.
  ``play()`` on a playing sound restarts it, instead of only dispatching
  ``on_play``.

**Migration Impact**

Apps that relied on ``on_stop`` from ``unload()`` or from a ``source`` change
on a stopped sound, or that reset their UI on ``on_stop`` when swapping
sources, should check ``state`` or bind ``on_eos`` instead.

*New audio provider on Windows: Media Foundation*

Kivy 3.x.x adds a ``mediafoundation`` audio provider, built on Windows' own
Media Foundation framework. In Kivy 2.x.x, m4a and aac files played on Windows
only with GStreamer (``kivy_deps.gstreamer``) or ffpyplayer installed.

**Behavior Changes**

- m4a and aac play on Windows without GStreamer, with a plain
  ``pip install kivy``. So do wma files and the audio of mp4, 3gp and 3g2
  files.
- ``sdl3`` still plays the formats it supports. ``mediafoundation`` is tried
  after it and before ``gstplayer`` and ffpyplayer.
- :attr:`~kivy.core.audio_output.Sound.pitch` changes the speed and keeps the
  pitch, except for flac files. Changing it while a sound plays pauses the
  sound for about 60 ms.
- With :attr:`~kivy.core.audio_output.Sound.loop` on, compressed files pause
  briefly at each restart (about 45 ms for AAC, 32 ms for mp3); wav and flac
  loop without a gap.
- Windows "N" and "KN" editions ship without Media Foundation unless the
  Media Feature Pack is installed. There, Kivy skips this provider.

**Migration Impact**

Most apps need no changes. Apps that installed GStreamer or ffpyplayer only to
play m4a or aac files on Windows can remove them. To keep using the previous
provider, pass ``audio_output_provider='gstplayer'`` to
:meth:`~kivy.core.audio_output.SoundLoader.load`, or select it before
importing Kivy:

.. code-block:: python

    import os

    os.environ['KIVY_AUDIO_OUTPUT'] = 'gstplayer'  # or 'ffpyplayer'
    import kivy

*Looping, pause and errors with the gstplayer audio provider*

**Behavior Changes**

- Looping sounds (``loop = True``) wrap inside GStreamer, with no gap for
  WAV, Ogg (Vorbis and Opus) and FLAC files. MP3 and AAC (``.m4a``,
  ``.aac``) files replay their encoder delay and padding at each wrap,
  about 30 ms of silence for MP3 and 45 ms for AAC. In Kivy 2.x.x, the
  provider restarted the sound after it ended, which left a gap. As with
  ``sdl3``, ``on_play`` is dispatched once, and ``on_stop`` only when the
  sound is stopped or ``loop`` is turned off and the sound reaches its end.
- :attr:`~kivy.core.audio_output.Sound.pitch` works, and changes the speed
  and the pitch together.
- Loading a file GStreamer can't open or decode fails while loading, so
  :meth:`~kivy.core.audio_output.SoundLoader.load` tries the next provider.
  In Kivy 2.x.x the sound loaded, and the error was only logged once it
  played.
- :meth:`~kivy.core.audio_output.Sound.seek` is ignored on a stopped sound.

**Migration Impact**

Code that counted ``on_stop`` or ``on_play`` events to track loop passes
needs another approach. Apps that loop MP3 or AAC files and need seamless
loops should use WAV, Ogg or FLAC files.

*Pause, looping and errors with the android audio provider*

**Behavior Changes**

- :meth:`~kivy.core.audio_output.Sound.stop` dispatches ``on_stop`` and sets
  ``state`` to ``'stop'``, and the end of a sound dispatches ``on_eos`` then
  ``on_stop`` on Kivy's thread. In Kivy 2.x.x, ``stop()`` dispatched nothing
  and left ``state`` at ``'play'``, and the end dispatched ``on_stop`` from
  Android's main thread.
- :meth:`~kivy.core.audio_output.Sound.play` starts the sound from the
  beginning; in Kivy 2.x.x it continued from the current position.
  :meth:`~kivy.core.audio_output.Sound.pause` and
  :meth:`~kivy.core.audio_output.Sound.resume` work.
- Looping sounds (``loop = True``) use a second ``MediaPlayer`` that follows
  the first, with no gap for WAV, FLAC, MP3, Ogg and ``.m4a`` files, about
  3 ms for Opus and 40 ms for raw ``.aac``. In Kivy 2.x.x,
  ``MediaPlayer.setLooping()`` left 0.2 to 0.3 s of silence at each wrap on a
  Pixel 8a.
- :attr:`~kivy.core.audio_output.Sound.pitch` works on Android 6 and later,
  and changes the speed but keeps the pitch.
- Loading a file Android can't open, or whose duration it can't tell, raises
  :class:`~kivy.core.audio_output.SoundLoadError`, so
  :meth:`~kivy.core.audio_output.SoundLoader.load` returns ``None``. In Kivy
  2.x.x the ``JavaException`` from ``MediaPlayer.prepare()`` reached the
  caller. Errors while a sound plays dispatch ``on_error``.

**Migration Impact**

Code that called ``play()`` to continue after ``stop()`` should use
``pause()`` and ``resume()``. Code that caught ``JavaException`` from
:meth:`~kivy.core.audio_output.SoundLoader.load` should check for ``None``.

*The avplayer audio provider on macOS and iOS uses rubicon-objc*

The ``avplayer`` provider plays sound with Apple's AVFoundation. It plays
the formats the ``sdl3`` provider can't, such as m4a, aac and caf. In
Kivy 3.x.x it uses `rubicon-objc <https://github.com/beeware/rubicon-objc>`_,
which is installed with Kivy on macOS and iOS, instead of pyobjus, which
wasn't.

**Behavior Changes**

- On macOS, m4a, aac, caf and aiff files play with a plain
  ``pip install kivy``. In Kivy 2.x.x they needed pyobjus, ffpyplayer or
  GStreamer. The ``sdl3`` provider still plays wav, mp3, flac and ogg.
- :attr:`~kivy.core.audio_output.Sound.loop` and
  :attr:`~kivy.core.audio_output.Sound.pitch` work. ``pitch`` changes the
  speed but keeps the pitch, and is limited to 0.5-2.
- :meth:`~kivy.core.audio_output.Sound.stop` rewinds to the start. In
  Kivy 2.x.x the next ``play()`` continued from where the sound stopped.
- If AVFoundation can't open a file (for example Ogg on iOS), the next
  provider is tried, as for every provider. If it opens the file but can't
  play it, ``on_error`` is dispatched.
- :meth:`~kivy.core.audio_output.Sound.pause` and
  :meth:`~kivy.core.audio_output.Sound.resume` work, and ``on_eos`` is
  dispatched at the end.
- ``play()``, ``pause()`` and the other playback calls return at once;
  AVFoundation carries them out on a background thread a few tens of
  milliseconds later. :attr:`~kivy.core.audio_output.Sound.state` changes
  at once.
- ``SoundLoader.load()`` opens ``http://`` and ``https://`` URLs, progressive
  files and HLS playlists, through AVFoundation's AVPlayer. It returns at
  once: :attr:`~kivy.core.audio_output.Sound.length` is 0 until the stream's
  duration is known, and a stream that can't be opened, or that drops while
  playing, dispatches ``on_error`` with the reason. On macOS, App Transport
  Security refuses plain ``http://`` to a named host; use ``https://``.

**Migration Impact**

Most apps need no changes. Apps that relied on ``play()`` resuming after
``stop()`` should save :meth:`~kivy.core.audio_output.Sound.get_pos` before
stopping and :meth:`~kivy.core.audio_output.Sound.seek` back to it after
``play()``.

*Network audio streams on Windows play through Media Foundation*

In Kivy 2.x.x an ``http`` or ``https`` URL played on Windows only with
GStreamer or ffpyplayer installed, and
:meth:`~kivy.core.audio_output.SoundLoader.load` waited for it to open.

**Behavior Changes**

- ``http`` and ``https`` URLs play through ``mediafoundation`` with a plain
  ``pip install kivy``: audio files on a web server and internet radio.
- :meth:`~kivy.core.audio_output.SoundLoader.load` returns at once. A URL
  that can't be opened dispatches ``on_error`` instead of making ``load()``
  return ``None``.
- HLS (``.m3u8``) and DASH (``.mpd``) streams don't play through
  ``mediafoundation``; ``on_error`` says so.

**Migration Impact**

Apps that check ``SoundLoader.load()`` for ``None`` to detect a bad URL
should bind ``on_error``. Apps that play HLS or DASH on Windows install
GStreamer and pass ``audio_output_provider='gstplayer'``.

*Network audio streams with the gstplayer audio provider*

In Kivy 2.x.x a URL played only if its file name had an audio extension,
and a stream that failed was only logged.

**Behavior Changes**

- ``gstplayer`` opens any ``http``, ``https``, ``rtsp`` or ``rtspt`` URL,
  whatever its extension, including HLS (``.m3u8``) and DASH (``.mpd``)
  streams.
- A URL that can't be opened, a live stream that fails or that the server
  closes, and 30 s of playing without progress dispatch ``on_error``.
- A live stream (internet radio, live HLS, RTSP) has
  :attr:`~kivy.core.audio_output.Sound.length` 0 and ignores
  :meth:`~kivy.core.audio_output.Sound.seek`. After a stop,
  :meth:`~kivy.core.audio_output.Sound.play` joins the stream where it is
  now.

**Migration Impact**

Apps that watched the log or ``on_stop`` to detect a failed stream should
bind ``on_error``.

*Network audio streams on Android play through Media3*

**Behavior Changes**

- The ``android`` audio provider plays ``http://`` and ``https://`` sources
  through androidx.media3 ExoPlayer, when the app includes it. In Kivy 2.x.x
  it passed them to ``MediaPlayer``, whose ``prepare()`` blocked Kivy's thread
  until the stream opened.
- :meth:`~kivy.core.audio_output.SoundLoader.load` returns at once for a
  stream; :attr:`~kivy.core.audio_output.Sound.length` is 0 until the
  stream's duration is known, and a stream that can't be opened dispatches
  ``on_error``. HLS and DASH play with Media3's ``-hls`` and ``-dash``
  modules.
- Without Media3, :meth:`~kivy.core.audio_output.SoundLoader.load` returns
  ``None`` for these URLs.

**Migration Impact**

Apps that play audio streams on Android add Media3 to the build, as for video:
see :ref:`packaging_android_audio`. Code that waited for ``load()`` to report
a bad URL should bind ``on_error``.
