'''
Animation
=========

:class:`Animation` and :class:`AnimationTransition` are used to animate
:class:`~kivy.uix.widget.Widget` properties. You must specify at least a
property name and target value. To use an Animation, follow these steps:

    * Setup an Animation object
    * Use the Animation object on a Widget

Simple animation
----------------

To animate a Widget's x or y position, simply specify the target x/y values
where you want the widget positioned at the end of the animation::

    anim = Animation(x=100, y=100)
    anim.start(widget)

The animation will last for 1 second unless :attr:`duration` is specified.
When anim.start() is called, the Widget will move smoothly from the current
x/y position to (100, 100).

Multiple properties and transitions
-----------------------------------

You can animate multiple properties and use built-in or custom transition
functions using :attr:`transition` (or the `t=` shortcut). For example,
to animate the position and size using the 'in_quad' transition::

    anim = Animation(x=50, size=(80, 80), t='in_quad')
    anim.start(widget)

Note that the `t=` parameter can be the string name of a method in the
:class:`AnimationTransition` class or your own animation function.

Sequential animation
--------------------

To join animations sequentially, use the '+' operator. The following example
will animate to x=50 over 1 second, then animate the size to (80, 80) over the
next two seconds::

    anim = Animation(x=50) + Animation(size=(80, 80), duration=2.)
    anim.start(widget)

Parallel animation
------------------

To join animations in parallel, use the '&' operator. The following example
will animate the position to (80, 10) over 1 second, whilst in parallel
animating the size to (800, 800)::

    anim = Animation(pos=(80, 10))
    anim &= Animation(size=(800, 800), duration=2.)
    anim.start(widget)

Keep in mind that creating overlapping animations on the same property may have
unexpected results. If you want to apply multiple animations to the same
property, you should either schedule them sequentially (via the '+' operator or
using the *on_complete* callback) or cancel previous animations using the
:attr:`~Animation.cancel_all` method.

Repeating animation
-------------------

.. versionadded:: 1.8.0

.. note::
    This is currently only implemented for 'Sequence' animations.

To set an animation to repeat, simply set the :attr:`Sequence.repeat`
property to `True`::

    anim = Animation(...) + Animation(...)
    anim.repeat = True
    anim.start(widget)

For flow control of animations such as stopping and cancelling, use the methods
already in place in the animation module.

Removing a property from a running animation
--------------------------------------------

:meth:`Animation.stop_property` and :meth:`Animation.cancel_property`, as well
as :meth:`Animation.stop_all` and :meth:`Animation.cancel_all` with property
names, take a property out of the current run of an animation for one widget.
The property is not animated again in that run, including in the later steps and
repeats of a sequence. Everything else carries on::

    anim = Animation(x=100) + Animation(y=100)
    anim.start(widget)

    # and later, during the first step: x stays where it is, y is animated next
    anim.cancel_property(widget, 'x')

A step of a sequence that is left with nothing to animate ends at once, and a
side of a parallel animation left with nothing to animate counts as finished.
If no properties are left to animate, the whole animation ends. Only then do
the two methods differ: `stop_property` triggers the `on_complete` event,
`cancel_property` does not.

.. versionchanged:: 3.0.0
    A removed property stays removed for the rest of the run, and
    `cancel_property` no longer ends a sequence that has other properties left
    to animate. Use :meth:`Animation.cancel` to end the whole animation.
'''

__all__ = ('Animation', 'AnimationTransition')

from math import sqrt, cos, sin, pi, isclose
from collections import ChainMap
from kivy.event import EventDispatcher
from kivy.clock import Clock
from kivy.weakproxy import WeakProxy


class Animation(EventDispatcher):
    '''Create an animation definition that can be used to animate a Widget.

    :Parameters:
        `duration` or `d`: float, defaults to 1.
            Duration of the animation, in seconds.
        `transition` or `t`: str or func
            Transition function for animate properties. It can be the name of a
            method from :class:`AnimationTransition`.
        `step` or `s`: float
            Step in seconds of the animation. Defaults to 0, which means
            the animation is updated for every frame.

            To update the animation less often, set the step value to a float.
            For example, if you want to animate at 30 FPS, use s=1/30.

    :Events:
        `on_start`: animation, widget
            Fired when the animation is started on a widget.
        `on_complete`: animation, widget
            Fired when the animation is completed or stopped on a widget.
        `on_progress`: animation, widget, progression
            Fired when the progression of the animation is changing.

    .. versionchanged:: 1.4.0
        Added s/step parameter.

    .. versionchanged:: 1.10.0
        The default value of the step parameter was changed from 1/60. to 0.
    '''

    _update_ev = None

    _instances = set()

    __events__ = ('on_start', 'on_progress', 'on_complete')

    def __init__(self, **kw):
        super().__init__()
        # Initialize
        self._clock_installed = False
        self._duration = kw.pop('d', kw.pop('duration', 1.))
        self._transition = kw.pop('t', kw.pop('transition', 'linear'))
        self._step = kw.pop('s', kw.pop('step', 0))
        if isinstance(self._transition, str):
            self._transition = getattr(AnimationTransition, self._transition)
        self._animated_properties = kw
        self._widgets = {}
        # {widget uid: properties}, set by a compound animation right before
        # it starts this animation, see CompoundAnimation._start_child
        self._removed_by_parent = {}

    @property
    def duration(self):
        '''Return the duration of the animation.
        '''
        return self._duration

    @property
    def transition(self):
        '''Return the transition of the animation.
        '''
        return self._transition

    @property
    def animated_properties(self):
        '''Return the properties used to animate.
        '''
        return self._animated_properties

    @staticmethod
    def stop_all(widget, *largs):
        '''Stop all animations that concern a specific widget / list of
        properties.

        Example::

            anim = Animation(x=50)
            anim.start(widget)

            # and later
            Animation.stop_all(widget, 'x')

        .. versionchanged:: 3.0.0
            If ``largs`` is given, the properties are not animated again in
            the later steps of a sequence. See :meth:`stop_property`.
        '''
        # an on_complete handler may start animations again, leave those alone
        uid = widget.uid
        running = [(animation, animation._widgets[uid])
                   for animation in Animation._instances_parents_first()
                   if uid in animation._widgets]
        for animation, entry in running:
            if not largs:
                if animation._widgets.get(uid) is entry:
                    animation.stop(widget)
                continue
            for x in largs:
                if animation._widgets.get(uid) is entry:
                    animation.stop_property(widget, x)

    @staticmethod
    def cancel_all(widget, *largs):
        '''Cancel all animations that concern a specific widget / list of
        properties. See :attr:`cancel`.

        Example::

            anim = Animation(x=50)
            anim.start(widget)

            # and later
            Animation.cancel_all(widget, 'x')

        .. versionadded:: 1.4.0

        .. versionchanged:: 2.1.0
            If the parameter ``widget`` is None, all animated widgets will be
            the target and cancelled. If ``largs`` is also given, animation of
            these properties will be canceled for all animated widgets.

        .. versionchanged:: 3.0.0
            If ``largs`` is given, the properties are not animated again in
            the later steps of a sequence, and a sequence with other
            properties left to animate continues. See :meth:`cancel_property`.
        '''
        if widget is None:
            if largs:
                # a compound animation doesn't store its widgets, but the
                # animation it is currently running does
                widgets = {
                    uid: info['widget']
                    for animation in Animation._instances
                    if not isinstance(animation, CompoundAnimation)
                    for uid, info in animation._widgets.items()}
                for widget in widgets.values():
                    Animation.cancel_all(widget, *largs)
            else:
                for animation in Animation._instances:
                    animation._widgets.clear()
                    animation._clock_uninstall()
                Animation._instances.clear()
            return
        if len(largs):
            for animation in Animation._instances_parents_first():
                for x in largs:
                    animation.cancel_property(widget, x)
        else:
            for animation in set(Animation._instances):
                animation.cancel(widget)

    def start(self, widget):
        '''Start the animation on a widget.
        '''
        removed = self._removed_by_parent.pop(widget.uid, None)
        self.stop(widget)
        self._initialize(widget, removed)
        self._register()
        self.dispatch('on_start', widget)

    def stop(self, widget):
        '''Stop the animation previously applied to a widget, triggering the
        `on_complete` event.'''
        props = self._widgets.pop(widget.uid, None)
        # clean up first, an on_complete handler may start us again
        self.cancel(widget)
        if props:
            self.dispatch('on_complete', widget)

    def cancel(self, widget):
        '''Cancel the animation previously applied to a widget. Same
        effect as :attr:`stop`, except the `on_complete` event will
        *not* be triggered!

        .. versionadded:: 1.4.0
        '''
        self._widgets.pop(widget.uid, None)
        self._clock_uninstall()
        if not self._widgets:
            self._unregister()

    def stop_property(self, widget, prop):
        '''Even if an animation is running, remove a property. It will not be
        animated further. If it was the only/last property being animated,
        the animation will be stopped (see :attr:`stop`).

        .. versionchanged:: 3.0.0
            The property is not animated again in the later steps and repeats
            of a sequence. Removing a property that is not being animated has
            no effect, previously it stopped an animation without properties.
        '''
        self._remove_property(widget, prop, cancel=False)

    def cancel_property(self, widget, prop):
        '''Even if an animation is running, remove a property. It will not be
        animated further. If it was the only/last property being animated,
        the animation will be canceled (see :attr:`cancel`)

        .. versionadded:: 1.4.0

        .. versionchanged:: 3.0.0
            The property is not animated again in the later steps and repeats
            of a sequence, and a sequence with other properties left to
            animate continues, previously it was canceled. Removing a property
            that is not being animated has no effect, previously it canceled
            an animation without properties.
        '''
        self._remove_property(widget, prop, cancel=True)

    def have_properties_to_animate(self, widget):
        '''Return True if a widget still has properties to animate.

        .. versionadded:: 1.8.0
        '''
        props = self._widgets.get(widget.uid, None)
        if props and props['properties']:
            return True

    #
    # Private
    #
    def _register(self):
        Animation._instances.add(self)

    def _unregister(self):
        Animation._instances.discard(self)

    @staticmethod
    def _instances_parents_first():
        # A compound animation has to handle the removal of a property before
        # the animations it is running do, it decides how to carry on.
        return sorted(
            Animation._instances, key=lambda a: a._nesting(), reverse=True)

    def _nesting(self):
        # levels of animations below this one
        return 0

    def _properties_left(self, widget):
        # the properties that are still to be animated in the current run
        run = self._widgets.get(widget.uid)
        return set(run['properties']) if run else set()

    def _is_emptied_by(self, removed):
        # True if there are properties to animate, but all of them are removed.
        # This is never the case for a delay, which has no properties.
        props = set(self.animated_properties)
        return bool(props) and props <= removed

    def _remove_property(self, widget, prop, cancel):
        # Return True if the animation was canceled, which nobody is told
        # about, unlike when it is stopped.
        left = self._properties_left(widget)
        if prop not in left:
            return False
        if len(left) > 1:
            self._drop_property(widget, prop, cancel)
            return False
        # no more properties to animate, end the animation
        if cancel:
            self.cancel(widget)
        else:
            self.stop(widget)
        return cancel

    def _drop_property(self, widget, prop, cancel):
        # remove a property from a run that continues without it
        del self._widgets[widget.uid]['properties'][prop]

    def _initialize(self, widget, removed=None):
        d = self._widgets[widget.uid] = {
            'widget': widget,
            'properties': {},
            'time': None,
            # the first update advances by at most one regular frame, so a
            # slow frame right after start() doesn't skip into the animation;
            # 1 / 60 covers start() being called in an unusually short frame
            'first_step': max(self._step, Clock.frametime, 1 / 60.)}

        # get current values
        p = d['properties']
        for key, value in self._animated_properties.items():
            if removed and key in removed:
                continue
            original_value = getattr(widget, key)
            if isinstance(original_value, (tuple, list)):
                original_value = original_value[:]
            elif isinstance(original_value, dict):
                original_value = original_value.copy()
            p[key] = (original_value, value)

        # install clock
        self._clock_install()

    def _clock_install(self):
        if self._clock_installed:
            return
        self._update_ev = Clock.schedule_interval(self._update, self._step)
        self._clock_installed = True

    def _clock_uninstall(self):
        if self._widgets or not self._clock_installed:
            return
        self._clock_installed = False
        if self._update_ev is not None:
            self._update_ev.cancel()
            self._update_ev = None

    def _update(self, dt):
        widgets = self._widgets
        transition = self._transition
        calculate = self._calculate
        for uid in list(widgets.keys()):
            anim = widgets.get(uid)
            if anim is None:
                # canceled by a handler of one of the widgets before this one
                continue
            widget = anim['widget']

            if isinstance(widget, WeakProxy):
                try:
                    widget.__ref__()
                except ReferenceError:
                    # empty proxy, widget is gone. ref: #2458
                    self._widgets.pop(uid, None)
                    self._clock_uninstall()
                    if not self._widgets:
                        self._unregister()
                    continue

            if anim['time'] is None:
                anim['time'] = min(dt, anim['first_step'])
            else:
                anim['time'] += dt

            # calculate progression
            if self._duration:
                progress = min(1., anim['time'] / self._duration)
            else:
                progress = 1
            t = transition(progress)

            # apply progression on widget. Setting a property can call a handler
            # that removes the properties after it, or ends this run.
            properties = anim['properties']
            for key, (a, b) in tuple(properties.items()):
                if key in properties:
                    setattr(widget, key, calculate(a, b, t))
                # the last frame is always finished, so the end values are set
                if progress < 1. and widgets.get(uid) is not anim:
                    break
            else:
                self.dispatch('on_progress', widget, progress)

                # time to stop ? on_progress may have stopped or restarted us
                if progress >= 1. and widgets.get(uid) is anim:
                    self.stop(widget)

    def _calculate(self, a, b, t):
        _calculate = self._calculate
        if isinstance(a, (list, tuple)):
            if isinstance(a, list):
                tp = list
            else:
                tp = tuple
            return tp([_calculate(a[x], b[x], t) for x in range(len(a))])
        elif isinstance(a, dict):
            d = {}
            for x in a.keys():
                if x not in b:
                    # User requested to animate only part of the dict.
                    # Copy the rest
                    d[x] = a[x]
                else:
                    d[x] = _calculate(a[x], b[x], t)
            return d
        else:
            value = (a * (1. - t)) + (b * t)
            # Rounding can put the sum slightly past a or b, and a property
            # that is bounded there refuses it. Only transitions such as
            # out_back, where t is not between 0 and 1, go past a or b.
            if isinstance(value, float) and (
                    0 <= t <= 1 or isclose(a, b, abs_tol=1e-9)):
                if value < a and value < b:
                    value = float(min(a, b))
                elif value > a and value > b:
                    value = float(max(a, b))
            return value

    #
    # Default handlers
    #
    def on_start(self, widget):
        pass

    def on_progress(self, widget, progress):
        pass

    def on_complete(self, widget):
        pass

    def __add__(self, animation):
        return Sequence(self, animation)

    def __and__(self, animation):
        return Parallel(self, animation)


class CompoundAnimation(Animation):

    # In a compound animation, _widgets stores the state of the run of each
    # widget. 'removed' has the properties removed from that run. They can't
    # be deleted from the animation, it can be started again or be running on
    # another widget.

    def cancel(self, widget):
        self.anim1.cancel(widget)
        self.anim2.cancel(widget)
        super().cancel(widget)

    def have_properties_to_animate(self, widget):
        return bool(self._properties_left(widget))

    def _nesting(self):
        return 1 + max(self.anim1._nesting(), self.anim2._nesting())

    def _new_run(self, widget, removed, **state):
        self._widgets[widget.uid] = {
            'removed': set(removed or ()),
            **state}

    def _start_child(self, child, widget):
        # start() of the child takes the removed properties from there
        child._removed_by_parent[widget.uid] = set(
            self._widgets[widget.uid]['removed'])
        child.start(widget)

    @property
    def animated_properties(self):
        return ChainMap({},
                        self.anim2.animated_properties,
                        self.anim1.animated_properties)

    @property
    def transition(self):
        # This property is impossible to implement
        raise AttributeError(
            "Can't lookup transition attribute of a CompoundAnimation")


class Sequence(CompoundAnimation):

    def __init__(self, anim1, anim2):
        super().__init__()

        #: Repeat the sequence. See 'Repeating animation' in the header
        #: documentation.
        self.repeat = False

        self.anim1 = anim1
        self.anim2 = anim2

        self.anim1.bind(on_complete=self.on_anim1_complete,
                        on_progress=self.on_anim1_progress)
        self.anim2.bind(on_complete=self.on_anim2_complete,
                        on_progress=self.on_anim2_progress)

    @property
    def duration(self):
        return self.anim1.duration + self.anim2.duration

    def stop(self, widget):
        props = self._widgets.pop(widget.uid, None)
        self.anim1.stop(widget)
        self.anim2.stop(widget)
        super().cancel(widget)
        if props:
            self.dispatch('on_complete', widget)

    def start(self, widget):
        removed = self._removed_by_parent.pop(widget.uid, None)
        self.stop(widget)
        # an on_complete handler may have started us again
        self.cancel(widget)
        # step is 1 or 2, or 0 until the first one starts
        self._new_run(widget, removed, step=0)
        self._register()
        self.dispatch('on_start', widget)
        self._next_step(widget)

    def _next_step(self, widget):
        # start the next step that has something to do, or finish
        run = self._widgets.get(widget.uid)
        if run is None:
            return
        while True:
            if run['step'] == 2 and not self.repeat:
                self.cancel(widget)
                self.dispatch('on_complete', widget)
                return
            run['step'] = 2 if run['step'] == 1 else 1
            step = self.anim1 if run['step'] == 1 else self.anim2
            if not self._is_step_emptied_by(step, run['removed']):
                self._start_child(step, widget)
                return

    @staticmethod
    def _has_plain_steps(anim):
        # a + b + c is a sequence in a sequence. Unless the inner one repeats,
        # its steps are treated like the steps of the outer one, so that the
        # result doesn't depend on how the steps are grouped.
        return isinstance(anim, Sequence) and not anim.repeat

    def _is_step_emptied_by(self, step, removed):
        if self._has_plain_steps(step):
            return (step._is_step_emptied_by(step.anim1, removed) and
                    step._is_step_emptied_by(step.anim2, removed))
        return step._is_emptied_by(removed)

    def _current_step(self, widget):
        return (None, self.anim1, self.anim2)[
            self._widgets[widget.uid]['step']]

    def _properties_left(self, widget):
        run = self._widgets.get(widget.uid)
        if not run:
            return set()
        upcoming = set()
        if run['step'] == 0 or self.repeat:
            upcoming.update(self.anim1.animated_properties)
        if run['step'] < 2 or self.repeat:
            upcoming.update(self.anim2.animated_properties)
        left = upcoming - run['removed']
        step = self._current_step(widget)
        if step is not None:
            left |= step._properties_left(widget)
        return left

    def _is_finished_without(self, widget, prop):
        # True if removing the property ends the current step, and there is
        # nothing to do after it, not even a delay
        run = self._widgets[widget.uid]
        step = self._current_step(widget)
        if step is None or step._properties_left(widget) != {prop}:
            return False
        if (self._has_plain_steps(step) and
                not step._is_finished_without(widget, prop)):
            return False
        return run['step'] == 2 or self._is_step_emptied_by(
            self.anim2, run['removed'] | {prop})

    def _drop_property(self, widget, prop, cancel):
        self._widgets[widget.uid]['removed'].add(prop)
        step = self._current_step(widget)
        if step is None or prop not in step._properties_left(widget):
            return
        if (self._has_plain_steps(step) and
                not step._is_finished_without(widget, prop)):
            step._drop_property(widget, prop, cancel)
        elif step._remove_property(widget, prop, cancel):
            self._next_step(widget)

    def on_anim1_complete(self, instance, widget):
        if widget.uid not in self._widgets:
            return
        self._widgets[widget.uid]['step'] = 1
        self._next_step(widget)

    def on_anim1_progress(self, instance, widget, progress):
        self.dispatch('on_progress', widget, progress / 2.)

    def on_anim2_complete(self, instance, widget):
        '''Repeating logic used with boolean variable "repeat".

        .. versionadded:: 1.7.1
        '''
        if widget.uid not in self._widgets:
            return
        self._widgets[widget.uid]['step'] = 2
        self._next_step(widget)

    def on_anim2_progress(self, instance, widget, progress):
        self.dispatch('on_progress', widget, .5 + progress / 2.)


class Parallel(CompoundAnimation):

    def __init__(self, anim1, anim2):
        super().__init__()
        self.anim1 = anim1
        self.anim2 = anim2

        self.anim1.bind(on_complete=self.on_anim_complete)
        self.anim2.bind(on_complete=self.on_anim_complete)

    @property
    def duration(self):
        return max(self.anim1.duration, self.anim2.duration)

    def stop(self, widget):
        props = self._widgets.pop(widget.uid, None)
        self.anim1.stop(widget)
        self.anim2.stop(widget)
        super().cancel(widget)
        if props:
            self.dispatch('on_complete', widget)

    def start(self, widget):
        removed = self._removed_by_parent.pop(widget.uid, None)
        self.stop(widget)
        # an on_complete handler may have started us again
        self.cancel(widget)
        # waiting has the sides that are not started yet
        self._new_run(
            widget, removed, complete=0, waiting=[self.anim1, self.anim2])
        self._register()
        run = self._widgets[widget.uid]
        while run['waiting']:
            side = run['waiting'].pop(0)
            if side._is_emptied_by(run['removed']):
                self.on_anim_complete(side, widget)
            else:
                self._start_child(side, widget)
            if self._widgets.get(widget.uid) is not run:
                # ended by a callback
                return
        self.dispatch('on_start', widget)

    def _properties_left(self, widget):
        run = self._widgets.get(widget.uid)
        if not run:
            return set()
        left = set()
        for side in run['waiting']:
            left.update(side.animated_properties)
        left -= run['removed']
        return left.union(
            self.anim1._properties_left(widget),
            self.anim2._properties_left(widget))

    def _drop_property(self, widget, prop, cancel):
        run = self._widgets[widget.uid]
        run['removed'].add(prop)
        for side in (self.anim1, self.anim2):
            if side._remove_property(widget, prop, cancel):
                self.on_anim_complete(side, widget)
            if self._widgets.get(widget.uid) is not run:
                # ended by a callback
                return

    def on_anim_complete(self, instance, widget):
        if widget.uid not in self._widgets:
            return
        self._widgets[widget.uid]['complete'] += 1
        if self._widgets[widget.uid]['complete'] == 2:
            self.stop(widget)


class AnimationTransition:
    '''Collection of animation functions to be used with the Animation object.
    Easing Functions ported to Kivy from the Clutter Project
    https://developer.gnome.org/clutter/stable/ClutterAlpha.html

    The `progress` parameter in each animation function is in the range 0-1.
    '''

    @staticmethod
    def linear(progress):
        '''.. image:: images/anim_linear.png'''
        return progress

    @staticmethod
    def in_quad(progress):
        '''.. image:: images/anim_in_quad.png
        '''
        return progress * progress

    @staticmethod
    def out_quad(progress):
        '''.. image:: images/anim_out_quad.png
        '''
        return -1.0 * progress * (progress - 2.0)

    @staticmethod
    def in_out_quad(progress):
        '''.. image:: images/anim_in_out_quad.png
        '''
        p = progress * 2
        if p < 1:
            return 0.5 * p * p
        p -= 1.0
        return -0.5 * (p * (p - 2.0) - 1.0)

    @staticmethod
    def in_cubic(progress):
        '''.. image:: images/anim_in_cubic.png
        '''
        return progress * progress * progress

    @staticmethod
    def out_cubic(progress):
        '''.. image:: images/anim_out_cubic.png
        '''
        p = progress - 1.0
        return p * p * p + 1.0

    @staticmethod
    def in_out_cubic(progress):
        '''.. image:: images/anim_in_out_cubic.png
        '''
        p = progress * 2
        if p < 1:
            return 0.5 * p * p * p
        p -= 2
        return 0.5 * (p * p * p + 2.0)

    @staticmethod
    def in_quart(progress):
        '''.. image:: images/anim_in_quart.png
        '''
        return progress * progress * progress * progress

    @staticmethod
    def out_quart(progress):
        '''.. image:: images/anim_out_quart.png
        '''
        p = progress - 1.0
        return -1.0 * (p * p * p * p - 1.0)

    @staticmethod
    def in_out_quart(progress):
        '''.. image:: images/anim_in_out_quart.png
        '''
        p = progress * 2
        if p < 1:
            return 0.5 * p * p * p * p
        p -= 2
        return -0.5 * (p * p * p * p - 2.0)

    @staticmethod
    def in_quint(progress):
        '''.. image:: images/anim_in_quint.png
        '''
        return progress * progress * progress * progress * progress

    @staticmethod
    def out_quint(progress):
        '''.. image:: images/anim_out_quint.png
        '''
        p = progress - 1.0
        return p * p * p * p * p + 1.0

    @staticmethod
    def in_out_quint(progress):
        '''.. image:: images/anim_in_out_quint.png
        '''
        p = progress * 2
        if p < 1:
            return 0.5 * p * p * p * p * p
        p -= 2.0
        return 0.5 * (p * p * p * p * p + 2.0)

    @staticmethod
    def in_sine(progress):
        '''.. image:: images/anim_in_sine.png
        '''
        return -1.0 * cos(progress * (pi / 2.0)) + 1.0

    @staticmethod
    def out_sine(progress):
        '''.. image:: images/anim_out_sine.png
        '''
        return sin(progress * (pi / 2.0))

    @staticmethod
    def in_out_sine(progress):
        '''.. image:: images/anim_in_out_sine.png
        '''
        return -0.5 * (cos(pi * progress) - 1.0)

    @staticmethod
    def in_expo(progress):
        '''.. image:: images/anim_in_expo.png
        '''
        if progress == 0:
            return 0.0
        return pow(2, 10 * (progress - 1.0))

    @staticmethod
    def out_expo(progress):
        '''.. image:: images/anim_out_expo.png
        '''
        if progress == 1.0:
            return 1.0
        return -pow(2, -10 * progress) + 1.0

    @staticmethod
    def in_out_expo(progress):
        '''.. image:: images/anim_in_out_expo.png
        '''
        if progress == 0:
            return 0.0
        if progress == 1.:
            return 1.0
        p = progress * 2
        if p < 1:
            return 0.5 * pow(2, 10 * (p - 1.0))
        p -= 1.0
        return 0.5 * (-pow(2, -10 * p) + 2.0)

    @staticmethod
    def in_circ(progress):
        '''.. image:: images/anim_in_circ.png
        '''
        return -1.0 * (sqrt(1.0 - progress * progress) - 1.0)

    @staticmethod
    def out_circ(progress):
        '''.. image:: images/anim_out_circ.png
        '''
        p = progress - 1.0
        return sqrt(1.0 - p * p)

    @staticmethod
    def in_out_circ(progress):
        '''.. image:: images/anim_in_out_circ.png
        '''
        p = progress * 2
        if p < 1:
            return -0.5 * (sqrt(1.0 - p * p) - 1.0)
        p -= 2.0
        return 0.5 * (sqrt(1.0 - p * p) + 1.0)

    @staticmethod
    def in_elastic(progress):
        '''.. image:: images/anim_in_elastic.png
        '''
        p = .3
        s = p / 4.0
        q = progress
        if q == 1:
            return 1.0
        q -= 1.0
        return -(pow(2, 10 * q) * sin((q - s) * (2 * pi) / p))

    @staticmethod
    def out_elastic(progress):
        '''.. image:: images/anim_out_elastic.png
        '''
        p = .3
        s = p / 4.0
        q = progress
        if q == 1:
            return 1.0
        return pow(2, -10 * q) * sin((q - s) * (2 * pi) / p) + 1.0

    @staticmethod
    def in_out_elastic(progress):
        '''.. image:: images/anim_in_out_elastic.png
        '''
        p = .3 * 1.5
        s = p / 4.0
        q = progress * 2
        if q == 2:
            return 1.0
        if q < 1:
            q -= 1.0
            return -.5 * (pow(2, 10 * q) * sin((q - s) * (2.0 * pi) / p))
        else:
            q -= 1.0
            return pow(2, -10 * q) * sin((q - s) * (2.0 * pi) / p) * .5 + 1.0

    @staticmethod
    def in_back(progress):
        '''.. image:: images/anim_in_back.png
        '''
        return progress * progress * ((1.70158 + 1.0) * progress - 1.70158)

    @staticmethod
    def out_back(progress):
        '''.. image:: images/anim_out_back.png
        '''
        p = progress - 1.0
        return p * p * ((1.70158 + 1) * p + 1.70158) + 1.0

    @staticmethod
    def in_out_back(progress):
        '''.. image:: images/anim_in_out_back.png
        '''
        p = progress * 2.
        s = 1.70158 * 1.525
        if p < 1:
            return 0.5 * (p * p * ((s + 1.0) * p - s))
        p -= 2.0
        return 0.5 * (p * p * ((s + 1.0) * p + s) + 2.0)

    @staticmethod
    def _out_bounce_internal(t, d):
        p = t / d
        if p < (1.0 / 2.75):
            return 7.5625 * p * p
        elif p < (2.0 / 2.75):
            p -= (1.5 / 2.75)
            return 7.5625 * p * p + .75
        elif p < (2.5 / 2.75):
            p -= (2.25 / 2.75)
            return 7.5625 * p * p + .9375
        else:
            p -= (2.625 / 2.75)
            return 7.5625 * p * p + .984375

    @staticmethod
    def _in_bounce_internal(t, d):
        return 1.0 - AnimationTransition._out_bounce_internal(d - t, d)

    @staticmethod
    def in_bounce(progress):
        '''.. image:: images/anim_in_bounce.png
        '''
        return AnimationTransition._in_bounce_internal(progress, 1.)

    @staticmethod
    def out_bounce(progress):
        '''.. image:: images/anim_out_bounce.png
        '''
        return AnimationTransition._out_bounce_internal(progress, 1.)

    @staticmethod
    def in_out_bounce(progress):
        '''.. image:: images/anim_in_out_bounce.png
        '''
        p = progress * 2.
        if p < 1.:
            return AnimationTransition._in_bounce_internal(p, 1.) * .5
        return AnimationTransition._out_bounce_internal(p - 1., 1.) * .5 + .5
