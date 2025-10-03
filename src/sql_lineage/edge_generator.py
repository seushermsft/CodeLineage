from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Set, Tuple
from uuid import uuid4

import libcst as cst
from libcst import metadata

from .edge_collectors import AssignmentCollector, FunctionCollector, InvocationCollector
from .edge_config import GeneratorConfig, ModuleBundle
from .edge_models import EdgeRecord, NodeRecord, Span
from .edge_repository import RepositoryFunctionIndex
from .edge_traversal import LineageProcessor
from .edge_utils import compute_fingerprint, compute_span


class EdgeGenerator:
    """
    Orchestrates lineage analysis with two-tier deduplication strategy:
    
    1. Edge-level deduplication (_edge_keys): Prevents duplicate edges with same
       (source_id, target_id, edge_type) from being recorded multiple times.
    
    2. Node-level caching (_fingerprint_to_node): Reuses existing node IDs for
       structurally identical nodes (same type, location, content).
    
    Expansion-level deduplication is handled by LineageProcessor using
    (node_id, parent_id) context tracking to prevent duplicate subgraph
    traversals while preserving correctness when the same node appears
    under different parents.
    """
    def __init__(self, config: GeneratorConfig) -> None:
        self.config = config
        self.nodes: Dict[str, NodeRecord] = {}
        self.edges: List[EdgeRecord] = []
        self._fingerprint_to_node: Dict[str, str] = {}  # Structural identity cache
        self._edge_keys: Set[Tuple[str, str, str]] = set()  # Edge deduplication
        self._processor = LineageProcessor(self)
        self.function_index = RepositoryFunctionIndex(config.source_root)
        # Track (node_id, arg_fingerprint) to avoid duplicate parameter bindings
        # when the same argument is passed to multiple call sites
        self._processed_parameters: Set[Tuple[str, str]] = set()
        self.assignment_map: Dict[Path, AssignmentCollector] = {}  # Module -> assignments

    def run(self) -> None:
        bundles = list(self._load_modules(self.config.source_root))
        function_map: Dict[Path, FunctionCollector] = {}
        # First pass: collect functions and assignments from all modules
        for bundle in bundles:
            functions = self._collect_functions(bundle)
            self.function_index.add(bundle, functions)
            function_map[bundle.path] = functions
            assignments = self._collect_assignments(bundle)
            self.assignment_map[bundle.path] = assignments
        # Second pass: process invocations
        for bundle in bundles:
            assignments = self.assignment_map[bundle.path]
            functions = function_map[bundle.path]
            invocations = self._collect_invocations(bundle)
            for call in invocations:
                self._processor.process_invocation(bundle, call, assignments, functions)
        self._persist()

    def add_edge(
        self,
        source_id: str,
        target_id: str,
        edge_type: str,
        attributes: Optional[Dict[str, object]] = None,
    ) -> None:
        """
        Add edge with automatic deduplication.
        
        Prevents duplicate edges by checking (source_id, target_id, edge_type) key.
        This is the first tier of deduplication—ensuring the same relationship
        isn't recorded multiple times during traversal.
        """
        key = (source_id, target_id, edge_type)
        if key in self._edge_keys:
            return
        self._edge_keys.add(key)
        record = EdgeRecord(
            edge_id=uuid4().hex,
            source_id=source_id,
            target_id=target_id,
            edge_type=edge_type,
            attributes=attributes or {},
        )
        self.edges.append(record)

    def _load_modules(self, root: Path) -> Iterator[ModuleBundle]:
        for path in root.rglob("*.py"):
            if not path.is_file():
                continue
            code = path.read_text(encoding="utf-8")
            wrapper = metadata.MetadataWrapper(cst.parse_module(code))
            yield ModuleBundle(
                module=wrapper.module,
                code=code,
                path=path,
                metadata_wrapper=wrapper,
            )

    def _collect_assignments(self, bundle: ModuleBundle) -> AssignmentCollector:
        collector = AssignmentCollector(bundle)
        bundle.metadata_wrapper.visit(collector)
        return collector

    def _collect_functions(self, bundle: ModuleBundle) -> FunctionCollector:
        collector = FunctionCollector()
        bundle.metadata_wrapper.visit(collector)
        return collector

    def _collect_invocations(self, bundle: ModuleBundle) -> List[cst.Call]:
        collector = InvocationCollector(self.config.target_function)
        bundle.metadata_wrapper.visit(collector)
        return collector.invocations


    def _ensure_node(
        self,
        bundle: ModuleBundle,
        node: cst.CSTNode,
        label: Optional[str] = None,
    ) -> str:
        fingerprint = compute_fingerprint(bundle.metadata_wrapper, node, bundle.path)
        if fingerprint and fingerprint in self._fingerprint_to_node:
            return self._fingerprint_to_node[fingerprint]
        snippet = self._snippet(bundle, node) if self.config.include_snippets else ""
        node_id = uuid4().hex
        span = compute_span(bundle.metadata_wrapper, node, bundle.path)
        attributes: Dict[str, object] = {
            "module": str(bundle.path.relative_to(self.config.source_root)),
        }
        if fingerprint:
            attributes["fingerprint"] = fingerprint
        if snippet:
            attributes["snippet"] = snippet
        record = NodeRecord(
            node_id=node_id,
            label=label or type(node).__name__,
            span=span,
            attributes=attributes,
        )
        self.nodes[node_id] = record
        if fingerprint:
            self._fingerprint_to_node[fingerprint] = node_id
        return node_id

    def create_placeholder_node(
        self,
        label: str,
        attributes: Dict[str, object],
    ) -> str:
        node_id = uuid4().hex
        record = NodeRecord(node_id=node_id, label=label, span=None, attributes=attributes)
        self.nodes[node_id] = record
        return node_id

    def _snippet(self, bundle: ModuleBundle, node: cst.CSTNode) -> str:
        try:
            return bundle.module.code_for_node(node).strip()
        except Exception:
            return ""

    def _persist(self) -> None:
        self.config.output_dir.mkdir(parents=True, exist_ok=True)
        nodes_path = self.config.output_dir / "nodes.json"
        edges_path = self.config.output_dir / "edges.json"
        nodes_payload = [record.to_dict() for record in self.nodes.values()]
        edges_payload = [edge.to_dict() for edge in self.edges]
        nodes_path.write_text(json.dumps(nodes_payload, indent=2, ensure_ascii=False), encoding="utf-8")
        edges_path.write_text(json.dumps(edges_payload, indent=2, ensure_ascii=False), encoding="utf-8")
