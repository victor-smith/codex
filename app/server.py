"""HTTP server for the Markdown notes and journal application."""

from __future__ import annotations

import html
import json
import mimetypes
import os
import re
from email.parser import BytesParser
from email.policy import default
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from app.db import Note, NotesRepository
from app.markdown import excerpt, render_markdown

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
MARKDOWN_DIR = DATA_DIR / "markdown_files"
STATIC_DIR = BASE_DIR / "static"
DEFAULT_DB = DATA_DIR / "notes.sqlite3"


class NotesApp:
    """Application facade used by the HTTP handler and tests."""

    def __init__(self, db_path: str | Path = DEFAULT_DB, markdown_dir: str | Path = MARKDOWN_DIR) -> None:
        self.repo = NotesRepository(db_path)
        self.markdown_dir = Path(markdown_dir)
        self.markdown_dir.mkdir(parents=True, exist_ok=True)

    def list_markdown_files(self) -> list[Path]:
        files = [path for path in self.markdown_dir.rglob("*.md") if path.is_file()]
        return sorted(files, key=lambda path: path.name.lower())

    def safe_markdown_path(self, requested: str) -> Path | None:
        candidate = (self.markdown_dir / unquote(requested)).resolve()
        try:
            candidate.relative_to(self.markdown_dir.resolve())
        except ValueError:
            return None
        return candidate if candidate.is_file() and candidate.suffix.lower() == ".md" else None

    def import_markdown_file(self, filename: str, content: bytes) -> int:
        safe_name = re.sub(r"[^\w.\-\u4e00-\u9fff ]+", "_", Path(filename).name).strip()
        if not safe_name.lower().endswith(".md"):
            safe_name += ".md"
        path = self.markdown_dir / safe_name
        path.write_bytes(content)
        text = content.decode("utf-8", errors="replace")
        title = Path(safe_name).stem or "Untitled Markdown"
        return self.repo.create(title=title, content=text, entry_type="note", tags="imported, markdown")


def page(title: str, body: str) -> bytes:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)} · Markdown Notes</title>
  <link rel="stylesheet" href="/static/style.css">
</head>
<body>
  <header class="topbar">
    <a class="brand" href="/">Markdown Notes</a>
    <nav>
      <a href="/notes/new">写笔记/日志</a>
      <a href="/files">Markdown 文件</a>
      <a href="/api/notes">API</a>
    </nav>
  </header>
  <main class="container">{body}</main>
</body>
</html>""".encode("utf-8")


def badge(entry_type: str) -> str:
    label = "日志" if entry_type == "journal" else "笔记"
    return f'<span class="badge {entry_type}">{label}</span>'


def note_form(action: str, note: Note | None = None, error: str = "") -> str:
    title = html.escape(note.title if note else "")
    tags = html.escape(note.tags if note else "")
    content = html.escape(note.content if note else "# 今天的记录\n\n- ")
    entry_type = note.entry_type if note else "note"
    return f"""
<section class="panel">
  <h1>{'编辑记录' if note else '新增记录'}</h1>
  {f'<p class="error">{html.escape(error)}</p>' if error else ''}
  <form method="post" action="{action}" class="note-form">
    <label>标题 <input name="title" value="{title}" required maxlength="160"></label>
    <label>类型
      <select name="entry_type">
        <option value="note" {'selected' if entry_type == 'note' else ''}>笔记</option>
        <option value="journal" {'selected' if entry_type == 'journal' else ''}>日志</option>
      </select>
    </label>
    <label>标签 <input name="tags" value="{tags}" placeholder="工作, 灵感, 复盘"></label>
    <label>Markdown 内容
      <textarea name="content" rows="18" required>{content}</textarea>
    </label>
    <div class="actions">
      <button type="submit">保存</button>
      <a class="button secondary" href="/">取消</a>
    </div>
  </form>
</section>"""


class NotesHandler(BaseHTTPRequestHandler):
    app = NotesApp()

    def do_GET(self) -> None:  # noqa: N802 - stdlib callback name
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.home(parsed.query)
        elif parsed.path == "/notes/new":
            self.respond_html("新增记录", note_form("/notes"))
        elif re.fullmatch(r"/notes/\d+", parsed.path):
            self.show_note(int(parsed.path.rsplit("/", 1)[1]))
        elif re.fullmatch(r"/notes/\d+/edit", parsed.path):
            self.edit_note(int(parsed.path.split("/")[2]))
        elif parsed.path == "/files":
            self.files(parsed.query)
        elif parsed.path == "/api/notes":
            self.api_notes(parsed.query)
        elif parsed.path.startswith("/static/"):
            self.static_file(parsed.path)
        else:
            self.not_found()

    def do_POST(self) -> None:  # noqa: N802 - stdlib callback name
        parsed = urlparse(self.path)
        if parsed.path == "/notes":
            self.create_note()
        elif re.fullmatch(r"/notes/\d+/edit", parsed.path):
            self.update_note(int(parsed.path.split("/")[2]))
        elif re.fullmatch(r"/notes/\d+/delete", parsed.path):
            self.delete_note(int(parsed.path.split("/")[2]))
        elif parsed.path == "/files/import":
            self.import_file()
        else:
            self.not_found()

    def home(self, query_string: str) -> None:
        params = parse_qs(query_string)
        query = params.get("q", [""])[0]
        entry_type = params.get("type", ["all"])[0]
        notes = self.app.repo.search(query=query, entry_type=entry_type)
        stats = self.app.repo.stats()
        cards = "".join(
            f"""
            <article class="card">
              <div class="card-meta">{badge(note.entry_type)} <span>{html.escape(note.updated_at)}</span></div>
              <h2><a href="/notes/{note.id}">{html.escape(note.title)}</a></h2>
              <p>{html.escape(excerpt(note.content))}</p>
              <p class="tags">{html.escape(note.tags)}</p>
            </article>
            """
            for note in notes
        ) or '<p class="empty">没有找到记录。点击“写笔记/日志”创建第一条记录。</p>'
        body = f"""
<section class="hero">
  <div>
    <h1>用 Markdown 记录笔记与日志</h1>
    <p>SQLite 本地存储，支持全文查询、Markdown 预览、文件导入与 JSON API。</p>
  </div>
  <a class="button" href="/notes/new">开始写作</a>
</section>
<section class="stats">
  <span>全部 {stats['all']}</span><span>笔记 {stats['note']}</span><span>日志 {stats['journal']}</span>
</section>
<form class="search" method="get" action="/">
  <input name="q" value="{html.escape(query)}" placeholder="搜索标题、正文或标签">
  <select name="type">
    <option value="all" {'selected' if entry_type == 'all' else ''}>全部</option>
    <option value="note" {'selected' if entry_type == 'note' else ''}>笔记</option>
    <option value="journal" {'selected' if entry_type == 'journal' else ''}>日志</option>
  </select>
  <button type="submit">查询</button>
</form>
<section class="grid">{cards}</section>"""
        self.respond_html("首页", body)

    def show_note(self, note_id: int) -> None:
        note = self.app.repo.get(note_id)
        if not note:
            self.not_found()
            return
        body = f"""
<article class="panel note-view">
  <div class="card-meta">{badge(note.entry_type)} <span>创建 {html.escape(note.created_at)}</span> <span>更新 {html.escape(note.updated_at)}</span></div>
  <h1>{html.escape(note.title)}</h1>
  <p class="tags">{html.escape(note.tags)}</p>
  <div class="markdown-body">{render_markdown(note.content)}</div>
  <div class="actions">
    <a class="button" href="/notes/{note.id}/edit">编辑</a>
    <form method="post" action="/notes/{note.id}/delete" onsubmit="return confirm('确认删除？')"><button class="danger" type="submit">删除</button></form>
  </div>
</article>"""
        self.respond_html(note.title, body)

    def edit_note(self, note_id: int, error: str = "") -> None:
        note = self.app.repo.get(note_id)
        if not note:
            self.not_found()
            return
        self.respond_html("编辑记录", note_form(f"/notes/{note.id}/edit", note, error))

    def files(self, query_string: str) -> None:
        params = parse_qs(query_string)
        requested = params.get("path", [""])[0]
        preview = ""
        if requested:
            path = self.app.safe_markdown_path(requested)
            if path:
                preview = f"""
                <section class="panel note-view">
                  <h2>{html.escape(path.name)}</h2>
                  <div class="markdown-body">{render_markdown(path.read_text(encoding='utf-8'))}</div>
                </section>
                """
            else:
                preview = '<p class="error">只能展示 data/markdown_files 目录下的 .md 文件。</p>'
        items = "".join(
            f'<li><a href="/files?path={quote(str(path.relative_to(self.app.markdown_dir)))}">{html.escape(str(path.relative_to(self.app.markdown_dir)))}</a></li>'
            for path in self.app.list_markdown_files()
        ) or "<li>data/markdown_files 中还没有 Markdown 文件。</li>"
        body = f"""
<section class="panel">
  <h1>Markdown 文件展示</h1>
  <p>将 .md 文件放入 <code>data/markdown_files</code>，或使用下方上传导入。导入后会同时保存为 SQLite 笔记。</p>
  <form method="post" action="/files/import" enctype="multipart/form-data" class="upload">
    <input type="file" name="markdown" accept=".md,text/markdown,text/plain" required>
    <button type="submit">导入文件</button>
  </form>
  <ul class="file-list">{items}</ul>
</section>
{preview}"""
        self.respond_html("Markdown 文件", body)

    def api_notes(self, query_string: str) -> None:
        params = parse_qs(query_string)
        notes = self.app.repo.search(
            query=params.get("q", [""])[0],
            entry_type=params.get("type", ["all"])[0],
            limit=50,
        )
        payload = [note.__dict__ for note in notes]
        self.respond_json(payload)

    def create_note(self) -> None:
        data = self.read_form()
        try:
            note_id = self.app.repo.create(
                title=data.get("title", ""),
                content=data.get("content", ""),
                entry_type=data.get("entry_type", "note"),
                tags=data.get("tags", ""),
            )
        except ValueError as exc:
            self.respond_html("新增记录", note_form("/notes", error=str(exc)), HTTPStatus.BAD_REQUEST)
            return
        self.redirect(f"/notes/{note_id}")

    def update_note(self, note_id: int) -> None:
        data = self.read_form()
        try:
            self.app.repo.update(
                note_id=note_id,
                title=data.get("title", ""),
                content=data.get("content", ""),
                entry_type=data.get("entry_type", "note"),
                tags=data.get("tags", ""),
            )
        except ValueError as exc:
            self.edit_note(note_id, str(exc))
            return
        except KeyError:
            self.not_found()
            return
        self.redirect(f"/notes/{note_id}")

    def delete_note(self, note_id: int) -> None:
        self.app.repo.delete(note_id)
        self.redirect("/")

    def import_file(self) -> None:
        content_type = self.headers.get("Content-Type", "")
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        if "multipart/form-data" not in content_type:
            self.respond_html("导入失败", '<p class="error">请上传 Markdown 文件。</p>', HTTPStatus.BAD_REQUEST)
            return
        message = BytesParser(policy=default).parsebytes(
            f"Content-Type: {content_type}\r\n\r\n".encode("utf-8") + raw
        )
        for part in message.iter_parts():
            if part.get_param("name", header="content-disposition") == "markdown":
                filename = part.get_filename() or "import.md"
                payload = part.get_payload(decode=True) or b""
                note_id = self.app.import_markdown_file(filename, payload)
                self.redirect(f"/notes/{note_id}")
                return
        self.respond_html("导入失败", '<p class="error">没有找到上传文件。</p>', HTTPStatus.BAD_REQUEST)

    def read_form(self) -> dict[str, str]:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8")
        return {key: values[0] for key, values in parse_qs(body, keep_blank_values=True).items()}

    def static_file(self, path: str) -> None:
        file_path = (STATIC_DIR / path.removeprefix("/static/")).resolve()
        try:
            file_path.relative_to(STATIC_DIR.resolve())
        except ValueError:
            self.not_found()
            return
        if not file_path.is_file():
            self.not_found()
            return
        content = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mimetypes.guess_type(file_path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def respond_html(self, title: str, body: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        content = page(title, body)
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def respond_json(self, payload: object) -> None:
        content = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def redirect(self, location: str) -> None:
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", location)
        self.end_headers()

    def not_found(self) -> None:
        self.respond_html("未找到", '<section class="panel"><h1>404</h1><p>页面不存在。</p></section>', HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args: object) -> None:
        if os.environ.get("NOTES_APP_DEBUG"):
            super().log_message(format, *args)


def run(host: str = "127.0.0.1", port: int = 8000) -> None:
    server = ThreadingHTTPServer((host, port), NotesHandler)
    print(f"Markdown Notes running at http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    run()
