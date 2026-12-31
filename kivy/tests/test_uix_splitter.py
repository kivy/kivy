def test_strip_cls_factory_name():
    from kivy.uix.button import Button
    from kivy.uix.splitter import Splitter
    from kivy.uix.widget import Widget

    splitter = Splitter(strip_cls='Button')
    splitter.add_widget(Widget())
    strip = splitter._strip
    assert type(strip) is Button
    assert strip in splitter.children

    splitter.sizable_from = 'bottom'
    assert splitter._strip is strip
    assert strip in splitter.children
