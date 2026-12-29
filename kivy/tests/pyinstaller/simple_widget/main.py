

import os

from project.widget import MyWidget

if __name__ == '__main__':
    w = MyWidget()

    assert w.x == w.y
    w.y = 868
    assert w.x == 868
    w.y = 370
    assert w.x == 370

    if os.environ.get('__KIVY_TEST_SKIA'):
        # Fails if the package has no ICU data
        from kivy.lib.skia import init_icu
        init_icu()
