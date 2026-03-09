"""Tests for depgraph.graph – graph building and cycle detection."""

from __future__ import annotations

from pathlib import Path

import pytest

from depgraph.graph import DependencyGraph, Edge, Node, build_graph


# ---------------------------------------------------------------------------
# DependencyGraph primitives
# ---------------------------------------------------------------------------

def test_add_node_and_lookup() -> None:
    g = DependencyGraph()
    n = Node(name="mymod")
    g.add_node(n)
    assert "mymod" in g.nodes
    assert g.nodes["mymod"] is n


def test_add_node_dedup() -> None:
    g = DependencyGraph()
    g.add_node(Node(name="mymod"))
    g.add_node(Node(name="mymod"))  # duplicate – should be ignored
    assert len(g.nodes) == 1


def test_add_edge_updates_adjacency() -> None:
    g = DependencyGraph()
    g.add_node(Node(name="a"))
    g.add_node(Node(name="b"))
    g.add_edge(Edge(source="a", target="b"))
    assert "b" in g.successors("a")
    assert "a" in g.predecessors("b")


def test_reachable_from_simple_chain() -> None:
    g = DependencyGraph()
    for n in "abcd":
        g.add_node(Node(name=n))
    for src, tgt in [("a", "b"), ("b", "c"), ("c", "d")]:
        g.add_edge(Edge(source=src, target=tgt))
    reachable = g.reachable_from("a")
    assert reachable == {"b", "c", "d"}


def test_reachable_from_with_depth_limit() -> None:
    g = DependencyGraph()
    for n in "abcd":
        g.add_node(Node(name=n))
    for src, tgt in [("a", "b"), ("b", "c"), ("c", "d")]:
        g.add_edge(Edge(source=src, target=tgt))
    reachable = g.reachable_from("a", max_depth=2)
    assert "b" in reachable
    assert "c" in reachable
    assert "d" not in reachable


# ---------------------------------------------------------------------------
# Cycle detection
# ---------------------------------------------------------------------------

def test_detect_cycles_no_cycles() -> None:
    g = DependencyGraph()
    for n in "abc":
        g.add_node(Node(name=n))
    g.add_edge(Edge(source="a", target="b"))
    g.add_edge(Edge(source="b", target="c"))
    assert g.detect_cycles() == []


def test_detect_cycles_simple_cycle(circular_repo: Path) -> None:
    graph = build_graph(circular_repo)
    cycles = graph.detect_cycles()
    assert len(cycles) >= 1
    # Each cycle path should close back to the start node
    for cycle in cycles:
        assert cycle[0] == cycle[-1]


def test_detect_cycles_self_loop() -> None:
    g = DependencyGraph()
    g.add_node(Node(name="x"))
    g.add_edge(Edge(source="x", target="x"))
    # Self-loop is a degenerate cycle; detect_cycles may or may not report it.
    # The important thing is that it doesn't crash.
    _ = g.detect_cycles()


# ---------------------------------------------------------------------------
# build_graph integration
# ---------------------------------------------------------------------------

def test_build_graph_simple_repo(simple_repo: Path) -> None:
    graph = build_graph(simple_repo)
    local = {n for n, node in graph.nodes.items() if not node.is_stdlib and not node.is_external}
    assert "main" in local
    assert "utils" in local
    assert "helper" in local


def test_build_graph_excludes_stdlib_by_default(simple_repo: Path) -> None:
    graph = build_graph(simple_repo)
    # os and sys are stdlib; they should be nodes but not have edges TO them
    edge_targets = {e.target for e in graph.edges}
    assert "os" not in edge_targets
    assert "sys" not in edge_targets


def test_build_graph_includes_stdlib_when_requested(simple_repo: Path) -> None:
    graph = build_graph(simple_repo, include_stdlib=True)
    edge_targets = {e.target for e in graph.edges}
    assert "os" in edge_targets or "sys" in edge_targets


def test_build_graph_package_relative_imports(package_repo: Path) -> None:
    graph = build_graph(package_repo)
    # mypkg.core should import mypkg.util via relative import
    relative_edges = [e for e in graph.edges if e.is_relative]
    targets = {e.target for e in relative_edges}
    assert any("util" in t for t in targets)


def test_build_graph_empty_directory(tmp_path: Path) -> None:
    graph = build_graph(tmp_path)
    assert len(graph.nodes) == 0
    assert len(graph.edges) == 0


def test_build_graph_syntax_error_file_skipped(syntax_error_repo: Path, capsys) -> None:
    """Files with syntax errors should be skipped without crashing."""
    graph = build_graph(syntax_error_repo)
    # 'good' module should still be present
    local = {n for n, node in graph.nodes.items() if not node.is_stdlib and not node.is_external}
    assert "good" in local


def test_build_graph_depth_does_not_crash(simple_repo: Path) -> None:
    """Providing a depth parameter must not raise."""
    graph = build_graph(simple_repo, depth=1)
    assert graph is not None


def test_build_graph_dynamic_imports_flagged(dynamic_import_repo: Path) -> None:
    graph = build_graph(dynamic_import_repo, include_stdlib=True)
    dynamic = [e for e in graph.edges if e.is_dynamic]
    # importlib.import_module('json') should be detected as dynamic
    assert any(e.target == "json" for e in dynamic)
