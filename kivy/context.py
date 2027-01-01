'''
Context
=======

.. versionadded:: 1.8.0

Kivy exposes shared objects such as :attr:`~kivy.clock.Clock` and
:attr:`~kivy.lang.builder.Builder` through proxies. A :class:`Context`
can temporarily replace the instances behind these proxies, even for
code that imported them before the context was pushed.

For example, a test can use a separate clock::

    from kivy.clock import Clock, ClockBase
    from kivy.context import Context

    context = Context()
    context['Clock'] = ClockBase()
    context.push()
    try:
        Clock.tick()
    finally:
        context.pop()

Contexts can be nested. Each push replaces only the names in that
context. Popping it restores the instances that were active before the
push. The context stack is shared across threads.
'''

__all__ = ('Context', 'ProxyContext', 'register_context',
           'get_current_context')

_contexts = {}
_default_context = None
_context_stack = []


class ProxyContext(object):
    '''Forward attribute access to the currently active instance.'''

    __slots__ = ['_obj']

    def __init__(self, obj):
        object.__init__(self)
        object.__setattr__(self, '_obj', obj)

    def __getattribute__(self, name):
        return getattr(object.__getattribute__(self, '_obj'), name)

    def __delattr__(self, name):
        delattr(object.__getattribute__(self, '_obj'), name)

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, '_obj'), name, value)

    def __bool__(self):
        return bool(object.__getattribute__(self, '_obj'))

    def __str__(self):
        return str(object.__getattribute__(self, '_obj'))

    def __repr__(self):
        return repr(object.__getattribute__(self, '_obj'))


class Context(dict):
    '''Map registered names to replacement instances.

    By default the mapping is empty. Pass `init=True` to create a fresh
    instance for every name registered so far.
    '''

    def __init__(self, init=False):
        dict.__init__(self)
        self.sandbox = None
        if not init:
            return

        for name, context in _contexts.items():
            self[name] = context['cls'](*context['args'], **context['kwargs'])

    def push(self):
        '''Activate this context, leaving unspecified names unchanged.'''
        # Save the active targets per push, since the same context can
        # be pushed more than once.
        previous = []
        _context_stack.append((self, previous))
        for name, instance in self.items():
            proxy = _contexts[name]['proxy']
            previous.append((proxy, object.__getattribute__(proxy, '_obj')))
            object.__setattr__(proxy, '_obj', instance)

    def pop(self):
        '''Remove the top context and restore the instances it replaced.

        .. versionchanged:: 3.0.0
            Restore inherited instances even when the immediately enclosing
            context does not define them.
        '''
        _, previous = _context_stack.pop()
        for proxy, instance in previous:
            object.__setattr__(proxy, '_obj', instance)


def register_context(name, cls, *args, **kwargs):
    '''Register a name and return a proxy to its active instance.

    Kivy calls `cls(*args, **kwargs)` to create the default instance and
    each fresh instance requested by `Context(init=True)`.
    '''
    instance = cls(*args, **kwargs)
    proxy = ProxyContext(instance)
    _contexts[name] = {
        'cls': cls,
        'args': args,
        'kwargs': kwargs,
        'proxy': proxy}
    _default_context[name] = instance
    return proxy


def get_current_context():
    '''Return the top context, or the default context if the stack is empty.

    The returned mapping contains only that context's own entries.
    '''
    if not _context_stack:
        return _default_context
    return _context_stack[-1][0]


_default_context = Context(init=False)
