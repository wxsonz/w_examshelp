"""Check what flake8 and mypy let through: hidden state, unchained raises.

See PY-10 and PY-11 in the Python chapter of the Code Book.
"""

import ast
import sys
from collections.abc import Iterator

MUTABLE = (
    ast.List,
    ast.Dict,
    ast.Set,
    ast.ListComp,
    ast.DictComp,
    ast.SetComp,
)
MAKERS = ("list", "dict", "set", "defaultdict", "deque", "bytearray")
VIEWS = ("Mapping[", "Sequence[", "AbstractSet[", "Collection[")
SKIP = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Lambda,
    ast.ExceptHandler,
)


def is_mutable(node: ast.expr | None) -> bool:
    """Say whether an expression builds a mutable container."""
    if isinstance(node, MUTABLE):
        return True
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in MAKERS
    )


def is_view(annotation: ast.expr) -> bool:
    """Say whether a type is a read-only view, also inside Final[...]."""
    text = ast.unparse(annotation)
    if text.startswith("Final["):
        text = text.removeprefix("Final[")
    return text.startswith(VIEWS)


def handler_body(handler: ast.ExceptHandler) -> Iterator[ast.AST]:
    """Yield the nodes of an except body, not entering defs or handlers."""
    stack: list[ast.AST] = [s for s in handler.body if not isinstance(s, SKIP)]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(
            child
            for child in ast.iter_child_nodes(node)
            if not isinstance(child, SKIP)
        )


def check_file(path: str) -> list[str]:
    """Return one line per problem in this file."""
    with open(path, encoding="utf-8") as file:
        tree = ast.parse(file.read(), path)
    problems = []

    # 1. module-level names bound to a mutable container
    for stmt in tree.body:
        if isinstance(stmt, ast.AnnAssign) and is_view(stmt.annotation):
            continue
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            name = ast.unparse(
                stmt.targets[0]
                if isinstance(stmt, ast.Assign)
                else stmt.target
            )
            if name != "__all__" and is_mutable(stmt.value):
                problems.append(
                    f"{path}:{stmt.lineno}: module-level mutable '{name}'"
                )
    # 2. global statements, mutable defaults, raises without from
    for node in ast.walk(tree):
        if isinstance(node, ast.Global):
            problems.append(f"{path}:{node.lineno}: global statement")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args
            for default in args.defaults + args.kw_defaults:
                if is_mutable(default):
                    problems.append(
                        f"{path}:{node.lineno}: mutable default"
                        f" in '{node.name}'"
                    )
        elif isinstance(node, ast.ExceptHandler):
            for sub in handler_body(node):
                if not isinstance(sub, ast.Raise) or sub.exc is None:
                    continue
                caught = (
                    isinstance(sub.exc, ast.Name) and sub.exc.id == node.name
                )
                if sub.cause is None and not caught:
                    problems.append(
                        f"{path}:{sub.lineno}: raise inside"
                        " except without 'from'"
                    )
    return problems


def main(paths: list[str]) -> int:
    """Check every file named; return 1 if anything was found."""
    problems = [line for path in paths for line in check_file(path)]
    for line in problems:
        print(line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
