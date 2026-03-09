"""Tests for depgraph.renderer – ASCII output and JSON export."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from depgraph.graph import DependencyGraph, Edge, Node, build_graph
from depgraph.renderer import export_json, render_cycles, render_summary, render_tree


# ---------------------------------------------------------------------------
# render_tree
# ---------------------------------------------------------------------------

def test_render_tree_contains_module_names(simple_repo: Path) -> None:
    graph = build_graph(simple_repo)
    output = render_tree(graph)
    assert "main" in output
    assert "utils" in output
    assert "helper" in output


def test_render_tree_empty_graph() -> None:
    graph = DependencyGraph()
    output = render_tree(graph)
    assert "no python modules" in output.lower()


def test_render_tree_depth_one(simple_repo: Path) -> None:
    """Depth=1 means only direct deps are shown; no grand-children."""
    graph = build_graph(simple_repo)
    output = render_tree(graph, depth=1)
    # The tree should still render without errors
    assert "main" in output


def test_render_tree_shows_dependency_graph_header(simple_repo: Path) -> None:
    graph = build_graph(simple_repo)
    output = render_tree(graph)
    assert "Dependency Graph" in output


# ---------------------------------------------------------------------------
# render_cycles
# ---------------------------------------------------------------------------

def test_render_cycles_none() -> None:
    output = render_cycles([])
    assert "None detected" in output
    assert "Circular" in output


def test_render_cycles_reports_chain(circular_repo: Path) -> None:
    graph = build_graph(circular_repo)
    cycles = graph.detect_cycles()
    output = render_cycles(cycles)
    assert "circular dependency" in output.lower() or "detected" in output.lower()
    # At least one module name should appear
    assert any(name in output for name in ("a", "b", "c"))


def test_render_cycles_count_in_output() -> None:
    cycle = [["x", "y", "x"]]
    output = render_cycles(cycle)
    assert "1" in output


# ---------------------------------------------------------------------------
# render_summary
# ---------------------------------------------------------------------------

def test_render_summary_counts(simple_repo: Path) -> None:
    graph = build_graph(simple_repo)
    output = render_summary(graph)
    assert "Local modules" in output
    assert "3" in output  # main, utils, helper


# ---------------------------------------------------------------------------
# export_json
# ---------------------------------------------------------------------------

def test_export_json_structure(simple_repo: Path, tmp_path: Path) -> None:
    graph = build_graph(simple_repo)
    out = tmp_path / "graph.json"
    export_json(graph, out)

    assert out.exists()
    data = json.loads(out.read_text())
    assert "nodes" in data
    assert "edges" in data
    assert isinstance(data["nodes"], list)
    assert isinstance(data["edges"], list)


def test_export_json_node_fields(simple_repo: Path, tmp_path: Path) -> None:
    graph = build_graph(simple_repo)
    out = tmp_path / "graph.json"
    export_json(graph, out)
    data = json.loads(out.read_text())

    for node in data["nodes"]:
        assert "id" in node
        assert "is_stdlib" in node
        assert "is_external" in node


def test_export_json_edge_fields(simple_repo: Path, tmp_path: Path) -> None:
    graph = build_graph(simple_repo)
    out = tmp_path / "graph.json"
    export_json(graph, out)
    data = json.loads(out.read_text())

    for edge in data["edges"]:
        assert "source" in edge
        assert "target" in edge
        assert "is_relative" in edge
        assert "is_dynamic" in edge


def test_export_json_local_modules_present(simple_repo: Path, tmp_path: Path) -> None:
    graph = build_graph(simple_repo)
    out = tmp_path / "graph.json"
    export_json(graph, out)
    data = json.loads(out.read_text())

    node_ids = {n["id"] for n in data["nodes"]}
    assert "main" in node_ids
    assert "utils" in node_ids
    assert "helper" in node_ids
