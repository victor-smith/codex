from app.markdown import excerpt, render_markdown


def test_render_markdown_common_blocks_and_escape():
    html = render_markdown(
        "# 标题\n\n**重点** 和 *斜体* `code`\n\n- [x] 完成\n- 待办\n\n<script>alert(1)</script>"
    )

    assert "<h1>标题</h1>" in html
    assert "<strong>重点</strong>" in html
    assert "<em>斜体</em>" in html
    assert "<code>code</code>" in html
    assert 'type="checkbox" disabled checked' in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_render_markdown_table_and_code_block():
    html = render_markdown("| A | B |\n| --- | --- |\n| 1 | 2 |\n\n```\n<a>\n```")

    assert "<table>" in html
    assert "<th>A</th>" in html
    assert "<td>2</td>" in html
    assert "&lt;a&gt;" in html


def test_excerpt_compacts_markdown():
    assert excerpt("# 标题\n\n这是一段 **内容**", length=20) == "标题 这是一段 内容"
