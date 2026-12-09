"""scripts/zmk: протокол ZMK Studio (protobuf вручну, рамки SOF/ESC/EOF), запис шару з відкатом,
шар CYR <-> розкладка оптимізатора. Клавіатура не потрібна: порт — підробка, дамп — віха з config/zmk."""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "zmk"))

import cyr_from_layout as cfl  # noqa: E402
import studio as st  # noqa: E402

DUMP_FILE = ROOT / "config" / "zmk" / "studio_keymap_2026-11-20_1432-written.json"


@pytest.fixture
def dump():
    return st._norm(json.loads(DUMP_FILE.read_text(encoding="utf-8")))


def name_of(dump, binding):
    return dump["behaviors"][binding[0]]


# --- protobuf ------------------------------------------------------------------

@pytest.mark.parametrize("n", [0, 1, 127, 128, 300, 16383, 16384, 2**31 - 1, 2**32, 2**63])
def test_varint_roundtrip(n):
    assert st._unpack_varints(st._varint(n)) == [n]
    assert st._decode(st._field(7, n)) == [(7, n)]


def test_varint_bytes_known():
    assert st._varint(1) == b"\x01"
    assert st._varint(300) == b"\xac\x02"          # приклад із документації protobuf


def test_field_bytes_and_nested():
    inner = st._field(1, 5) + st._field(2, b"CYR")
    msg = st._field(3, inner) + st._field(1, 42) + st._field(3, b"")
    dec = st._decode(msg)
    assert st._get(dec, 1) == 42
    assert st._getall(dec, 3) == [inner, b""]
    assert st._decode(st._get(dec, 3)) == [(1, 5), (2, b"CYR")]
    assert st._get(dec, 99, "нема") == "нема"


def test_decode_fixed_and_bad_wire_type():
    assert st._decode(bytes([(1 << 3) | 5]) + b"\x01\x02\x03\x04") == [(1, b"\x01\x02\x03\x04")]
    assert st._decode(bytes([(2 << 3) | 1]) + bytes(8)) == [(2, bytes(8))]
    with pytest.raises(ValueError):
        st._decode(bytes([(1 << 3) | 3]))


@pytest.mark.parametrize("n", [0, 1, -1, 2, -2, 63, -64, 2**30, -(2**31)])
def test_zigzag_roundtrip(n):
    z = st._zigzag(n)
    assert z >= 0
    assert st._unzigzag(z) == n


def test_unpack_many():
    vals = [0, 5, 300, 2**20]
    assert st._unpack_varints(b"".join(st._varint(v) for v in vals)) == vals


# --- рамки і call() ------------------------------------------------------------

def frame(body: bytes) -> bytes:
    out = bytearray([st.SOF])
    for x in body:
        if x in (st.SOF, st.ESC, st.EOF):
            out.append(st.ESC)
        out.append(x)
    out.append(st.EOF)
    return bytes(out)


def unframe(data: bytes) -> bytes:
    assert data[0] == st.SOF and data[-1] == st.EOF
    body, i = bytearray(), 1
    while i < len(data) - 1:
        if data[i] == st.ESC:
            i += 1
        body.append(data[i])
        i += 1
    return bytes(body)


class FakePort:
    def __init__(self, *a, **k):
        self.written, self.incoming = [], bytearray()
        self.closed = False

    def reset_input_buffer(self):
        pass

    def write(self, data):
        self.written.append(bytes(data))

    @property
    def in_waiting(self):
        return len(self.incoming)

    def read(self, n):
        chunk = bytes(self.incoming[:min(n, 3)])       # дрібними шматками: рамка — з кількох read
        del self.incoming[:len(chunk)]
        return chunk

    def close(self):
        self.closed = True


@pytest.fixture
def studio(monkeypatch):
    monkeypatch.setattr(st.serial, "Serial", FakePort)
    with st.Studio("/dev/fake") as s:
        yield s
    assert s.port.closed


def response(req_id, subsystem, inner):
    return st._field(1, st._field(1, req_id) + st._field(subsystem, inner))


def test_call_frames_request_and_skips_noise(studio):
    inner = st._field(1, bytes([st.SOF, st.ESC, st.EOF, 1]))   # службові байти в даних — екрануються
    studio.port.incoming += b"\x00\x13garbage"                  # сміття до SOF
    studio.port.incoming += frame(st._field(2, b"notification"))
    studio.port.incoming += frame(response(99, st.KEYMAP, b""))  # чужий request_id
    studio.port.incoming += frame(response(1, st.KEYMAP, inner))
    got = studio.call(st.KEYMAP, st._field(3, 1))
    assert got == [(1, bytes([st.SOF, st.ESC, st.EOF, 1]))]
    sent = st._decode(unframe(studio.port.written[0]))
    assert sent == [(1, 1), (st.KEYMAP, st._field(3, 1))]


def test_call_escapes_request_bytes(studio):
    payload = bytes([st.SOF, st.ESC, st.EOF])
    studio.port.incoming += frame(response(1, st.CORE, b""))
    studio.call(st.CORE, st._field(1, payload))
    raw = studio.port.written[0]
    inner, i = raw[1:-1], 0
    while i < len(inner):                                        # усередині — лише після ESC
        if inner[i] == st.ESC:
            i += 2
            continue
        assert inner[i] not in (st.SOF, st.EOF), i
        i += 1
    assert st._decode(unframe(raw))[1] == (st.CORE, st._field(1, payload))


def test_call_meta_error(studio):
    studio.port.incoming += frame(st._field(1, st._field(1, 1) + st._field(2, st._field(1, 3))))
    with pytest.raises(RuntimeError, match="meta"):
        studio.call(st.KEYMAP, st._field(1, 1))


def test_call_timeout(studio):
    with pytest.raises(TimeoutError):
        studio.call(st.KEYMAP, st._field(1, 1), timeout=0.05)


def test_next_frame_waits_for_rest(studio):
    studio.buf += bytes([st.SOF, 1, st.ESC])           # обірвалось на ESC
    assert studio._next_frame() is None
    studio.buf += bytes([st.EOF, 2, st.EOF])
    assert studio._next_frame() == bytes([1, st.EOF, 2])


def test_set_binding_encodes_and_checks_code(studio):
    studio.port.incoming += frame(response(1, st.KEYMAP, st._field(2, 0)))
    studio.set_binding(1, 14, [6, st.keycode("A"), 0])
    req = st._decode(st._get(st._decode(st._get(st._decode(unframe(studio.port.written[0])), st.KEYMAP)), 2))
    b = st._decode(st._get(req, 3))
    assert (st._get(req, 1), st._get(req, 2)) == (1, 14)
    assert st._unzigzag(st._get(b, 1)) == 6 and st._get(b, 2) == st.keycode("A")
    studio.port.incoming += frame(response(2, st.KEYMAP, st._field(2, 3)))
    with pytest.raises(RuntimeError, match="код 3"):
        studio.set_binding(1, 14, [6, 0, 0])


def test_keymap_parses_layers(studio):
    b = st._field(1, st._zigzag(22)) + st._field(2, 4) + st._field(3, st.keycode("Q"))
    layer = st._field(1, 1) + st._field(2, "CYR".encode()) + st._field(3, b) + st._field(3, st._field(1, st._zigzag(25)))
    studio.port.incoming += frame(response(1, st.KEYMAP, st._field(1, st._field(1, layer))))
    assert studio.keymap() == [{"id": 1, "name": "CYR", "bindings": [[22, 4, st.keycode("Q")], [25, 0, 0]]}]


# --- запис шару: лише якщо перечитаний шар збігся, інакше discard -------------------

class Recorder:
    def __init__(self, dump, unsaved=False, corrupt=False, fail_at=None):
        self.dump, self.unsaved, self.corrupt, self.fail_at = copy.deepcopy(dump), unsaved, corrupt, fail_at
        self.log = []

    def attach(self, s):
        s.unsaved_changes = lambda: self.unsaved
        s.set_binding = self.set_binding
        s.keymap = self.keymap
        s.save = lambda: self.log.append("save")
        s.discard = lambda: self.log.append("discard")

    def set_binding(self, layer_id, pos, b):
        if pos == self.fail_at:
            raise RuntimeError("код 1")
        layer = next(l for l in self.dump["layers"] if l["id"] == layer_id)
        layer["bindings"][pos] = list(b)
        self.log.append(("set", pos))

    def keymap(self):
        layers = copy.deepcopy(self.dump["layers"])
        if self.corrupt:
            layers[1]["bindings"][0] = [27, 0, 0]
        return layers


def _changes(dump):
    cyr = st.find_layer(dump, "CYR")["bindings"]
    return [(13, cyr[13], [cyr[13][0], cyr[13][1], st.keycode("Z")])]


def test_write_layer_saves_when_readback_matches(studio, dump):
    rec = Recorder(dump)
    rec.attach(studio)
    studio.write_layer(dump, _changes(dump), "CYR")
    assert rec.log == [("set", 13), "save"]


@pytest.mark.parametrize("kw", [{"corrupt": True}, {"fail_at": 13}])
def test_write_layer_discards_on_mismatch_or_error(studio, dump, kw):
    rec = Recorder(dump, **kw)
    rec.attach(studio)
    with pytest.raises(RuntimeError):
        studio.write_layer(dump, _changes(dump), "CYR")
    assert "save" not in rec.log and rec.log[-1] == "discard"


def test_write_layer_refuses_unsaved(studio, dump):
    rec = Recorder(dump, unsaved=True)
    rec.attach(studio)
    with pytest.raises(st.UnsavedChanges):
        studio.write_layer(dump, _changes(dump), "CYR")
    assert rec.log == []


# --- diff і переклад id behavior -------------------------------------------------

def test_layer_diff_translates_ids_by_name(dump):
    target = copy.deepcopy(dump)
    shift = {bid: bid + 100 for bid in dump["behaviors"]}       # інша прошивка — інші id
    target["behaviors"] = {shift[b]: n for b, n in dump["behaviors"].items()}
    for layer in target["layers"]:
        layer["bindings"] = [[shift[b[0]], b[1], b[2]] for b in layer["bindings"]]
    assert st.layer_diff(dump, target, "CYR") == []
    cyr_t = st.find_layer(target, "CYR")["bindings"]
    cyr_t[5] = [cyr_t[5][0], cyr_t[5][1], st.keycode("X")] if name_of(target, cyr_t[5]) != "Key Press" \
        else [cyr_t[5][0], st.keycode("X"), 0]
    diff = st.layer_diff(dump, target, "CYR")
    assert [d[0] for d in diff] == [5]
    assert diff[0][2][0] == st.find_layer(dump, "CYR")["bindings"][5][0]   # id пристрою, не файлу


def test_translate_missing_behavior(dump):
    with pytest.raises(SystemExit):
        st.translate([1, 0, 0], {1: "Nonexistent"}, {v: k for k, v in dump["behaviors"].items()})


def test_find_layer_missing(dump):
    with pytest.raises(SystemExit):
        st.find_layer(dump, "НЕМА")


def test_keycode_names():
    assert st.keycode_name(st.keycode("A")) == "A"
    assert st.keycode_name(st.keycode("GRAVE", st.LS)) == "LS(GRAVE)"
    assert st.keycode_name(st.keycode("Q"), ua=True) == "й"
    assert st.keycode_name((0x0C << 16) | 0xE9) == "C_VOL_UP"
    assert st.keycode_name((0x09 << 16) | 0x1) == "p9:0x1"


def test_ua_keycodes_unique():
    assert len(set(st.UA_KEYCODES.values())) == len(st.UA_KEYCODES)


def test_format_layer_all_rows(dump):
    text = st.format_layer(dump, st.find_layer(dump, "CYR"))
    assert text.splitlines()[0].startswith("### CYR")
    assert len(text.splitlines()) == 1 + len(st.ROWS)
    assert "<" not in text                    # кожен behavior шару має підпис


# --- шар CYR <-> розкладка ------------------------------------------------------

def test_position_map_covers_letter_block():
    pmap = cfl.position_map()
    eyelash = [p for p in pmap.values() if p is not None]
    assert len(eyelash) == len(set(eyelash))                     # без накладань
    assert set(eyelash) <= set(range(42))                        # не тхамби
    for _, left, right, mid in st.ROWS[:3]:
        assert not set(eyelash) & set(mid)                       # не центр (енкодер)


def test_extract_build_roundtrip_is_identity(dump):
    layout = cfl.extract(dump)
    assert cfl.build(layout, dump) == dump


def test_extract_has_all_letters(dump):
    chars = [i["char"] for i in cfl.extract(dump) if i["char"]]
    assert len(chars) == len(set(chars))
    assert set("абвгдежзиіїйклмнопрстуфхцчшщьюяє") <= set(chars)


def _swap(layout, a, b):
    ia = next(i for i in layout if i["char"] == a)
    ib = next(i for i in layout if i["char"] == b)
    ia["char"], ib["char"] = b, a
    return ia["position_id"], ib["position_id"]


def test_swap_letters_keeps_holds(dump):
    layout = cfl.extract(dump)
    _swap(layout, "о", "а")
    new = cfl.build(layout, dump)
    assert [i["char"] for i in cfl.extract(new)] == [i["char"] for i in layout]
    old_b, new_b = st.find_layer(dump, "CYR")["bindings"], st.find_layer(new, "CYR")["bindings"]
    for pos, (o, n) in enumerate(zip(old_b, new_b)):
        name = name_of(dump, o)
        assert name_of(new, n) == name, pos                   # behavior (холд) на місці
        if name in ("Mod-Tap", "Layer-Tap", "HRM Left", "HRM Right"):
            assert n[1] == o[1], pos                          # параметр холду — теж
    assert sum(o != n for o, n in zip(old_b, new_b)) == 2
    assert st.find_layer(new, "GRAPH") == st.find_layer(dump, "GRAPH")   # інші шари не чіпаємо


def test_comma_moves_with_behavior(dump):
    layout = cfl.extract(dump)
    pmap = cfl.position_map()
    comma_pid, letter_pid = _swap(layout, ",", "я")
    new = cfl.build(layout, dump)
    nb = st.find_layer(new, "CYR")["bindings"]
    ob = st.find_layer(dump, "CYR")["bindings"]
    assert name_of(new, nb[pmap[letter_pid]]) in cfl.PLAIN_FOR          # кома-крапка поїхала з комою
    assert name_of(new, nb[pmap[comma_pid]]) not in cfl.PLAIN_FOR
    assert cfl.tap_char(new, nb[pmap[comma_pid]]) == "я"
    if name_of(dump, ob[pmap[comma_pid]]) == "LT Comma/Dot":            # холд шару лишився на позиції
        assert nb[pmap[comma_pid]][1] == ob[pmap[comma_pid]][1]
    assert [i["char"] for i in cfl.extract(new)] == [i["char"] for i in layout]
    back = copy.deepcopy(layout)
    _swap(back, ",", "я")
    assert cfl.build(back, new) == dump                                  # і назад — точно як було


def test_apostrophe_is_modifier_letter(dump):
    assert cfl.CYR_KEYCODES["'"] == st.keycode("GRAVE", st.LS)
    assert cfl.CYR_CHARS[st.keycode("GRAVE", st.LS)] == "'"


def test_build_rejects_duplicate_outside_layout(dump):
    layout = cfl.extract(dump)
    src = next(i for i in layout if i["char"] == "о")
    dst = next(i for i in layout if i["char"] == "а")
    dst["char"] = "о"
    layout.remove(src)                              # позиція «о» лишається на клавіатурі як була
    with pytest.raises(SystemExit, match="дублює"):
        cfl.build(layout, dump)


def test_build_does_not_mutate_base(dump):
    before = copy.deepcopy(dump)
    layout = cfl.extract(dump)
    _swap(layout, "о", "а")
    cfl.build(layout, dump)
    assert dump == before
