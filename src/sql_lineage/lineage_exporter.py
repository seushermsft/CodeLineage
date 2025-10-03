"""
Exports lineage trees to JSON format for programmatic access.

Provides two export formats:
1. Hierarchical: Nested tree structure mirroring the console output
2. Flat: Path-based format with linear sequences from root to leaf

Both formats emphasize easy access to line numbers and file locations
for LLM-guided code processing.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .edge_models import EdgeRecord, NodeRecord


def _build_adjacency(edges: Sequence[EdgeRecord]) -> Dict[str, List[Tuple[str, str]]]:
    """Build adjacency list from edges, excluding self-referencing INVOCATION edges."""
    adjacency: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
    for edge in edges:
        # Skip self-referencing INVOCATION edges (they mark roots but aren't traversed)
        if edge.edge_type == "INVOCATION" and edge.source_id == edge.target_id:
            continue
        adjacency[edge.source_id].append((edge.edge_type, edge.target_id))
    return adjacency


def _invocation_roots(edges: Sequence[EdgeRecord]) -> List[str]:
    """Find all invocation root node IDs (do_sql calls)."""
    seen: Set[str] = set()
    roots: List[str] = []
    for edge in edges:
        if edge.edge_type == "INVOCATION" and edge.source_id not in seen:
            seen.add(edge.source_id)
            roots.append(edge.source_id)
    return roots


def _node_to_dict(node: NodeRecord) -> Dict[str, Any]:
    """
    Convert NodeRecord to dictionary with emphasis on location information.
    
    Ensures line, module, and snippet are easily accessible at the top level.
    """
    result: Dict[str, Any] = {
        "node_id": node.node_id,
        "label": node.label,
    }
    
    # Extract location info - make it top-level for easy access
    if node.span:
        result["file"] = str(node.span.path)
        result["line"] = node.span.start_line
        result["end_line"] = node.span.end_line
        result["column"] = node.span.start_col
        result["end_column"] = node.span.end_col
    
    # Module from attributes (might be different from span path)
    if "module" in node.attributes:
        result["module"] = node.attributes["module"]
    
    # Snippet is crucial for LLM processing
    if "snippet" in node.attributes:
        result["snippet"] = node.attributes["snippet"]
    
    # Include any other attributes that might be useful
    other_attrs = {k: v for k, v in node.attributes.items() 
                   if k not in ("module", "snippet")}
    if other_attrs:
        result["attributes"] = other_attrs
    
    return result


def _build_hierarchical_tree(
    node_id: str,
    nodes: Dict[str, NodeRecord],
    adjacency: Dict[str, List[Tuple[str, str]]],
    visited: Set[str],
) -> Dict[str, Any]:
    """
    Recursively build hierarchical tree from a root node.
    
    Tracks visited nodes to detect cycles and mark them appropriately.
    """
    node = nodes.get(node_id)
    if node is None:
        return {
            "node_id": node_id,
            "error": "Node not found",
            "children": []
        }
    
    tree = _node_to_dict(node)
    tree["children"] = []
    
    # Mark as visited for this branch BEFORE checking children
    # (Don't check if current node is in visited - that's the caller's responsibility)
    new_visited = visited | {node_id}
    
    # Add children
    for edge_type, child_id in adjacency.get(node_id, []):
        # Check if child was already visited (cycle detection)
        if child_id in new_visited:
            # Create a minimal node representation for the cycle reference
            child_node = nodes.get(child_id)
            if child_node:
                child_dict = _node_to_dict(child_node)
                child_dict["is_cycle_reference"] = True
                child_dict["cycle_note"] = "This node appears elsewhere in this tree"
                child_dict["children"] = []
                tree["children"].append({
                    "edge_type": edge_type,
                    "node": child_dict
                })
            continue
        
        child_tree = _build_hierarchical_tree(child_id, nodes, adjacency, new_visited)
        tree["children"].append({
            "edge_type": edge_type,
            "node": child_tree
        })
    
    return tree


def export_hierarchical(
    nodes: Dict[str, NodeRecord],
    edges: Sequence[EdgeRecord],
    target_function: str,
    source_directory: str,
) -> Dict[str, Any]:
    """
    Export lineage as hierarchical/nested JSON structure.
    
    Each invocation is a tree with nested children, directly representing
    the parent-child relationships shown in the console output.
    
    This format is ideal for:
    - Recursive traversal
    - Understanding the full context at each level
    - Directly mapping to the tree visualization
    """
    adjacency = _build_adjacency(edges)
    roots = _invocation_roots(edges)
    
    lineage_trees = []
    for root_id in roots:
        root_node = nodes.get(root_id)
        if root_node is None:
            continue
        
        # Start with empty visited set - the root itself is not "visited" yet
        tree = _build_hierarchical_tree(root_id, nodes, adjacency, set())
        lineage_trees.append({
            "invocation_id": root_id,
            "root": tree
        })
    
    return {
        "format": "hierarchical",
        "version": "1.0",
        "metadata": {
            "total_invocations": len(lineage_trees),
            "target_function": target_function,
            "source_directory": source_directory,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "lineage_trees": lineage_trees
    }


def _extract_all_paths(
    node_id: str,
    nodes: Dict[str, NodeRecord],
    adjacency: Dict[str, List[Tuple[str, str]]],
    current_path: List[Tuple[str, Optional[str]]],
    visited: Set[str],
) -> List[List[Tuple[str, Optional[str]]]]:
    """
    Extract all paths from root to leaves in the tree.
    
    Returns a list of paths, where each path is a list of (node_id, edge_type) tuples.
    The edge_type is the edge FROM this node TO the next node (None for leaf nodes).
    """
    # Add current node to path
    current_path = current_path + [(node_id, None)]
    
    # Get children
    children = adjacency.get(node_id, [])
    
    # If no children or we've hit a cycle, this is a leaf - return the path
    if not children or node_id in visited:
        return [current_path]
    
    # Mark as visited
    new_visited = visited | {node_id}
    
    # Recursively get paths from all children
    all_paths = []
    for idx, (edge_type, child_id) in enumerate(children):
        # Update the edge_type for the current node
        path_with_edge = current_path[:-1] + [(node_id, edge_type)]
        child_paths = _extract_all_paths(child_id, nodes, adjacency, path_with_edge, new_visited)
        all_paths.extend(child_paths)
    
    return all_paths


def export_flat(
    nodes: Dict[str, NodeRecord],
    edges: Sequence[EdgeRecord],
    target_function: str,
    source_directory: str,
) -> Dict[str, Any]:
    """
    Export lineage as flat path-based JSON structure.
    
    Each invocation contains multiple paths from root to leaf, where each
    path is a linear sequence of nodes with depth information.
    
    This format is ideal for:
    - Iterating through specific execution paths
    - Finding all paths that lead to certain conditions
    - Sequential processing by an LLM (path by path)
    - Analyzing path-specific characteristics
    """
    adjacency = _build_adjacency(edges)
    roots = _invocation_roots(edges)
    
    invocations = []
    for root_id in roots:
        root_node = nodes.get(root_id)
        if root_node is None:
            continue
        
        # Extract all paths from this root (start with empty visited set)
        all_paths = _extract_all_paths(root_id, nodes, adjacency, [], set())
        
        # Convert paths to dictionaries
        paths_dicts = []
        for path_idx, path in enumerate(all_paths, 1):
            nodes_list = []
            for depth, (node_id, edge_to_child) in enumerate(path):
                node = nodes.get(node_id)
                if node is None:
                    continue
                
                node_dict = _node_to_dict(node)
                node_dict["depth"] = depth
                if edge_to_child:
                    node_dict["edge_to_child"] = edge_to_child
                
                nodes_list.append(node_dict)
            
            paths_dicts.append({
                "path_id": f"path_{root_id}_{path_idx}",
                "length": len(nodes_list),
                "nodes": nodes_list
            })
        
        invocations.append({
            "invocation_id": root_id,
            "invocation_node": _node_to_dict(root_node),
            "total_paths": len(paths_dicts),
            "paths": paths_dicts
        })
    
    return {
        "format": "flat",
        "version": "1.0",
        "metadata": {
            "total_invocations": len(invocations),
            "total_paths": sum(inv["total_paths"] for inv in invocations),
            "target_function": target_function,
            "source_directory": source_directory,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
        "invocations": invocations
    }


def export_tree_to_json(
    nodes: Dict[str, NodeRecord],
    edges: Sequence[EdgeRecord],
    output_path: Path,
    format_type: str,
    target_function: str,
    source_directory: str,
) -> None:
    """
    Export lineage tree to JSON file.
    
    Args:
        nodes: Dictionary of node records
        edges: List of edge records
        output_path: Path to write JSON file
        format_type: Either "hierarchical", "flat", or "both"
        target_function: Name of the target function (e.g., "do_sql")
        source_directory: Source directory that was analyzed
    """
    if format_type == "hierarchical":
        data = export_hierarchical(nodes, edges, target_function, source_directory)
        output_path.write_text(json.dumps(data, indent=2))
        
    elif format_type == "flat":
        data = export_flat(nodes, edges, target_function, source_directory)
        output_path.write_text(json.dumps(data, indent=2))
        
    elif format_type == "both":
        # Export both formats with different suffixes
        base_path = output_path.with_suffix("")
        
        hierarchical_data = export_hierarchical(nodes, edges, target_function, source_directory)
        hierarchical_path = Path(f"{base_path}_hierarchical.json")
        hierarchical_path.write_text(json.dumps(hierarchical_data, indent=2))
        
        flat_data = export_flat(nodes, edges, target_function, source_directory)
        flat_path = Path(f"{base_path}_flat.json")
        flat_path.write_text(json.dumps(flat_data, indent=2))
        
    else:
        raise ValueError(f"Unknown format type: {format_type}. Must be 'hierarchical', 'flat', or 'both'")
