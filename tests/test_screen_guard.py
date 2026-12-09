"""uiux.screen_guard: вікно поза моніторами — назад на найближчий, у межах екрана."""

from uiux.screen_guard import rescue

LAPTOP = (0, 0, 1920, 1080)
EXT = (1920, 0, 2560, 1440)


def test_visible_window_untouched():
    assert rescue(100, 100, 340, 500, [LAPTOP]) is None
    assert rescue(3000, 60, 340, 500, [LAPTOP, EXT]) is None
    assert rescue(1900, 60, 340, 500, [LAPTOP, EXT]) is None          # на межі двох моніторів


def test_partly_visible_enough_untouched():
    assert rescue(1920 - 80, 100, 340, 500, [LAPTOP]) is None         # 80 px видно — можна схопити


def test_lost_after_only_external():
    # «Учень» у правому куті зовнішнього (сумарно 4480 px), лишився лише зовнішній на 0..2560
    assert rescue(4116, 60, 340, 508, [(0, 0, 2560, 1440)]) == (2220, 60)


def test_lost_after_monitor_unplugged_goes_to_nearest():
    assert rescue(3000, 60, 340, 500, [LAPTOP]) == (1580, 60)
    assert rescue(-1500, 900, 340, 500, [LAPTOP]) == (0, 580)          # був лівіше й нижче
    assert rescue(100, -900, 340, 500, [LAPTOP]) == (100, 0)


def test_nearest_of_several():
    left = (-1920, 0, 1920, 1080)
    assert rescue(5000, 100, 300, 300, [left, LAPTOP]) == (1620, 100)
    assert rescue(-5000, 100, 300, 300, [left, LAPTOP]) == (-1920, 100)


def test_bigger_than_monitor_pinned_top_left():
    assert rescue(5000, 50, 3000, 2000, [LAPTOP]) == (0, 0)


def test_tiny_window_needs_only_own_size():
    assert rescue(1890, 10, 30, 30, [LAPTOP]) is None           # видно цілком
    assert rescue(1900, 10, 30, 30, [LAPTOP]) == (1890, 10)
