"""Command-line interface for depgraph."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .graph import build_graph
from .renderer import export_json, render_cycles, render_summary, render_tree


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="depgraph",
        description=(
            "Analyse a local Git/Python repository and visualise its "
            "module dependency graph."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  depgraph /path/to/myproject
  depgraph . --depth 3
  depgraph /path/to/myproject --json graph.json
  depgraph . --include-stdlib --include-external
        """,
    )

    parser.add_argument(
        "repo",
        metavar="REPO_PATH",
        type=Path,
        help="Path to the repository (or any directory containing Python files).",
    )
    parser.add_argument(
        "--depth",
        metavar="N",
        type=int,
        default=None,
        help="Limit traversal to N levels deep (default: unlimited).",
    )
    parser.add_argument(
        "--json",
        metavar="FILE",
        dest="json_output",
        type=Path,
        default=None,
        help="Export the graph as JSON to FILE (e.g. graph.json).",
    )
    parser.add_argument(
        "--include-stdlib",
        action="store_true",
        default=False,
        help="Include standard-library imports in the graph.",
    )
    parser.add_argument(
        "--include-external",
        action="store_true",
        default=False,
        help="Include third-party / external imports in the graph.",
    )
    parser.add_argument(
        "--no-cycles",
        action="store_true",
        default=False,
        help="Skip circular-dependency detection (faster on very large repos).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 0.1.0",
    )

    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:  # noqa: D401
    """Entry point – returns an exit code."""
    args = _parse_args(argv)

    repo_path: Path = args.repo.resolve()

    # Validate the path
    if not repo_path.exists():
        print(
            f"depgraph: error: path does not exist: {repo_path}", file=sys.stderr
        )
        return 1
    if not repo_path.is_dir():
        print(
            f"depgraph: error: path is not a directory: {repo_path}", file=sys.stderr
        )
        return 1

    print(f"Analysing: {repo_path}\n")

    # Build the graph
    graph = build_graph(
        repo_path,
        include_stdlib=args.include_stdlib,
        include_external=args.include_external,
        depth=args.depth,
    )

    if not graph.nodes:
        print("No Python files found in the specified path.")
        return 0

    # Cycle detection
    cycles: list[list[str]] = []
    if not args.no_cycles:
        cycles = graph.detect_cycles()

    # ── Output ──────────────────────────────────────────────────────────────
    print(render_summary(graph))
    print(render_cycles(cycles))
    print(render_tree(graph, depth=args.depth))

    # JSON export
    if args.json_output:
        export_json(graph, args.json_output)
        print(f"Graph exported to: {args.json_output}")

    return 1 if cycles else 0


if __name__ == "__main__":
    sys.exit(main())
