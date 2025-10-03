from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Set, TextIO, Tuple

from .edge_models import EdgeRecord, NodeRecord


_EDGE_LABELS = {
    "REFERENCE": "reference",
    "ASSIGNMENT": "assignment",
    "FUNCTION_CALL": "function call",
    "FUNCTION_DEFINITION": "function definition",
    "RETURN": "return",
    "RETURN_VALUE": "return value",
    "PARAMETER": "parameter",
    "INVOCATION": "invocation",
}


def _normalize_snippet(snippet: str, max_length: int = 80) -> str:
    collapsed = " ".join(snippet.split())
    if len(collapsed) <= max_length:
        return collapsed
    return f"{collapsed[: max_length - 1]}…"


def _format_node(node: NodeRecord) -> str:
    parts: List[str] = [node.label]
    module = node.attributes.get("module")
    if node.span:
        location = f"{Path(node.span.path).name}:{node.span.start_line}"
    elif module:
        location = str(module)
    else:
        location = "?"
    parts.append(f"({location})")
    snippet = node.attributes.get("snippet")
    if isinstance(snippet, str) and snippet.strip():
        parts.append(f"{_normalize_snippet(snippet)}")
    return " ".join(parts)


def _edge_label(edge_type: str) -> str:
    return _EDGE_LABELS.get(edge_type, edge_type.lower().replace("_", " "))


def _build_adjacency(edges: Iterable[EdgeRecord]) -> Dict[str, List[Tuple[str, str]]]:
    adjacency: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
    for edge in edges:
        adjacency[edge.source_id].append((edge.edge_type, edge.target_id))
    return adjacency


def _invocation_roots(edges: Sequence[EdgeRecord]) -> List[str]:
    seen: Set[str] = set()
    roots: List[str] = []
    for edge in edges:
        if edge.edge_type == "INVOCATION" and edge.source_id not in seen:
            seen.add(edge.source_id)
            roots.append(edge.source_id)
    return roots


def _iter_children(
    adjacency: Dict[str, List[Tuple[str, str]]],
    node_id: str,
) -> List[Tuple[str, str]]:
    children = []
    for edge_type, target_id in adjacency.get(node_id, []):
        if edge_type == "INVOCATION" and target_id == node_id:
            continue
        children.append((edge_type, target_id))
    return children


def _render_tree(
    node_id: str,
    nodes: Dict[str, NodeRecord],
    adjacency: Dict[str, List[Tuple[str, str]]],
    stream: TextIO,
    prefix: str,
    visited: Set[str],
) -> None:
    children = _iter_children(adjacency, node_id)
    total = len(children)
    for index, (edge_type, child_id) in enumerate(children):
        last_child = index == total - 1
        connector = "└──" if last_child else "├──"
        child_prefix = f"{prefix}{'    ' if last_child else '│   '}"
        line_prefix = f"{prefix}{connector} "
        child_node = nodes.get(child_id)
        if child_node is None:
            stream.write(f"{line_prefix}{_edge_label(edge_type)} -> <missing node {child_id}>\n")
            continue
        stream.write(
            f"{line_prefix}{_edge_label(edge_type)} -> {_format_node(child_node)}\n"
        )
        if child_id in visited:
            stream.write(f"{child_prefix}↺ already shown above\n")
            continue
        next_visited = set(visited)
        next_visited.add(child_id)
        _render_tree(child_id, nodes, adjacency, stream, child_prefix, next_visited)


def print_lineage(
    nodes: Dict[str, NodeRecord],
    edges: Sequence[EdgeRecord],
    stream: TextIO,
) -> None:
    if not nodes or not edges:
        stream.write("No lineage data available.\n")
        return
    adjacency = _build_adjacency(edges)
    roots = _invocation_roots(edges)
    if not roots:
        stream.write("No invocation roots were discovered.\n")
        return
    for index, root_id in enumerate(roots):
        node = nodes.get(root_id)
        if node is None:
            continue
        if index:
            stream.write("\n")
        stream.write(f"{_format_node(node)}\n")
        _render_tree(root_id, nodes, adjacency, stream, prefix="", visited={root_id})