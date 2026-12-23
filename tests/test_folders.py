import pytest

from jarvis import folders


@pytest.mark.parametrize(
    "command, name",
    [
        ("create a folder called homework on my desktop", "homework"),
        ("make a folder on my desktop called homework", "homework"),
        ("make a new folder on the desktop named school work", "school work"),
        ("create a folder called homework", "homework"),
        ("create a folder on my desktop", "new folder"),
    ],
)
def test_makes_folders_on_the_desktop(monkeypatch, tmp_path, command, name):
    monkeypatch.setattr(folders, "special", lambda spoken: tmp_path if spoken == "desktop" else None)
    monkeypatch.setattr(folders, "show", lambda folder: None)
    assert folders.handle_folder(command).startswith(f"Created {name} in")
    assert [p.name for p in tmp_path.iterdir()] == [name]
