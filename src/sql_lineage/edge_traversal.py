from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, Iterable, List, Set, Tuple, TYPE_CHECKING
import libcst as cst
from libcst import metadata

from .edge_collectors import (
    AssignmentCollector,
    AssignmentRecord,
    FunctionCollector,
    assignment_value,
    extract_call_name,
)
from .edge_config import ModuleBundle
from .edge_traversal_helpers import (
    build_parameter_bindings,
    emit_external_placeholder,
    function_references,
)
from .edge_utils import compute_fingerprint

if TYPE_CHECKING:
    from .edge_generator import EdgeGenerator


@dataclass
class WorkItem:
    module: ModuleBundle
    expression: cst.CSTNode
    parent_node_id: str
    edge_type: str
    bindings: Dict[str, Tuple[ModuleBundle, cst.CSTNode]]


class LineageProcessor:
    """
    BFS traversal engine implementing context-aware deduplication.
    
    Uses (node_id, parent_id) expansion tracking to prevent duplicate subgraph
    traversal while preserving correctness when the same node legitimately
    appears under different parents in the lineage tree.
    
    Example: If get_base_query() is called once but referenced in two different
    return paths, it appears twice in the tree (once per parent context), which
    correctly represents the data flow.
    """
    def __init__(self, owner: "EdgeGenerator") -> None:
        self._owner = owner

    def process_invocation(
        self,
        bundle: ModuleBundle,
        call: cst.Call,
        assignments: AssignmentCollector,
        functions: FunctionCollector,
    ) -> None:
        """
        Process a single do_sql (or target function) invocation.
        
        Performs BFS traversal from the first argument, expanding nodes based on
        their type and tracking (node_id, parent_id) to prevent re-expansion of
        the same subgraph under the same parent.
        """
        generator = self._owner
        call_id = generator._ensure_node(bundle, call, label=f"call {generator.config.target_function}")
        generator.add_edge(call_id, call_id, "INVOCATION")
        arg = call.args[0].value
        queue: Deque[WorkItem] = deque()
        # Context-aware expansion tracking: (node_id, parent_id)
        # Prevents infinite loops and duplicate subgraphs while allowing the same
        # node to appear under different parents (different contexts)
        expanded_nodes: Set[Tuple[str, str]] = set()
        queue.append(
            WorkItem(
                module=bundle,
                expression=arg,
                parent_node_id=call_id,
                edge_type="REFERENCE",
                bindings={},
            )
        )
        while queue:
            item = queue.popleft()
            edge_type = item.edge_type
            # Normalize: assignment-to-call becomes function-call edge
            if edge_type == "ASSIGNMENT" and isinstance(item.expression, cst.Call):
                item = WorkItem(
                    module=item.module,
                    expression=item.expression,
                    parent_node_id=item.parent_node_id,
                    edge_type="FUNCTION_CALL",
                    bindings=item.bindings,
                )
                edge_type = "FUNCTION_CALL"
            fingerprint = compute_fingerprint(item.module.metadata_wrapper, item.expression, item.module.path)
            node_id = generator._ensure_node(item.module, item.expression)
            generator.add_edge(item.parent_node_id, node_id, edge_type)
            
            # Use context-aware expansion tracking
            expand_key = (node_id, item.parent_node_id)
            if expand_key in expanded_nodes:
                continue
            expanded_nodes.add(expand_key)
            
            for next_item in self._expand(item, assignments, functions):
                queue.append(next_item)

    def _expand(
        self,
        item: WorkItem,
        assignments: AssignmentCollector,
        functions: FunctionCollector,
    ) -> Iterable[WorkItem]:
        """
        Expand a node into its next lineage steps based on node type.
        
        For Name nodes: Uses scope-based filtering to ensure variable references
        only resolve to assignments within the same lexical scope. This prevents
        cross-function contamination (e.g., 'query' in function_a won't resolve
        to 'query' assignment in function_b).
        """
        generator = self._owner
        expr = item.expression
        bundle = item.module
        if isinstance(expr, cst.Name):
            current_node_id = generator._ensure_node(bundle, expr)
            scope_provider = bundle.metadata_wrapper.resolve(metadata.ScopeProvider)
            name_scope = scope_provider.get(expr, None)
            
            # Look up assignments in the correct module's AssignmentCollector
            module_assignments = generator.assignment_map.get(bundle.path)
            if module_assignments is None:
                # Fallback to the passed-in assignments if module not in map
                module_assignments = assignments
            
            for record in module_assignments.assignments.get(expr.value, []):
                # Scope filtering: only match assignments from the same lexical scope
                if name_scope is not None and record.scope is not name_scope:
                    # Skip assignments originating in a different scope to avoid cross-function leakage.
                    continue
                value = assignment_value(record.statement)
                if value is None:
                    continue
                parent_bundle = record.bundle
                parent_id = generator._ensure_node(parent_bundle, record.statement, label=f"assign {expr.value}")
                generator.add_edge(current_node_id, parent_id, "ASSIGNMENT")
                self._connect_guards(parent_bundle, parent_id, record.guards)
                yield WorkItem(
                    module=parent_bundle,
                    expression=value,
                    parent_node_id=parent_id,
                    edge_type="ASSIGNMENT",
                    bindings=item.bindings,
                )
            binding = item.bindings.get(expr.value)
            if binding:
                target_bundle, target_expr = binding
                # Deduplicate parameter bindings: if we've already shown how this parameter
                # (e.g., user_id in function body) is bound from ANY call site, don't show
                # additional bindings from other call sites that pass the same variable name
                param_key = (current_node_id, expr.value)  # (name node in function, parameter name)
                if param_key not in generator._processed_parameters:
                    generator._processed_parameters.add(param_key)
                    yield WorkItem(
                        module=target_bundle,
                        expression=target_expr,
                        parent_node_id=current_node_id,
                        edge_type="PARAMETER",
                        bindings=item.bindings,
                    )
        elif isinstance(expr, cst.SimpleString):
            return
        elif isinstance(expr, cst.FormattedString):
            parent_id = generator._ensure_node(bundle, expr)
            for part in expr.parts:
                if isinstance(part, cst.FormattedStringExpression):
                    yield WorkItem(
                        module=bundle,
                        expression=part.expression,
                        parent_node_id=parent_id,
                        edge_type="REFERENCE",
                        bindings=item.bindings,
                    )
        elif isinstance(expr, cst.BinaryOperation):
            parent_id = generator._ensure_node(bundle, expr)
            yield WorkItem(
                module=bundle,
                expression=expr.left,
                parent_node_id=parent_id,
                edge_type="REFERENCE",
                bindings=item.bindings,
            )
            yield WorkItem(
                module=bundle,
                expression=expr.right,
                parent_node_id=parent_id,
                edge_type="REFERENCE",
                bindings=item.bindings,
            )
        elif isinstance(expr, cst.Call):
            fn_label = extract_call_name(expr.func) or "call"
            fn_node_id = generator._ensure_node(bundle, expr, label=fn_label)
            # Don't add duplicate edges - the edge from parent is already added in the main loop
            # if item.edge_type != "FUNCTION_CALL":
            #     generator.add_edge(item.parent_node_id, fn_node_id, "FUNCTION_CALL")
            
            # Handle method chaining: if expr.func is an Attribute whose value is a Call,
            # we need to traverse that chained call too (e.g., builder.select().build())
            is_chained_call = isinstance(expr.func, cst.Attribute) and isinstance(expr.func.value, cst.Call)
            
            # Yield the chained call as a WorkItem to be expanded
            if is_chained_call:
                yield WorkItem(
                    module=bundle,
                    expression=expr.func.value,
                    parent_node_id=fn_node_id,
                    edge_type="FUNCTION_CALL",
                    bindings=item.bindings,
                )
            
            references = function_references(self._owner, bundle, expr, fn_label)
            if not references:
                emit_external_placeholder(self._owner, bundle, fn_node_id, fn_label, expr)
                # Only process arguments as REFERENCE edges for external/unknown functions
                # For known functions, arguments are handled through parameter bindings
                for arg in expr.args:
                    yield WorkItem(
                        module=bundle,
                        expression=arg.value,
                        parent_node_id=fn_node_id,
                        edge_type="REFERENCE",
                        bindings=item.bindings,
                    )
                return
            for ref in references:
                def_label = f"def {ref.summary.function.name.value}"
                def_node_id = generator._ensure_node(ref.bundle, ref.summary.function, label=def_label)
                generator.add_edge(fn_node_id, def_node_id, "FUNCTION_DEFINITION")
                for ret in ref.summary.returns:
                    ret_node_id = generator._ensure_node(ref.bundle, ret, label="return")
                    generator.add_edge(def_node_id, ret_node_id, "RETURN")
                    if ret.value is not None:
                        new_bindings: Dict[str, Tuple[ModuleBundle, cst.CSTNode]] = item.bindings.copy()
                        call_bindings = build_parameter_bindings(ref.summary.function, expr, bundle)
                        new_bindings.update(call_bindings)
                        
                        # Builder pattern detection: if returning self, process self.attr assignments
                        # and track variables used in statements that reference self
                        if isinstance(ret.value, cst.Name) and ret.value.value == "self":
                            from .edge_collectors import (
                                extract_self_assignments,
                                extract_self_referencing_variables,
                                find_variable_assignments_in_function,
                            )
                            
                            # Process direct self.attribute assignments (e.g., self.table_name = table)
                            self_assignments = extract_self_assignments(ref.summary.function)
                            for attr_name, target, value in self_assignments:
                                # Create a node for the self.attribute assignment
                                assign_label = f"assign self.{attr_name}"
                                assign_node_id = generator._ensure_node(ref.bundle, target, label=assign_label)
                                generator.add_edge(ret_node_id, assign_node_id, "BUILDER_MUTATION")
                                # Process the value being assigned
                                yield WorkItem(
                                    module=ref.bundle,
                                    expression=value,
                                    parent_node_id=assign_node_id,
                                    edge_type="ASSIGNMENT",
                                    bindings=new_bindings,
                                )
                            
                            # Process variables used in self-referencing statements
                            # (e.g., condition in self.where_conditions.append(condition))
                            self_ref_vars = extract_self_referencing_variables(ref.summary.function)
                            processed_vars = set()  # Track to avoid duplicates
                            
                            for statement, var_name in self_ref_vars:
                                if var_name in processed_vars or var_name in ["self", "True", "False", "None"]:
                                    continue
                                processed_vars.add(var_name)
                                
                                # Find where this variable is assigned
                                var_assignments = find_variable_assignments_in_function(ref.summary.function, var_name)
                                for assign_stmt in var_assignments:
                                    # Create a node for the variable assignment
                                    assign_label = f"assign {var_name}"
                                    assign_node_id = generator._ensure_node(ref.bundle, assign_stmt, label=assign_label)
                                    generator.add_edge(ret_node_id, assign_node_id, "BUILDER_VARIABLE")
                                    
                                    # Process the value being assigned to the variable
                                    value = assignment_value(assign_stmt)
                                    if value is not None:
                                        yield WorkItem(
                                            module=ref.bundle,
                                            expression=value,
                                            parent_node_id=assign_node_id,
                                            edge_type="ASSIGNMENT",
                                            bindings=new_bindings,
                                        )
                        
                        yield WorkItem(
                            module=ref.bundle,
                            expression=ret.value,
                            parent_node_id=ret_node_id,
                            edge_type="RETURN_VALUE",
                            bindings=new_bindings,
                        )
        return

    def _connect_guards(
        self,
        bundle: ModuleBundle,
        assignment_node_id: str,
        guards: Tuple[cst.CSTNode, ...],
    ) -> None:
        generator = self._owner
        for guard in guards:
            guard_id = generator._ensure_node(bundle, guard)
            generator.add_edge(guard_id, assignment_node_id, "CONTROL_FLOW")

