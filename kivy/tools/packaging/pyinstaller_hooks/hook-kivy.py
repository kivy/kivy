from kivy.tools.packaging.pyinstaller_hooks import (
    excludedimports, datas, get_deps_all,
    get_factory_modules, kivy_modules)

hiddenimports = []  # get_deps_all()['hiddenimports']
hiddenimports = list(set(
    get_factory_modules() + kivy_modules + hiddenimports))
