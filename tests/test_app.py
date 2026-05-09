from app.server import NotesApp


def test_import_markdown_file_saves_file_and_note(tmp_path):
    app = NotesApp(tmp_path / "notes.sqlite3", tmp_path / "markdown_files")

    note_id = app.import_markdown_file("../复盘.md", "# 复盘\n\n内容".encode())

    note = app.repo.get(note_id)
    assert note is not None
    assert note.title == "复盘"
    assert note.tags == "imported, markdown"
    files = app.list_markdown_files()
    assert len(files) == 1
    assert files[0].name == "复盘.md"
    assert app.safe_markdown_path("复盘.md") == files[0]
    assert app.safe_markdown_path("../notes.sqlite3") is None
