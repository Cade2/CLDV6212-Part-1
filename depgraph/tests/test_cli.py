"""Tests for depgraph.cli – end-to-end CLI behaviour."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from depgraph.cli import main


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def run(args: list[str]) -> int:
    return main(args)


# ---------------------------------------------------------------------------
# Basic invocation
# ---------------------------------------------------------------------------

def test_cli_exits_zero_no_cycles(simple_repo: Path) -> None:
    code = run([str(simple_repo)])
    assert code == 0


def test_cli_exits_nonzero_with_cycles(circular_repo: Path) -> None:
    code = run([str(circular_repo)])
    assert code != 0


def test_cli_invalid_path_exits_nonzero(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist"
    code = run([str(missing)])
    assert code == 1


def test_cli_empty_dir_exits_zero(tmp_path: Path) -> None:
    code = run([str(tmp_path)])
    assert code == 0


# ---------------------------------------------------------------------------
# --depth flag
# ---------------------------------------------------------------------------

def test_cli_depth_flag_accepted(simple_repo: Path) -> None:
    code = run([str(simple_repo), "--depth", "2"])
    assert code == 0


def test_cli_depth_zero(simple_repo: Path) -> None:
    """--depth 0 should still run without error."""
    code = run([str(simple_repo), "--depth", "0"])
    assert code == 0


# ---------------------------------------------------------------------------
# --json flag
# ---------------------------------------------------------------------------

def test_cli_json_export_creates_file(simple_repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "graph.json"
    code = run([str(simple_repo), "--json", str(out)])
    assert code == 0
    assert out.exists()


def test_cli_json_export_valid_json(simple_repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "graph.json"
    run([str(simple_repo), "--json", str(out)])
    data = json.loads(out.read_text())
    assert "nodes" in data and "edges" in data


# ---------------------------------------------------------------------------
# --include-stdlib / --include-external
# ---------------------------------------------------------------------------

def test_cli_include_stdlib(simple_repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "graph.json"
    run([str(simple_repo), "--include-stdlib", "--json", str(out)])
    data = json.loads(out.read_text())
    stdlib_nodes = [n for n in data["nodes"] if n["is_stdlib"]]
    assert len(stdlib_nodes) > 0


# ---------------------------------------------------------------------------
# --no-cycles
# ---------------------------------------------------------------------------

def test_cli_no_cycles_flag(circular_repo: Path) -> None:
    """--no-cycles skips detection; exit 0 even for circular repos."""
    code = run([str(circular_repo), "--no-cycles"])
    assert code == 0


# ---------------------------------------------------------------------------
# Package with __init__.py
# ---------------------------------------------------------------------------

def test_cli_package_repo(package_repo: Path) -> None:
    code = run([str(package_repo)])
    assert code == 0


# ---------------------------------------------------------------------------
# Syntax error files (graceful degradation)
# ---------------------------------------------------------------------------

def test_cli_syntax_error_file_no_crash(syntax_error_repo: Path) -> None:
    code = run([str(syntax_error_repo)])
    # Should complete without raising an exception
    assert isinstance(code, int)
