"""Tests for depgraph.parser – AST import extraction."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from depgraph.parser import _dotted_path, _resolve_relative, is_stdlib, parse_file


# ---------------------------------------------------------------------------
# _dotted_path
# ---------------------------------------------------------------------------

def test_dotted_path_simple_file(tmp_path: Path) -> None:
    f = tmp_path / "mymodule.py"
    f.touch()
    assert _dotted_path(f, tmp_path) == "mymodule"


def test_dotted_path_nested_file(tmp_path: Path) -> None:
    (tmp_path / "pkg" / "sub").mkdir(parents=True)
    f = tmp_path / "pkg" / "sub" / "mod.py"
    f.touch()
    assert _dotted_path(f, tmp_path) == "pkg.sub.mod"


def test_dotted_path_init(tmp_path: Path) -> None:
    (tmp_path / "mypkg").mkdir()
    f = tmp_path / "mypkg" / "__init__.py"
    f.touch()
    # __init__.py → package name only
    assert _dotted_path(f, tmp_path) == "mypkg"


# ---------------------------------------------------------------------------
# _resolve_relative
# ---------------------------------------------------------------------------

def test_resolve_relative_same_package() -> None:
    # from . import sibling  inside pkg.core
    assert _resolve_relative("pkg.core", 1, "sibling") == "pkg.sibling"


def test_resolve_relative_parent_package() -> None:
    # from .. import base  inside pkg.sub.mod
    assert _resolve_relative("pkg.sub.mod", 2, "base") == "pkg.base"


def test_resolve_relative_no_name() -> None:
    # from . import  (name is None)
    result = _resolve_relative("pkg.core", 1, None)
    assert result == "pkg"


# ---------------------------------------------------------------------------
# is_stdlib
# ---------------------------------------------------------------------------

def test_is_stdlib_known_modules() -> None:
    assert is_stdlib("os")
    assert is_stdlib("sys")
    assert is_stdlib("json")
    assert is_stdlib("collections")
    assert is_stdlib("pathlib")


def test_is_stdlib_not_stdlib() -> None:
    assert not is_stdlib("requests")
    assert not is_stdlib("numpy")
    assert not is_stdlib("mypackage")


# ---------------------------------------------------------------------------
# parse_file – import extraction
# ---------------------------------------------------------------------------

def test_parse_file_absolute_import(tmp_path: Path) -> None:
    f = tmp_path / "mod.py"
    f.write_text("import os\nimport sys\n")
    imports = parse_file(f, tmp_path)
    targets = {i.imported_module for i in imports}
    assert "os" in targets
    assert "sys" in targets
    assert all(not i.is_relative for i in imports)


def test_parse_file_from_import(tmp_path: Path) -> None:
    f = tmp_path / "mod.py"
    f.write_text("from pathlib import Path\n")
    imports = parse_file(f, tmp_path)
    assert len(imports) == 1
    assert imports[0].imported_module == "pathlib"
    assert not imports[0].is_relative


def test_parse_file_relative_import(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    f = tmp_path / "pkg" / "core.py"
    f.write_text("from . import util\n")
    imports = parse_file(f, tmp_path)
    assert len(imports) == 1
    assert imports[0].is_relative
    assert imports[0].imported_module == "pkg.util"


def test_parse_file_dynamic_import(tmp_path: Path) -> None:
    f = tmp_path / "loader.py"
    f.write_text("import importlib\nm = importlib.import_module('json')\n")
    imports = parse_file(f, tmp_path)
    dynamic = [i for i in imports if i.is_dynamic]
    assert any(i.imported_module == "json" for i in dynamic)


def test_parse_file_syntax_error_returns_empty(tmp_path: Path, capsys) -> None:
    f = tmp_path / "broken.py"
    f.write_text("def f(\n")  # syntax error
    imports = parse_file(f, tmp_path)
    assert imports == []
    captured = capsys.readouterr()
    assert "syntax error" in captured.err.lower() or "warning" in captured.err.lower()


def test_parse_file_nested_import_marked_dynamic(tmp_path: Path) -> None:
    f = tmp_path / "mod.py"
    f.write_text(textwrap.dedent("""\
        def setup():
            import json
    """))
    imports = parse_file(f, tmp_path)
    assert imports
    assert all(i.is_dynamic for i in imports if i.imported_module == "json")
