"""AST-based import parser for Python source files."""

from __future__ import annotations

import ast
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator


@dataclass
class ImportInfo:
    """A single resolved import found in a source file."""

    source_module: str       # dotted module path of the file being parsed
    imported_module: str     # dotted module path of what is imported
    is_relative: bool = False
    lineno: int = 0
    is_dynamic: bool = False # True when found inside a non-module-level scope


# Modules that ship with CPython – used to tag stdlib imports.
_STDLIB_NAMES: frozenset[str] = frozenset(sys.stdlib_module_names)  # Python 3.10+


def _is_stdlib(name: str) -> bool:
    top = name.split(".")[0]
    return top in _STDLIB_NAMES


def _dotted_path(file: Path, root: Path) -> str:
    """Convert an absolute *file* path to a dotted module name relative to *root*."""
    rel = file.relative_to(root)
    parts = list(rel.parts)
    if parts[-1] == "__init__.py":
        parts = parts[:-1]
    else:
        parts[-1] = parts[-1].removesuffix(".py")
    return ".".join(parts)


def _resolve_relative(base_module: str, level: int, name: str | None) -> str:
    """Resolve a relative import to an absolute dotted module name.

    level=1 means "same package" (strip the module name, keep the package).
    level=2 means "parent package" (strip module name + one package level), etc.

    Examples
    --------
    pkg.core, level=1, name="util"  →  pkg.util
    pkg.sub.mod, level=2, name="base"  →  pkg.base
    pkg.core, level=1, name=None  →  pkg
    """
    parts = base_module.split(".")
    # Strip *level* parts from the right (the module itself counts as one level)
    anchor = parts[:-level] if level <= len(parts) else []
    if name:
        anchor.append(name)
    return ".".join(anchor) if anchor else name or ""


class _ImportVisitor(ast.NodeVisitor):
    """Walk an AST and collect every import statement."""

    def __init__(self, module_name: str) -> None:
        self.module_name = module_name
        self.imports: list[ImportInfo] = []
        self._depth = 0  # nesting depth (0 = module level)

    # ------------------------------------------------------------------ helpers
    def _at_module_level(self) -> bool:
        return self._depth == 0

    # ---------------------------------------------------------------- visitors
    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._depth += 1
        self.generic_visit(node)
        self._depth -= 1

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._depth += 1
        self.generic_visit(node)
        self._depth -= 1

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.append(
                ImportInfo(
                    source_module=self.module_name,
                    imported_module=alias.name,
                    is_relative=False,
                    lineno=node.lineno,
                    is_dynamic=not self._at_module_level(),
                )
            )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        level = node.level or 0
        module = node.module  # dotted module fragment; None for bare "from . import x"

        if level > 0:
            # Relative import.
            if module:
                # e.g. "from .sub import foo" → record the whole submodule
                resolved = _resolve_relative(self.module_name, level, module)
                self.imports.append(
                    ImportInfo(
                        source_module=self.module_name,
                        imported_module=resolved,
                        is_relative=True,
                        lineno=node.lineno,
                        is_dynamic=not self._at_module_level(),
                    )
                )
            else:
                # e.g. "from . import util, helper" – each alias is a sibling
                package = _resolve_relative(self.module_name, level, None)
                for alias in node.names:
                    target = f"{package}.{alias.name}" if package else alias.name
                    self.imports.append(
                        ImportInfo(
                            source_module=self.module_name,
                            imported_module=target,
                            is_relative=True,
                            lineno=node.lineno,
                            is_dynamic=not self._at_module_level(),
                        )
                    )
        else:
            if module:
                self.imports.append(
                    ImportInfo(
                        source_module=self.module_name,
                        imported_module=module,
                        is_relative=False,
                        lineno=node.lineno,
                        is_dynamic=not self._at_module_level(),
                    )
                )

    # Detect __import__() and importlib.import_module() calls
    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        is_dyn = False

        if isinstance(func, ast.Name) and func.id == "__import__":
            is_dyn = True
        elif isinstance(func, ast.Attribute) and func.attr == "import_module":
            is_dyn = True

        if is_dyn and node.args:
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                self.imports.append(
                    ImportInfo(
                        source_module=self.module_name,
                        imported_module=first.value,
                        is_relative=False,
                        lineno=node.lineno,
                        is_dynamic=True,
                    )
                )

        self.generic_visit(node)


def parse_file(file: Path, root: Path) -> list[ImportInfo]:
    """
    Parse *file* and return all imports found.

    Returns an empty list (with a warning printed) when the file cannot be
    parsed (syntax error, encoding issue, etc.).
    """
    try:
        source = file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"[depgraph] warning: cannot read {file}: {exc}", file=sys.stderr)
        return []

    try:
        tree = ast.parse(source, filename=str(file))
    except SyntaxError as exc:
        print(
            f"[depgraph] warning: syntax error in {file}: {exc}", file=sys.stderr
        )
        return []

    module_name = _dotted_path(file, root)
    visitor = _ImportVisitor(module_name)
    visitor.visit(tree)
    return visitor.imports


def collect_python_files(repo_root: Path) -> Iterator[Path]:
    """Yield every *.py* file beneath *repo_root*, skipping hidden dirs."""
    for dirpath, dirnames, filenames in os.walk(repo_root):
        # Skip hidden directories (e.g. .git, .venv) and __pycache__
        dirnames[:] = [
            d
            for d in dirnames
            if not d.startswith(".") and d != "__pycache__"
        ]
        for fname in filenames:
            if fname.endswith(".py"):
                yield Path(dirpath) / fname


def is_stdlib(name: str) -> bool:
    return _is_stdlib(name)
