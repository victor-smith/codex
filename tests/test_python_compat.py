import ast
from pathlib import Path


def test_app_sources_parse_with_python_310_grammar():
    for path in Path("app").glob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))
