import pytest

from app.db import NotesRepository


def test_create_get_search_update_delete(tmp_path):
    repo = NotesRepository(tmp_path / "notes.sqlite3")

    note_id = repo.create("第一篇", "今天学习 SQLite 和 Markdown", "journal", "学习,sqlite")
    note = repo.get(note_id)

    assert note is not None
    assert note.title == "第一篇"
    assert note.entry_type == "journal"
    assert repo.stats() == {"note": 0, "journal": 1, "all": 1}
    assert [item.id for item in repo.search("SQLite")] == [note_id]

    repo.update(note_id, "更新后", "查询功能完成", "note", "完成")
    updated = repo.get(note_id)
    assert updated is not None
    assert updated.title == "更新后"
    assert updated.entry_type == "note"
    assert [item.id for item in repo.search("查询")] == [note_id]
    assert repo.search("SQLite") == []

    repo.delete(note_id)
    assert repo.get(note_id) is None
    assert repo.stats() == {"note": 0, "journal": 0, "all": 0}


@pytest.mark.parametrize("title, content, entry_type", [("", "正文", "note"), ("标题", "", "note"), ("标题", "正文", "bad")])
def test_validation(tmp_path, title, content, entry_type):
    repo = NotesRepository(tmp_path / "notes.sqlite3")

    with pytest.raises(ValueError):
        repo.create(title, content, entry_type)
