"""Dependency graph data structure and algorithms."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Generator, Iterable

from .parser import ImportInfo, collect_python_files, is_stdlib, parse_file


@dataclass
class Node:
    name: str                    # dotted module name
    path: Path | None = None     # absolute path on disk (None = external/stdlib)
    is_stdlib: bool = False
    is_external: bool = False    # third-party, not found in the repo


@dataclass
class Edge:
    source: str
    target: str
    is_relative: bool = False
    is_dynamic: bool = False


@dataclass
class DependencyGraph:
    nodes: dict[str, Node] = field(default_factory=dict)
    edges: list[Edge] = field(default_factory=list)
    # adjacency list: source → set of targets
    adj: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    # reverse adjacency: target → set of sources
    radj: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))

    # ---------------------------------------------------------------- mutation
    def add_node(self, node: Node) -> None:
        if node.name not in self.nodes:
            self.nodes[node.name] = node

    def add_edge(self, edge: Edge) -> None:
        self.edges.append(edge)
        self.adj[edge.source].add(edge.target)
        self.radj[edge.target].add(edge.source)

    # ---------------------------------------------------------------- queries
    def successors(self, node: str) -> set[str]:
        return self.adj.get(node, set())

    def predecessors(self, node: str) -> set[str]:
        return self.radj.get(node, set())

    def reachable_from(self, start: str, max_depth: int | None = None) -> set[str]:
        """BFS to find all nodes reachable from *start*."""
        visited: set[str] = set()
        queue: deque[tuple[str, int]] = deque([(start, 0)])
        while queue:
            current, depth = queue.popleft()
            if current in visited:
                continue
            visited.add(current)
            if max_depth is not None and depth >= max_depth:
                continue
            for nxt in self.adj.get(current, set()):
                if nxt not in visited:
                    queue.append((nxt, depth + 1))
        return visited - {start}

    def detect_cycles(self) -> list[list[str]]:
        """
        Return all simple cycles using Johnson's algorithm (DFS-based SCC).

        For typical repo sizes this is efficient enough.  We first find
        strongly-connected components via Tarjan's algorithm, then extract one
        representative cycle per non-trivial SCC.
        """
        return list(_find_cycles(self.adj))


# ---------------------------------------------------------------------------
# Cycle detection – Tarjan's SCC + path reconstruction
# ---------------------------------------------------------------------------

def _find_cycles(adj: dict[str, set[str]]) -> Generator[list[str], None, None]:
    """Yield one representative cycle per SCC with ≥ 2 nodes."""
    index_counter = [0]
    stack: list[str] = []
    on_stack: set[str] = set()
    index: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    all_nodes = set(adj.keys()) | {t for targets in adj.values() for t in targets}

    def strongconnect(v: str) -> Generator[list[str], None, None]:
        index[v] = index_counter[0]
        lowlink[v] = index_counter[0]
        index_counter[0] += 1
        stack.append(v)
        on_stack.add(v)

        for w in adj.get(v, set()):
            if w not in index:
                yield from strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], index[w])

        if lowlink[v] == index[v]:
            scc: list[str] = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                scc.append(w)
                if w == v:
                    break
            if len(scc) > 1:
                # Reconstruct a cycle path through the SCC
                scc_set = set(scc)
                cycle = _cycle_in_scc(scc, scc_set, adj)
                if cycle:
                    yield cycle

    # Iterative Tarjan to avoid Python recursion limit on deep graphs
    # (simple recursive version is used here; wrap with sys.setrecursionlimit
    #  or convert to iterative if needed for very large repos)
    import sys
    old_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old_limit, len(all_nodes) * 4 + 100))
    try:
        for node in all_nodes:
            if node not in index:
                yield from strongconnect(node)
    finally:
        sys.setrecursionlimit(old_limit)


def _cycle_in_scc(
    scc: list[str], scc_set: set[str], adj: dict[str, set[str]]
) -> list[str] | None:
    """DFS inside the SCC to find and return one cycle."""
    start = scc[0]
    visited: set[str] = set()
    path: list[str] = []

    def dfs(v: str) -> bool:
        if v in visited:
            return False
        visited.add(v)
        path.append(v)
        for w in adj.get(v, set()):
            if w not in scc_set:
                continue
            if w == start and len(path) > 1:
                path.append(start)
                return True
            if dfs(w):
                return True
        path.pop()
        return False

    if dfs(start):
        return path
    return None


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------

def build_graph(
    repo_root: Path,
    *,
    include_stdlib: bool = False,
    include_external: bool = False,
    depth: int | None = None,
) -> DependencyGraph:
    """
    Walk *repo_root*, parse every Python file, and return a DependencyGraph.

    Parameters
    ----------
    repo_root:
        Root directory to scan.
    include_stdlib:
        When False (default) stdlib imports are recorded as nodes but not
        further traversed (they're marked ``is_stdlib=True``).
    include_external:
        When False (default) packages not found in the repo are marked
        ``is_external=True``.
    depth:
        Maximum edge-traversal depth from each root node.  ``None`` means
        unlimited.
    """
    repo_root = repo_root.resolve()

    # Discover all Python files and build a module→path map
    module_map: dict[str, Path] = {}
    for pyfile in collect_python_files(repo_root):
        from .parser import _dotted_path
        mname = _dotted_path(pyfile, repo_root)
        module_map[mname] = pyfile

    graph = DependencyGraph()

    # Add a node for every file in the repo
    for mname, mpath in module_map.items():
        graph.add_node(Node(name=mname, path=mpath))

    # Parse imports
    all_imports: list[ImportInfo] = []
    for mname, mpath in module_map.items():
        imports = parse_file(mpath, repo_root)
        all_imports.extend(imports)

    # Apply depth limit: only keep imports reachable within *depth* hops
    # from any repo-local root.  For simplicity we add all edges first,
    # then prune during rendering (depth is exposed to the renderer/CLI).
    # Edges are added unconditionally here.
    for imp in all_imports:
        target = imp.imported_module
        if not target:
            continue

        # Classify the target
        if target not in graph.nodes:
            if is_stdlib(target) or is_stdlib(target.split(".")[0]):
                node = Node(name=target, is_stdlib=True)
            else:
                # Check if a prefix of the dotted name exists in the repo
                found_in_repo = any(
                    target == m or target.startswith(m + ".") or m.startswith(target + ".")
                    for m in module_map
                )
                node = Node(
                    name=target,
                    path=module_map.get(target),
                    is_external=not found_in_repo,
                )
            graph.add_node(node)

        # Skip stdlib/external edges unless explicitly requested
        tnode = graph.nodes[target]
        if tnode.is_stdlib and not include_stdlib:
            continue
        if tnode.is_external and not include_external:
            continue

        if imp.source_module != target:
            graph.add_edge(
                Edge(
                    source=imp.source_module,
                    target=target,
                    is_relative=imp.is_relative,
                    is_dynamic=imp.is_dynamic,
                )
            )

    return graph
