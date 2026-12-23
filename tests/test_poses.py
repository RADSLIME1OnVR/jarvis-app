import struct
import zipfile

import pytest

from jarvis.screen import poses


def png(width, height):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", width, height) + b"\0" * 9


@pytest.fixture
def packed(tmp_path):
    def make(files):
        with zipfile.ZipFile(tmp_path / "p.zip", "w") as z:
            for name, data in files.items():
                z.writestr(name, data)
        return tmp_path / "p.zip"

    return make


GOOD = {"listening.png": png(100, 270), "x/thinking.png": png(150, 280), "talking-1.png": png(150, 350), "talking-2.png": png(230, 280)}


def test_uses_pictures_from_a_zip_and_goes_back(packed):
    usual = poses.poses()
    if poses.OURS.exists():  # the public copy comes without pictures
        assert usual["talking"] and "/screen/tenna/" in usual["talking"][0]
    poses.install(packed(GOOD | {"readme.txt": b"hi"}))
    found = poses.poses()
    assert len(found["talking"]) == 2 and len(found["all"]) == 4
    assert found["scale"] == pytest.approx(262 / 350, abs=1e-3)
    poses.remove()
    assert poses.poses() == usual


def test_nothing_lands_outside_the_folder(packed, tmp_path):
    poses.install(packed(GOOD | {"../../talking-evil.png": png(9, 9), "../config.png": png(9, 9)}))
    assert not list(tmp_path.glob("*.png")) and (poses.FOLDER / "talking-evil.png").exists()
    assert not (poses.FOLDER / "config.png").exists()


def test_missing_pictures_keep_the_old_ones(packed):
    poses.install(packed(GOOD))
    with pytest.raises(RuntimeError, match="thinking"):
        poses.install(packed({"listening.png": png(9, 9), "talking.png": png(9, 9)}))
    assert "/screen/tenna/" not in poses.poses()["talking"][0]
