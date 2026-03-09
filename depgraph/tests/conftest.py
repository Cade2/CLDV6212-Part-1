"""Shared fixtures for depgraph tests."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest


def write_file(base: Path, rel: str, content: str) -> Path:
    """Write *content* to *base/rel*, creating parent dirs as needed."""
    target = base / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(textwrap.dedent(content), encoding="utf-8")
    return target


@pytest.fixture()
def tmp_repo(tmp_path: Path) -> Path:
    """Return an empty temporary directory that acts as a repo root."""
    return tmp_path


@pytest.fixture()
def simple_repo(tmp_path: Path) -> Path:
    """
    A/
      main.py        imports utils, helper
      utils.py       imports os (stdlib)
      helper.py      imports utils
    """
    write_file(tmp_path, "main.py", """\
        import utils
        import helper
    """)
    write_file(tmp_path, "utils.py", """\
        import os
        import sys
    """)
    write_file(tmp_path, "helper.py", """\
        import utils
    """)
    return tmp_path


@pytest.fixture()
def circular_repo(tmp_path: Path) -> Path:
    """
    a.py  → b.py → c.py → a.py   (cycle)
    """
    write_file(tmp_path, "a.py", "import b\n")
    write_file(tmp_path, "b.py", "import c\n")
    write_file(tmp_path, "c.py", "import a\n")
    return tmp_path


@pytest.fixture()
def package_repo(tmp_path: Path) -> Path:
    """
    mypkg/
      __init__.py   (empty)
      core.py       relative import from . import util
      util.py       (empty)
    runner.py       imports mypkg
    """
    write_file(tmp_path, "mypkg/__init__.py", "")
    write_file(tmp_path, "mypkg/core.py", "from . import util\n")
    write_file(tmp_path, "mypkg/util.py", "")
    write_file(tmp_path, "runner.py", "import mypkg\n")
    return tmp_path


@pytest.fixture()
def dynamic_import_repo(tmp_path: Path) -> Path:
    """
    loader.py uses __import__ and importlib.import_module dynamically.
    """
    write_file(tmp_path, "loader.py", """\
        import importlib
        mod = __import__('os')
        m2 = importlib.import_module('json')
    """)
    return tmp_path


@pytest.fixture()
def syntax_error_repo(tmp_path: Path) -> Path:
    """
    good.py  – valid
    bad.py   – syntax error (should be skipped gracefully)
    """
    write_file(tmp_path, "good.py", "import os\n")
    write_file(tmp_path, "bad.py", "def f(\n")  # syntax error
    return tmp_path
