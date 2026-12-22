"""scripts/collect_licenses.py: тексти ліцензій сторонніх пакетів для збірки exe."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_licenses as C  # noqa: E402


def test_every_bundled_package_gets_a_license(tmp_path):
    found = C.collect(tmp_path / "licenses")
    for name in ("numpy", "numba", "llvmlite", "pillow", "pyyaml", "pyserial", "qrcode", "pyinstaller"):
        assert found.get(name), name
    # pySerial не кладе LICENSE у wheel — береться з packaging/licenses
    (serial,) = (tmp_path / "licenses").glob("pyserial-*")
    assert "Chris Liechti" in (serial / "LICENSE.txt").read_text(encoding="utf-8")


def test_missing_license_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "PACKAGES", ("no-such-package-xyz",))
    with pytest.raises(SystemExit, match="no-such-package-xyz"):
        C.collect(tmp_path)


def test_require_python(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "PACKAGES", ())
    monkeypatch.setattr(C.sys, "base_prefix", str(tmp_path / "nowhere"))
    assert C.collect(tmp_path / "a") == {}
    with pytest.raises(SystemExit, match="Python"):
        C.collect(tmp_path / "b", require_python=True)


def test_notices_point_to_licenses_folder():
    text = (Path(__file__).resolve().parents[1] / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "licenses" in text and "FreeType Project" in text
