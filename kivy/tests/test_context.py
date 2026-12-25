def test_pop_restores_inherited_instances(monkeypatch):
    from types import SimpleNamespace
    from kivy import context

    monkeypatch.setattr(context, '_contexts', {})
    monkeypatch.setattr(context, '_default_context', context.Context())
    monkeypatch.setattr(context, '_context_stack', [])
    first = context.register_context('first', SimpleNamespace, value='base')
    second = context.register_context('second', SimpleNamespace, value='base')

    outer = context.Context()
    outer['first'] = SimpleNamespace(value='outer')
    middle = context.Context()
    inner = context.Context()
    inner['first'] = SimpleNamespace(value='inner')
    inner['second'] = SimpleNamespace(value='inner')

    outer.push()
    middle.push()
    inner.push()
    assert first.value == second.value == 'inner'
    inner.pop()
    assert context.get_current_context() is middle
    assert first.value == 'outer'
    assert second.value == 'base'
    middle.pop()
    outer.pop()
    assert first.value == 'base'
