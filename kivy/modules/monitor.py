'''
Monitor module
==============

The Monitor module is a toolbar that shows the activity of your current
application :

* FPS
* Graph of input events

Usage
-----

For normal module usage, please see the :mod:`~kivy.modules` documentation.

'''

__all__ = ('start', 'stop')

from kivy.uix.label import Label
from kivy.graphics import Rectangle, Color
from kivy.metrics import dp
from kivy.clock import Clock
from functools import partial

_statsinput = 0
_maxinput = -1


def update_fps(ctx, *largs):
    ctx.label.text = 'FPS: %f' % Clock.get_fps()
    ctx.rectangle.texture = ctx.label.texture
    ctx.rectangle.size = ctx.label.texture_size


def update_stats(win, ctx, *largs):
    global _statsinput
    ctx.stats = ctx.stats[1:] + [_statsinput]
    _statsinput = 0
    m = max(1., _maxinput)
    for i, x in enumerate(ctx.stats):
        ctx.statsr[i].size = (dp(4), ctx.stats[i] / m * dp(20))
        ctx.statsr[i].pos = (
            win.width - dp(64 * 4) + i * dp(4), win.height - dp(25))


def _update_monitor_canvas(win, ctx, *largs):
    with win.canvas.after:
        ctx.overlay.pos = (0, win.height - dp(25))
        ctx.overlay.size = (win.width, dp(25))
        ctx.rectangle.pos = (dp(5), win.height - dp(20))


class StatsInput(object):
    def process(self, events):
        global _statsinput, _maxinput
        _statsinput += len(events)
        if _statsinput > _maxinput:
            _maxinput = float(_statsinput)
        return events


def start(win, ctx):
    # late import to avoid breaking module loading
    from kivy.base import EventLoop
    from kivy.input.postproc import kivy_postproc_modules
    stats_input = StatsInput()
    ctx.stats_input = stats_input
    kivy_postproc_modules['fps'] = stats_input
    # runTouchApp copies the registry into the event loop once, so a module
    # started while the loop is already running has to register itself too
    EventLoop.add_postproc_module(stats_input)
    ctx.label = Label(text='FPS: 0.0')
    ctx.inputstats = 0
    ctx.stats = []
    ctx.statsr = []
    # keep every instruction added to the canvas, so stop() can take them back
    ctx.instructions = []
    with win.canvas.after:
        ctx.instructions.append(Color(1, 0, 0, .5))
        ctx.overlay = Rectangle(pos=(0, win.height - dp(25)),
                                size=(win.width, dp(25)))
        ctx.instructions.append(ctx.overlay)
        ctx.instructions.append(Color(1, 1, 1))
        ctx.rectangle = Rectangle(pos=(dp(5), win.height - dp(20)))
        ctx.instructions.append(ctx.rectangle)
        ctx.instructions.append(Color(1, 1, 1, .5))
        for i in range(64):
            ctx.stats.append(0)
            statsr = Rectangle(
                pos=(win.width - dp(64 * 4) + i * dp(4), win.height - dp(25)),
                size=(dp(4), 0))
            ctx.statsr.append(statsr)
            ctx.instructions.append(statsr)
    ctx.size_handler = partial(_update_monitor_canvas, win, ctx)
    win.bind(size=ctx.size_handler)
    ctx.fps_event = Clock.schedule_interval(partial(update_fps, ctx), .5)
    ctx.stats_event = Clock.schedule_interval(
        partial(update_stats, win, ctx), 1 / 60.)


def stop(win, ctx):
    global _statsinput, _maxinput
    if hasattr(ctx, 'size_handler'):
        win.unbind(size=ctx.size_handler)
        del ctx.size_handler
    for event in ('fps_event', 'stats_event'):
        if hasattr(ctx, event):
            Clock.unschedule(getattr(ctx, event))
            delattr(ctx, event)
    after = win.canvas.after
    for instruction in getattr(ctx, 'instructions', []):
        # the application may have cleared the canvas already, and removing an
        # instruction that is not there raises ValueError
        if instruction in after.children:
            after.remove(instruction)
    ctx.instructions = []
    # late import to avoid breaking module loading
    from kivy.base import EventLoop
    from kivy.input.postproc import kivy_postproc_modules
    stats_input = kivy_postproc_modules.pop('fps', None)
    if stats_input is not None:
        # the event loop holds its own reference to the module
        EventLoop.remove_postproc_module(stats_input)
    if hasattr(ctx, 'stats_input'):
        del ctx.stats_input
    # the counters are module globals; a restart would otherwise start from
    # the highest value the previous run reached
    _statsinput = 0
    _maxinput = -1
    if hasattr(ctx, 'label'):
        del ctx.label
