# depgraph

A CLI tool that analyses a local Python repository and produces an ASCII dependency graph of its modules.

## Features

- Parses all `.py` files using Python's `ast` module (no imports executed)
- Resolves both absolute and relative imports (`from . import x`, `from .. import y`)
- Detects **circular dependencies** via Tarjan's SCC algorithm and reports them clearly
- Renders a visual **ASCII tree** to the terminal
- Exports a `graph.json` with full `nodes` and `edges` arrays via `--json`
- Limits traversal depth with `--depth N`
- Handles edge cases: syntax errors (skipped with a warning), `__init__.py` packages, dynamic imports (`__import__`, `importlib.import_module`)

## Installation

```bash
cd depgraph
pip install -e ".[dev]"   # installs the package + pytest for dev use
```

## Usage

```
depgraph REPO_PATH [options]

positional arguments:
  REPO_PATH           Path to the repository (or any directory with Python files)

options:
  --depth N           Limit traversal to N levels deep (default: unlimited)
  --json FILE         Export the graph to FILE as JSON (e.g. graph.json)
  --include-stdlib    Include standard-library imports in the graph
  --include-external  Include third-party / external imports in the graph
  --no-cycles         Skip circular-dependency detection
  --version           Show version and exit
```

### Examples

```bash
# Analyse current directory
depgraph .

# Limit depth and export JSON
depgraph /path/to/myproject --depth 3 --json graph.json

# Include all imports
depgraph . --include-stdlib --include-external
```

### Sample output

```
Analysing: /path/to/myproject

┌───────────┐
│  Summary  │
└───────────┘

  Local modules   : 4
  Stdlib imports  : 3
  External imports: 1
  Total edges     : 6

┌─────────────────────────┐
│  Circular Dependencies  │
└─────────────────────────┘
  1 circular dependency chain(s) detected!

  [1] a → b → c → a

┌────────────────────┐
│  Dependency Graph  │
└────────────────────┘

  main
  ├── utils
  └── helper
      └── utils
          └── ... (cycle/depth limit)
```

## JSON schema

```json
{
  "nodes": [
    { "id": "mypackage.core", "path": "/abs/path/core.py", "is_stdlib": false, "is_external": false }
  ],
  "edges": [
    { "source": "mypackage.core", "target": "mypackage.util", "is_relative": true, "is_dynamic": false }
  ]
}
```

## Running tests

```bash
pytest
# or with coverage
pytest --cov=depgraph
```

## Project structure

```
depgraph/
├── pyproject.toml
├── README.md
├── src/
│   └── depgraph/
│       ├── __init__.py    # package metadata
│       ├── parser.py      # AST-based import extractor
│       ├── graph.py       # graph data structure + cycle detection
│       ├── renderer.py    # ASCII renderer + JSON exporter
│       └── cli.py         # argparse CLI entry point
└── tests/
    ├── conftest.py        # shared fixtures (temp repos)
    ├── test_parser.py
    ├── test_graph.py
    ├── test_renderer.py
    └── test_cli.py
```
