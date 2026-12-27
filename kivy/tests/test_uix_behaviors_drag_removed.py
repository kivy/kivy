def test_draggable_removed_while_pressed(kivy_init, kivy_clock_advance):
    from kivy.core.window import Window
    from kivy.tests.common import UnitTestTouch, advance_frames
    from kivy.uix.behaviors.drag import DragBehavior
    from kivy.uix.widget import Widget

    class Draggable(DragBehavior, Widget):
        pass

    box = Draggable(size_hint=(None, None), size=(180, 150),
                    drag_rectangle=(0, 0, 180, 150), drag_timeout=100)
    Window.add_widget(box)
    try:
        advance_frames(2)
        touch = UnitTestTouch(90, 75)
        touch.touch_down()
        Window.remove_widget(box)
        # drag_timeout expires with the widget out of the tree
        kivy_clock_advance(0.2)
        touch.touch_up()

        # the next press must start a new drag
        Window.add_widget(box)
        advance_frames(2)
        touch = UnitTestTouch(90, 75)
        touch.touch_down()
        touch.touch_move(140, 75)
        assert round(box.x) == 50
        touch.touch_up()
    finally:
        Window.remove_widget(box)
