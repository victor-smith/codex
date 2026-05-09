"""Small Markdown renderer used by the notes web app.

The project intentionally avoids third-party dependencies, so this module supports
common Markdown constructs that are useful for notes and journals: headings,
paragraphs, emphasis, links, inline code, fenced code blocks, block quotes,
lists, task lists, horizontal rules, and GitHub-style tables.
"""

from __future__ import annotations

import html
import re
from typing import Iterable


_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
_CODE_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"(?<!\*)\*\*([^*]+)\*\*(?!\*)")
_ITALIC_RE = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)")


def _inline(text: str) -> str:
    """Render inline Markdown after escaping raw HTML."""

    escaped = html.escape(text, quote=True)
    escaped = _CODE_RE.sub(lambda m: f"<code>{m.group(1)}</code>", escaped)
    escaped = _LINK_RE.sub(
        lambda m: (
            f'<a href="{m.group(2)}" target="_blank" rel="noopener noreferrer">'
            f"{m.group(1)}</a>"
        ),
        escaped,
    )
    escaped = _BOLD_RE.sub(r"<strong>\1</strong>", escaped)
    escaped = _ITALIC_RE.sub(r"<em>\1</em>", escaped)
    return escaped


def _is_table_separator(line: str) -> bool:
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell or "") for cell in cells)


def _table_row(line: str, tag: str) -> str:
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    return "<tr>" + "".join(f"<{tag}>{_inline(cell)}</{tag}>" for cell in cells) + "</tr>"


def render_markdown(markdown_text: str) -> str:
    """Convert a practical subset of Markdown to safe HTML."""

    lines = markdown_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    html_lines: list[str] = []
    paragraph: list[str] = []
    in_code = False
    code_buffer: list[str] = []
    list_type: str | None = None
    quote_buffer: list[str] = []
    index = 0

    def flush_paragraph() -> None:
        nonlocal paragraph
        if paragraph:
            html_lines.append(f"<p>{_inline(' '.join(paragraph))}</p>")
            paragraph = []

    def flush_list() -> None:
        nonlocal list_type
        if list_type:
            html_lines.append(f"</{list_type}>")
            list_type = None

    def flush_quote() -> None:
        nonlocal quote_buffer
        if quote_buffer:
            quoted_markdown = "\n".join(quote_buffer)
            html_lines.append(f"<blockquote>{render_markdown(quoted_markdown)}</blockquote>")
            quote_buffer = []

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if stripped.startswith("```"):
            flush_paragraph()
            flush_list()
            flush_quote()
            if in_code:
                html_lines.append(
                    "<pre><code>" + html.escape("\n".join(code_buffer)) + "</code></pre>"
                )
                code_buffer = []
                in_code = False
            else:
                in_code = True
            index += 1
            continue

        if in_code:
            code_buffer.append(line)
            index += 1
            continue

        if not stripped:
            flush_paragraph()
            flush_list()
            flush_quote()
            index += 1
            continue

        if stripped in {"---", "***", "___"}:
            flush_paragraph()
            flush_list()
            flush_quote()
            html_lines.append("<hr>")
            index += 1
            continue

        if stripped.startswith(">"):
            flush_paragraph()
            flush_list()
            quote_buffer.append(stripped[1:].lstrip())
            index += 1
            continue
        flush_quote()

        if "|" in stripped and index + 1 < len(lines) and _is_table_separator(lines[index + 1]):
            flush_paragraph()
            flush_list()
            html_lines.append("<table><thead>" + _table_row(stripped, "th") + "</thead><tbody>")
            index += 2
            while index < len(lines) and "|" in lines[index].strip() and lines[index].strip():
                html_lines.append(_table_row(lines[index], "td"))
                index += 1
            html_lines.append("</tbody></table>")
            continue

        heading = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading:
            flush_paragraph()
            flush_list()
            level = len(heading.group(1))
            html_lines.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
            index += 1
            continue

        unordered = re.match(r"^[-*+]\s+(.+)$", stripped)
        ordered = re.match(r"^\d+[.)]\s+(.+)$", stripped)
        if unordered or ordered:
            flush_paragraph()
            current_type = "ul" if unordered else "ol"
            if list_type != current_type:
                flush_list()
                html_lines.append(f"<{current_type}>")
                list_type = current_type
            item = (unordered or ordered).group(1)
            task = re.match(r"^\[([ xX])\]\s+(.+)$", item)
            if task:
                checked = " checked" if task.group(1).lower() == "x" else ""
                html_lines.append(
                    f'<li class="task"><input type="checkbox" disabled{checked}> {_inline(task.group(2))}</li>'
                )
            else:
                html_lines.append(f"<li>{_inline(item)}</li>")
            index += 1
            continue

        flush_list()
        paragraph.append(stripped)
        index += 1

    if in_code:
        html_lines.append("<pre><code>" + html.escape("\n".join(code_buffer)) + "</code></pre>")
    flush_paragraph()
    flush_list()
    flush_quote()
    return "\n".join(html_lines)


def excerpt(markdown_text: str, length: int = 180) -> str:
    """Return a compact plain-text excerpt for list pages."""

    text = re.sub(r"```.*?```", " ", markdown_text, flags=re.S)
    text = re.sub(r"[#>*_`\[\]()]", "", text)
    text = " ".join(text.split())
    return text if len(text) <= length else text[: length - 1].rstrip() + "…"
