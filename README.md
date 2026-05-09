# Markdown Notes

一个零第三方运行时依赖的 SQLite 网页应用，用于写笔记、写日志、搜索记录并展示 Markdown 文件。

## 功能

- 写笔记和日志，正文采用 Markdown 风格。
- SQLite 本地持久化，包含 FTS5 全文搜索索引。
- 支持按关键词与类型查询，支持记录展示、新增、编辑和删除。
- 支持将 Markdown 文件上传导入为笔记，并保存到 `data/markdown_files`。
- 支持浏览并渲染 `data/markdown_files` 目录中的 `.md` 文件。
- 提供 `GET /api/notes?q=关键词&type=note|journal|all` JSON 查询接口。
- 内置安全的轻量 Markdown 渲染器，会转义原始 HTML。

## 快速开始

```bash
python -m app.server
```

然后访问 <http://127.0.0.1:8000>。

默认数据库文件为 `data/notes.sqlite3`。你也可以把 `.md` 文件放在 `data/markdown_files` 后通过网页中的“Markdown 文件”页面查看。

## 页面与接口

- `/`：记录列表、统计与搜索。
- `/notes/new`：新增笔记或日志。
- `/notes/{id}`：查看 Markdown 渲染后的记录。
- `/notes/{id}/edit`：编辑记录。
- `/files`：Markdown 文件列表、预览与上传导入。
- `/api/notes`：JSON 查询接口。

## 测试

```bash
pytest
```

## 项目结构

```text
app/
  db.py          # SQLite schema、FTS5 索引与数据访问层
  markdown.py    # 轻量 Markdown 渲染器
  server.py      # stdlib HTTP 网页应用
static/
  style.css      # 页面样式
tests/           # 单元测试
```
