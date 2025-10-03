from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import libcst as cst
from libcst import metadata

from .edge_context import gather_guard_nodes
from .edge_config import ModuleBundle


class AssignmentCollector(cst.CSTVisitor):
    METADATA_DEPENDENCIES = (
        metadata.ScopeProvider,
        metadata.PositionProvider,
        metadata.ParentNodeProvider,
    )

    def __init__(self, bundle: ModuleBundle) -> None:
        self.assignments: Dict[str, List[AssignmentRecord]] = defaultdict(list)
        self.bundle = bundle

    def visit_Assign(self, node: cst.Assign) -> None:  # type: ignore[override]
        scope = self.get_metadata(metadata.ScopeProvider, node, default=None)
        if scope is None:
            return
        for target in node.targets:
            name = extract_target_name(target.target)
            if name:
                record = AssignmentRecord(
                    bundle=self.bundle,
                    scope=scope,
                    statement=node,
                    guards=self._guards_for(node),
                )
                self.assignments[name].append(record)

    def visit_AnnAssign(self, node: cst.AnnAssign) -> None:  # type: ignore[override]
        scope = self.get_metadata(metadata.ScopeProvider, node, default=None)
        if scope is None or node.target is None:
            return
        name = extract_target_name(node.target)
        if name:
            record = AssignmentRecord(
                bundle=self.bundle,
                scope=scope,
                statement=node,
                guards=self._guards_for(node),
            )
            self.assignments[name].append(record)

    def visit_AugAssign(self, node: cst.AugAssign) -> None:  # type: ignore[override]
        scope = self.get_metadata(metadata.ScopeProvider, node, default=None)
        if scope is None:
            return
        name = extract_target_name(node.target)
        if name:
            record = AssignmentRecord(
                bundle=self.bundle,
                scope=scope,
                statement=node,
                guards=self._guards_for(node),
            )
            self.assignments[name].append(record)

    def _guards_for(self, node: cst.CSTNode) -> Tuple[cst.CSTNode, ...]:
        return gather_guard_nodes(
            node,
            lambda current: self.get_metadata(
                metadata.ParentNodeProvider,
                current,
                default=None,
            ),
        )

@dataclass
class AssignmentRecord:
    bundle: ModuleBundle
    scope: metadata.Scope
    statement: cst.BaseStatement
    guards: Tuple[cst.CSTNode, ...]


class InvocationCollector(cst.CSTVisitor):
    METADATA_DEPENDENCIES = (metadata.PositionProvider,)

    def __init__(self, target: str) -> None:
        self.target = target
        self.invocations: List[cst.Call] = []

    def visit_Call(self, node: cst.Call) -> None:  # type: ignore[override]
        func_name = extract_call_name(node.func)
        if func_name == self.target and node.args:
            self.invocations.append(node)


@dataclass
class FunctionSummary:
    function: cst.FunctionDef
    returns: List[cst.Return] = field(default_factory=list)


class FunctionCollector(cst.CSTVisitor):
    METADATA_DEPENDENCIES = (metadata.PositionProvider,)

    def __init__(self) -> None:
        self.functions: Dict[str, List[FunctionSummary]] = defaultdict(list)
        self._stack: List[FunctionSummary] = []

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:  # type: ignore[override]
        summary = FunctionSummary(function=node)
        self.functions[node.name.value].append(summary)
        self._stack.append(summary)

    def leave_FunctionDef(self, node: cst.FunctionDef) -> None:  # type: ignore[override]
        if self._stack:
            self._stack.pop()

    def visit_Return(self, node: cst.Return) -> None:  # type: ignore[override]
        if not self._stack:
            return
        current = self._stack[-1]
        current.returns.append(node)


def extract_target_name(target: cst.CSTNode) -> Optional[str]:
    if isinstance(target, cst.Name):
        return target.value
    if isinstance(target, cst.Attribute):
        return target.attr.value
    return None


def extract_call_name(func: cst.CSTNode) -> Optional[str]:
    if isinstance(func, cst.Name):
        return func.value
    if isinstance(func, cst.Attribute):
        return func.attr.value
    return None


def assignment_value(node: cst.BaseStatement) -> Optional[cst.CSTNode]:
    if isinstance(node, cst.Assign):
        return node.value
    if isinstance(node, cst.AnnAssign):
        return node.value
    if isinstance(node, cst.AugAssign):
        return node.value
    return None


def extract_self_assignments(function: cst.FunctionDef) -> List[Tuple[str, cst.BaseAssignTargetExpression, cst.BaseExpression]]:
    """
    Extract assignments to self.attribute from a function body.
    Returns list of (attribute_name, target_node, value_node) tuples.
    
    This is used for builder pattern detection where methods assign to self
    attributes before returning self.
    """
    self_assignments: List[Tuple[str, cst.BaseAssignTargetExpression, cst.BaseExpression]] = []
    
    class SelfAssignmentVisitor(cst.CSTVisitor):
        def visit_Assign(self, node: cst.Assign) -> None:
            for target in node.targets:
                if isinstance(target.target, cst.Attribute):
                    attr = target.target
                    if isinstance(attr.value, cst.Name) and attr.value.value == "self":
                        self_assignments.append((attr.attr.value, target.target, node.value))
        
        def visit_AnnAssign(self, node: cst.AnnAssign) -> None:
            if isinstance(node.target, cst.Attribute):
                attr = node.target
                if isinstance(attr.value, cst.Name) and attr.value.value == "self" and node.value is not None:
                    self_assignments.append((attr.attr.value, node.target, node.value))
        
        def visit_AugAssign(self, node: cst.AugAssign) -> None:
            if isinstance(node.target, cst.Attribute):
                attr = node.target
                if isinstance(attr.value, cst.Name) and attr.value.value == "self":
                    self_assignments.append((attr.attr.value, node.target, node.value))
    
    function.body.visit(SelfAssignmentVisitor())
    return self_assignments


def extract_self_referencing_variables(function: cst.FunctionDef) -> List[Tuple[cst.CSTNode, str]]:
    """
    Extract variables referenced in statements that also reference self.
    Returns list of (statement_node, variable_name) tuples.
    
    For example, in:
        condition = f"{field} = '{value}'"
        self.where_conditions.append(condition)
    
    This would detect that 'condition' is used in a statement referencing self,
    and return the assignment statement for 'condition' so we can track its lineage.
    """
    self_referencing_vars: List[Tuple[cst.CSTNode, str]] = []
    
    class SelfReferencingVisitor(cst.CSTVisitor):
        def __init__(self):
            self.current_statement = None
            self.has_self_in_statement = False
            self.variables_in_statement = set()
        
        def visit_SimpleStatementLine(self, node: cst.SimpleStatementLine) -> bool:
            # Reset state for each statement
            self.current_statement = node
            self.has_self_in_statement = False
            self.variables_in_statement = set()
            return True
        
        def leave_SimpleStatementLine(self, node: cst.SimpleStatementLine) -> None:
            # If this statement references self, record all variables used
            if self.has_self_in_statement and self.variables_in_statement:
                for var_name in self.variables_in_statement:
                    self_referencing_vars.append((node, var_name))
        
        def visit_Attribute(self, node: cst.Attribute) -> bool:
            # Check if this is self.something
            if isinstance(node.value, cst.Name) and node.value.value == "self":
                self.has_self_in_statement = True
            return True
        
        def visit_Name(self, node: cst.Name) -> bool:
            # Track variable names (but not 'self' itself)
            if node.value != "self":
                self.variables_in_statement.add(node.value)
            return True
    
    visitor = SelfReferencingVisitor()
    function.body.visit(visitor)
    
    return self_referencing_vars


def find_variable_assignments_in_function(function: cst.FunctionDef, var_name: str) -> List[cst.BaseStatement]:
    """
    Find all assignments to a variable within a function body.
    Returns list of assignment statement nodes.
    """
    assignments: List[cst.BaseStatement] = []
    
    class AssignmentFinder(cst.CSTVisitor):
        def visit_Assign(self, node: cst.Assign) -> None:
            for target in node.targets:
                if isinstance(target.target, cst.Name) and target.target.value == var_name:
                    assignments.append(node)
        
        def visit_AnnAssign(self, node: cst.AnnAssign) -> None:
            if isinstance(node.target, cst.Name) and node.target.value == var_name:
                assignments.append(node)
    
    function.body.visit(AssignmentFinder())
    return assignments
