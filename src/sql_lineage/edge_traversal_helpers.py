from __future__ import annotations

from typing import Dict, List, Tuple, TYPE_CHECKING

import libcst as cst
from libcst import metadata

from .edge_config import ModuleBundle
from .edge_repository import FunctionReference

if TYPE_CHECKING:
    from .edge_generator import EdgeGenerator


def build_parameter_bindings(
    function: cst.FunctionDef,
    call: cst.Call,
    call_bundle: ModuleBundle,
) -> Dict[str, Tuple[ModuleBundle, cst.CSTNode]]:
    bindings: Dict[str, Tuple[ModuleBundle, cst.CSTNode]] = {}
    param_order: List[str] = []
    for param in function.params.posonly_params:
        if param.name is not None:
            param_order.append(param.name.value)
    for param in function.params.params:
        if param.name is not None:
            param_order.append(param.name.value)
    for param in function.params.kwonly_params:
        if param.name is not None:
            param_order.append(param.name.value)
    pos_index = 0
    for arg in call.args:
        if arg.keyword is None:
            if pos_index < len(param_order):
                param_name = param_order[pos_index]
                bindings[param_name] = (call_bundle, arg.value)
            pos_index += 1
        else:
            param_name = arg.keyword.value
            bindings[param_name] = (call_bundle, arg.value)
    return bindings


def qualified_names(bundle: ModuleBundle, func: cst.CSTNode) -> List[str]:
    try:
        provider = bundle.metadata_wrapper.resolve(metadata.QualifiedNameProvider)
    except Exception:
        return []
    names = provider.get(func, None)
    if not names:
        return []
    try:
        iterable = list(names)
    except TypeError:
        lazy_value = getattr(names, "value", None)
        if lazy_value is None:
            return []
        iterable = list(lazy_value)
    return [qualified.name for qualified in iterable]


def function_references(
    generator: "EdgeGenerator",
    bundle: ModuleBundle,
    call: cst.Call,
    fallback_label: str,
) -> List[FunctionReference]:
    names = qualified_names(bundle, call.func)
    if fallback_label not in names:
        names.append(fallback_label)
    return generator.function_index.lookup(names)


def emit_external_placeholder(
    generator: "EdgeGenerator",
    bundle: ModuleBundle,
    fn_node_id: str,
    label: str,
    call: cst.Call,
) -> None:
    names = qualified_names(bundle, call.func)
    if not names:
        names = [label]
    placeholder_id = generator.create_placeholder_node(
        label=f"external {names[0]}",
        attributes={
            "module": str(bundle.path.relative_to(generator.config.source_root)),
            "external": True,
            "candidates": names,
        },
    )
    generator.add_edge(fn_node_id, placeholder_id, "EXTERNAL_REFERENCE")
