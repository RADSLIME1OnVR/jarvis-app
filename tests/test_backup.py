import json
import zipfile

import pytest

from jarvis import backup


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """Two PCs: the first is in use, and move() goes to an empty one."""

    def use(name):
        home = tmp_path / name
        monkeypatch.setattr(backup, "FILES", {n: home / n for n in backup.FILES})
        monkeypatch.setattr(backup, "FOLDERS", {n: (home / n, endings) for n, (_, endings) in backup.FOLDERS.items()})
        monkeypatch.setattr(backup, "BEFORE", home / "before.zip")
        monkeypatch.setattr(backup, "set_setting", lambda *words: (home / "set").write_text(" ".join(words)))
        home.mkdir(exist_ok=True)
        return home

    return use


def test_moves_to_a_new_pc(pc, tmp_path):
    old = pc("old")
    (old / "config.toml").write_text('[voice]\nname = "Robin"\n')
    (old / "memory.json").write_text('["likes castles"]')
    (old / "tenna").mkdir()
    (old / "tenna" / "stand.png").write_bytes(b"picture")
    (old / "plugins").mkdir()
    (old / "plugins" / "hi.py").write_text("pass")
    file = tmp_path / "Jarvis backup.zip"
    assert "don't share" in backup.save(file)
    new = pc("new")
    (new / "memory.json").write_text('["other"]')
    (new / "lists.json").write_text("{}")
    assert "turned off" in backup.load(file)
    assert (new / "config.toml").read_text() == (old / "config.toml").read_text() and (new / "tenna/stand.png").read_bytes() == b"picture"
    assert (new / "memory.json").read_text() == '["likes castles"]' and (new / "set").read_text() == "plugins false"
    assert backup.undo_possible()
    backup.undo()
    assert (new / "memory.json").read_text() == '["other"]' and not (new / "config.toml").exists() and not backup.undo_possible()


@pytest.mark.parametrize("name, data", [("../../evil.py", b"x"), ("plugins/../evil.py", b"x"), ("plugins/.evil.py", b"x"), ("other.txt", b"x"), ("tenna/run.sh", b"x")])
def test_leaves_out_what_does_not_belong(pc, tmp_path, name, data):
    home = pc("pc")
    file = tmp_path / "b.zip"
    with zipfile.ZipFile(file, "w") as pack:
        pack.writestr(backup.MARK, "{}")
        pack.writestr("lists.json", "{}")
        pack.writestr(name, data)
    assert set(backup._read(file)) == {"lists.json"}
    backup.load(file)
    assert sorted(p.name for p in home.iterdir()) == ["before.zip", "lists.json"]


def test_a_bad_file_changes_nothing(pc, tmp_path):
    home = pc("pc")
    file = tmp_path / "b.zip"
    for files in ({"lists.json": "{}"}, {backup.MARK: "{}", "lists.json": "{", "memory.json": "[]"}, {backup.MARK: "{}", "config.toml": "a = "}, {backup.MARK: json.dumps({})}):
        with zipfile.ZipFile(file, "w") as pack:
            for name, data in files.items():
                pack.writestr(name, data)
        with pytest.raises(RuntimeError):
            backup.load(file)
    file.write_text("no")
    with pytest.raises(RuntimeError):
        backup.load(file)
    assert not list(home.iterdir())


def test_by_voice():
    assert "Updates" in backup.handle("load my backup", "").text and "Updates" in backup.handle("move you to my new laptop", "").text
    assert backup.SAVE.match("make a backup") and backup.SAVE.match("back up your memory") and not backup.SAVE.match("back up the car")
