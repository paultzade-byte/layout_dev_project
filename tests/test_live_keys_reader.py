"""core/live_keys.KeyReader і XkbChars без справжніх клавіатур: pipe замість /dev/input/event*,
тимчасова тека замість /dev/input, розкладка — з дисплея xvfb."""

import errno
import os
import time

import pytest

pytest.importorskip("fcntl", reason="лише Linux: /dev/input, fcntl")   # Windows-збірка CI

from core import live_keys as L  # noqa: E402


def ev(code, value, t=1.0, typ=L.EV_KEY):
    sec = int(t)
    return L._EVENT.pack(sec, int(round((t - sec) * 1e6)), typ, code, value)


@pytest.fixture
def reader(tmp_path):
    r = L.KeyReader(str(tmp_path))
    r._next_scan = time.monotonic() + 3600            # без пересканування
    pipes = []

    def add(name):
        rfd, wfd = os.pipe()
        os.set_blocking(rfd, False)
        r.fds[name] = rfd
        r._poll.register(rfd, L.select.POLLIN)
        pipes.append(wfd)
        return wfd
    r.add = add
    yield r
    r.close()
    for w in pipes:
        os.close(w)


def test_ioctl_numbers():
    assert L._ioc_read(0x06, 256) == 0x81004506      # EVIOCGNAME(256) з linux/input.h
    assert L._ioc_read(0x21, 96) == 0x80604521       # EVIOCGBIT(EV_KEY, 96)


def test_poll_returns_only_key_events(reader):
    w = reader.add("kbd")
    os.write(w, ev(30, 1, 1.0) + ev(0, 0, 1.0, typ=0) + ev(4, 30, 1.0, typ=4) + ev(30, 0, 1.25))
    assert reader.poll(100) == [(30, 1, 1.0), (30, 0, 1.25)]
    assert reader.poll(0) == []


def test_partial_event_ignored(reader):
    w = reader.add("kbd")
    os.write(w, ev(30, 1) + ev(31, 1)[:10])          # хвіст неповної події не розбираємо
    assert reader.poll(100) == [(30, 1, 1.0)]


def test_same_event_from_two_devices_counted_once(reader):
    a, b = reader.add("a"), reader.add("b")
    os.write(a, ev(30, 1, 5.000))
    os.write(b, ev(30, 1, 5.001))                    # дубль з іншого пристрою за < 3 мс
    got = reader.poll(100)
    got += reader.poll(10)
    assert got.count((30, 1, 5.0)) + got.count((30, 1, 5.001)) == 1


def test_repeat_on_same_device_or_later_is_kept(reader):
    a, b = reader.add("a"), reader.add("b")
    os.write(a, ev(30, 1, 5.000) + ev(30, 1, 5.001))  # той самий пристрій — не дубль
    assert len(reader.poll(100)) == 2
    os.write(b, ev(30, 1, 5.010))                     # інший пристрій, але пізніше 3 мс
    assert reader.poll(100) == [(30, 1, 5.01)]


def test_read_error_drops_device(reader, monkeypatch):
    reader.add("gone")
    w = reader.add("ok")
    os.write(w, ev(30, 1))
    real = os.read
    gone_fd = reader.fds["gone"]

    def fake_read(fd, n):
        if fd == gone_fd:
            raise OSError(errno.ENODEV, "від'єднали")
        return real(fd, n)
    monkeypatch.setattr(L.os, "read", fake_read)
    # «gone» теж має бути готовим до читання
    reader._poll.unregister(gone_fd)
    rfd, wfd = os.pipe()
    os.write(wfd, b"x")
    os.dup2(rfd, gone_fd)
    reader._poll.register(gone_fd, L.select.POLLIN)
    assert reader.poll(100) == [(30, 1, 1.0)]
    assert "gone" not in reader.fds and "ok" in reader.fds
    os.close(rfd)
    os.close(wfd)


def test_eagain_keeps_device(reader, monkeypatch):
    w = reader.add("kbd")
    os.write(w, ev(30, 1))
    monkeypatch.setattr(L.os, "read", lambda fd, n: (_ for _ in ()).throw(OSError(errno.EAGAIN, "")))
    assert reader.poll(100) == []
    assert "kbd" in reader.fds


def test_scan_skips_non_keyboards_and_counts_denied(tmp_path):
    (tmp_path / "event0").write_bytes(b"")            # не пристрій: ioctl не вдається → не клавіатура
    (tmp_path / "mouse0").write_bytes(b"")            # не event* — навіть не відкриваємо
    locked = tmp_path / "event1"
    locked.write_bytes(b"")
    locked.chmod(0)
    r = L.KeyReader(str(tmp_path))
    r.scan()
    assert r.fds == {}
    assert r.skipped == {str(tmp_path / "event0")}
    if os.geteuid() != 0:
        assert r.denied == 1
    (tmp_path / "event0").unlink()
    r.scan()
    assert r.skipped == set()                          # зниклі шляхи забуваються
    r.close()


def test_scan_missing_dir_is_quiet(tmp_path):
    r = L.KeyReader(str(tmp_path / "нема"))
    r.scan()
    assert r.fds == {} and r.poll(0) == []


def test_device_name_and_is_keyboard_on_non_device(tmp_path):
    p = tmp_path / "f"
    p.write_bytes(b"")
    fd = os.open(p, os.O_RDONLY)
    try:
        assert L.device_name(fd) == "?"
        assert L._is_keyboard(fd) is False
    finally:
        os.close(fd)


@pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="потрібен X (xvfb-run)")
def test_xkb_chars_from_display():
    try:
        chars = L.XkbChars()
    except OSError as e:
        pytest.skip(str(e))
    try:
        a = chars(30, 0)                               # evdev 30 = клавіша A
        assert a is not None and len(a) == 1
        assert chars(30, 1) is not None                # Shift+A — теж символ
        assert chars(300, 0) is None                   # код поза X keycode
        assert chars(1, 0) is None                     # Esc — керівний, не символ
        assert (30, chars.group(), 0) in chars._cache
    finally:
        chars.close()
        chars.close()                                  # повторне закриття безпечне
