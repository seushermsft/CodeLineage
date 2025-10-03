from __future__ import annotations

from typing import Callable, Iterable, List, Optional, Tuple

import libcst as cst

GuardGetter = Callable[[cst.CSTNode], Optional[cst.CSTNode]]


_GUARD_TYPES = (
    cst.If,
    cst.Else,
    cst.For,
    cst.While,
    cst.Try,
    cst.ExceptHandler,
    cst.With,
)


def gather_guard_nodes(node: cst.CSTNode, get_parent: GuardGetter) -> Tuple[cst.CSTNode, ...]:
    guards: List[cst.CSTNode] = []
    current = node
    visited: set[int] = set()
    while True:
        parent = get_parent(current)
        if parent is None:
            break
        if isinstance(parent, _GUARD_TYPES):
            identifier = id(parent)
            if identifier not in visited:
                guards.append(parent)
                visited.add(identifier)
        current = parent
    return tuple(guards)
