from kivy import cache as cache_module
from kivy.cache import Cache


def test_object_timeout_does_not_leak_to_following_cache_entry(monkeypatch):
    current_time = [0.0]

    class FakeClock:
        @staticmethod
        def get_time():
            return current_time[0]

    monkeypatch.setattr(cache_module, "Clock", FakeClock)
    category = "test_object_timeout_does_not_leak"
    Cache.register(category, timeout=None)

    try:
        Cache.append(category, "timed", "timed", timeout=10)
        Cache.append(category, "untimed", "untimed")
        current_time[0] = 20

        Cache._purge_by_timeout(dt=0.5)

        assert Cache.get(category, "timed") is None
        assert Cache.get(category, "untimed") == "untimed"
    finally:
        Cache.remove(category)
        Cache._categories.pop(category, None)


def test_replacing_key_at_limit_keeps_other_entries(monkeypatch):
    current_time = [0.0]

    class FakeClock:
        @staticmethod
        def get_time():
            return current_time[0]

    monkeypatch.setattr(cache_module, "Clock", FakeClock)
    category = "test_replacing_key_at_limit"
    Cache.register(category, limit=2)

    try:
        Cache.append(category, "first", "first")
        current_time[0] = 1
        Cache.append(category, "second", False)
        current_time[0] = 2
        Cache.append(category, "second", "loaded")

        assert Cache.get(category, "first") == "first"
        assert Cache.get(category, "second") == "loaded"
    finally:
        Cache.remove(category)
        Cache._categories.pop(category, None)


def test_replacing_key_over_limit_purges_oldest(monkeypatch):
    current_time = [0.0]

    class FakeClock:
        @staticmethod
        def get_time():
            return current_time[0]

    monkeypatch.setattr(cache_module, "Clock", FakeClock)
    category = "test_replacing_key_over_limit"
    Cache.register(category, limit=2)

    try:
        # entries added in the current frame are never purged
        for key in ("first", "second", "third"):
            Cache.append(category, key, False)
        assert len(Cache._objects[category]) == 3

        current_time[0] = 1
        Cache.append(category, "third", "loaded")

        assert sorted(Cache._objects[category]) == ["second", "third"]
        assert Cache.get(category, "third") == "loaded"
    finally:
        Cache.remove(category)
        Cache._categories.pop(category, None)
