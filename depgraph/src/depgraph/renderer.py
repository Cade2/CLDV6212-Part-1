"""ASCII graph renderer and JSON exporter."""

from __future__ import annotations

import json
from collections import defaultdict, deque
from pathlib import Path
from typing import Iterable, Sequence

from .graph import DependencyGraph


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_BOX_H = "─"
_BOX_V = "│"
_BOX_TL = "┌"
_BOX_TR = "┐"
_BOX_BL = "└"
_BOX_BR = "┘"
_ARROW = " ──► "
_BRANCH = "├── "
_LAST = "└── "
_PIPE = "│   "
_SPACE = "    "


def _truncate(s: str, width: int = 60) -> str:
    return s if len(s) <= width else s[: width - 1] + "…"


# ---------------------------------------------------------------------------
# BFS-limited adjacency (respects --depth)
# ---------------------------------------------------------------------------

def _bfs_subgraph(
    graph: DependencyGraph,
    roots: Iterable[str],
    max_depth: int | None,
) -> dict[str, set[str]]:
    """
    Return an adjacency dict limited to *max_depth* hops from *roots*.

    Only edges whose *both* endpoints are repo-local (not stdlib/external) are
    included, mirroring what build_graph already filtered.
    """
    adj: dict[str, set[str]] = defaultdict(set)
    # Track visited nodes (NOT depth) to avoid infinite traversal on cycles.
    # Edges are still collected regardless; depth only limits further expansion.
    visited: set[str] = set()
    queue: deque[tuple[str, int]] = deque()

    for r in roots:
        queue.append((r, 0))

    while queue:
        node, depth = queue.popleft()
        if node in visited:
            continue
        visited.add(node)

        for nbr in graph.adj.get(node, set()):
            adj[node].add(nbr)
            if nbr not in visited and (max_depth is None or depth < max_depth):
                queue.append((nbr, depth + 1))

    return adj


# ---------------------------------------------------------------------------
# ASCII tree
# ---------------------------------------------------------------------------

def render_tree(
    graph: DependencyGraph,
    *,
    depth: int | None = None,
    show_dynamic: bool = True,
) -> str:
    """
    Render the dependency graph as an ASCII tree.

    Each repo-local module is a root of its own sub-tree listing what it
    imports.  The tree is depth-limited when *depth* is given.
    """
    # Only repo-local modules are roots
    local_modules = sorted(
        name
        for name, node in graph.nodes.items()
        if not node.is_stdlib and not node.is_external
    )

    if not local_modules:
        return "(no Python modules found)\n"

    adj = _bfs_subgraph(graph, local_modules, depth)
    lines: list[str] = []

    # Section header
    lines.append(_box_title("Dependency Graph"))
    lines.append("")

    for module in local_modules:
        deps = sorted(adj.get(module, set()))
        lines.append(f"  {module}")
        _render_children(deps, adj, lines, prefix="  ", visited={module}, depth_left=depth)
        lines.append("")

    return "\n".join(lines)


def _render_children(
    children: list[str],
    adj: dict[str, set[str]],
    lines: list[str],
    prefix: str,
    visited: set[str],
    depth_left: int | None,
) -> None:
    for i, child in enumerate(children):
        connector = _LAST if i == len(children) - 1 else _BRANCH
        lines.append(f"{prefix}{connector}{_truncate(child)}")

        if child in visited or (depth_left is not None and depth_left <= 0):
            if child in adj and adj[child]:
                lines.append(f"{prefix}{'    ' if i == len(children) - 1 else _PIPE}... (cycle/depth limit)")
            continue

        next_prefix = prefix + (_SPACE if i == len(children) - 1 else _PIPE)
        grandchildren = sorted(adj.get(child, set()))
        next_depth = None if depth_left is None else depth_left - 1
        _render_children(
            grandchildren,
            adj,
            lines,
            next_prefix,
            visited | {child},
            next_depth,
        )


# ---------------------------------------------------------------------------
# Cycle report
# ---------------------------------------------------------------------------

def render_cycles(cycles: list[list[str]]) -> str:
    if not cycles:
        return _box_title("Circular Dependencies") + "\n  None detected.\n"

    lines: list[str] = [_box_title("Circular Dependencies"), ""]
    lines.append(f"  {len(cycles)} circular dependency chain(s) detected!\n")

    for i, cycle in enumerate(cycles, 1):
        arrow_chain = " → ".join(cycle)
        lines.append(f"  [{i}] {_truncate(arrow_chain, 120)}")

    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Summary stats
# ---------------------------------------------------------------------------

def render_summary(graph: DependencyGraph) -> str:
    local = [n for n in graph.nodes.values() if not n.is_stdlib and not n.is_external]
    stdlib_nodes = [n for n in graph.nodes.values() if n.is_stdlib]
    ext_nodes = [n for n in graph.nodes.values() if n.is_external]
    local_edges = [
        e
        for e in graph.edges
        if not graph.nodes.get(e.target, graph.nodes.get(e.source)).is_stdlib
        and not graph.nodes.get(e.target, graph.nodes.get(e.source)).is_external
    ]
    dynamic_edges = [e for e in graph.edges if e.is_dynamic]

    lines = [_box_title("Summary"), ""]
    lines.append(f"  Local modules   : {len(local)}")
    lines.append(f"  Stdlib imports  : {len(stdlib_nodes)}")
    lines.append(f"  External imports: {len(ext_nodes)}")
    lines.append(f"  Total edges     : {len(graph.edges)}")
    if dynamic_edges:
        lines.append(f"  Dynamic imports : {len(dynamic_edges)}  (⚠ may be incomplete)")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# JSON export
# ---------------------------------------------------------------------------

def export_json(graph: DependencyGraph, output: Path) -> None:
    """Write *graph* to *output* as a JSON file with nodes and edges arrays."""
    data: dict = {
        "nodes": [
            {
                "id": name,
                "path": str(node.path) if node.path else None,
                "is_stdlib": node.is_stdlib,
                "is_external": node.is_external,
            }
            for name, node in sorted(graph.nodes.items())
        ],
        "edges": [
            {
                "source": e.source,
                "target": e.target,
                "is_relative": e.is_relative,
                "is_dynamic": e.is_dynamic,
            }
            for e in graph.edges
        ],
    }
    output.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# Box utility
# ---------------------------------------------------------------------------

def _box_title(title: str) -> str:
    width = len(title) + 4
    top = _BOX_TL + _BOX_H * width + _BOX_TR
    mid = f"{_BOX_V}  {title}  {_BOX_V}"
    bot = _BOX_BL + _BOX_H * width + _BOX_BR
    return f"{top}\n{mid}\n{bot}"
