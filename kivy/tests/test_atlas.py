import json
import shutil
from os.path import join

import pytest

from kivy import kivy_data_dir
from kivy.tests.common import requires_graphics


@requires_graphics
@pytest.mark.parametrize('encoding', ['utf-8', 'utf-8-sig'])
def test_atlas_non_ascii_names(kivy_init, tmp_path, encoding):
    from kivy.atlas import Atlas
    shutil.copy(
        join(kivy_data_dir, 'images', 'defaulttheme-0.png'),
        tmp_path / 'test-0.png')
    path = tmp_path / 'test.atlas'
    path.write_text(
        json.dumps({'test-0.png': {'Zürich 名古屋': [0, 0, 4, 4]}},
                   ensure_ascii=False),
        encoding=encoding)

    atlas = Atlas(str(path))
    assert list(atlas.textures) == ['Zürich 名古屋']
