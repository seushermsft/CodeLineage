from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List

from .edge_collectors import FunctionCollector, FunctionSummary
from .edge_config import ModuleBundle


@dataclass
class FunctionReference:
    bundle: ModuleBundle
    summary: FunctionSummary


class RepositoryFunctionIndex:
    def __init__(self, source_root: Path) -> None:
        self._source_root = source_root
        self._by_qualified: Dict[str, List[FunctionReference]] = defaultdict(list)
        self._by_simple: Dict[str, List[FunctionReference]] = defaultdict(list)

    def add(self, bundle: ModuleBundle, functions: FunctionCollector) -> None:
        module_name = self._module_name(bundle.path)
        for name, summaries in functions.functions.items():
            qualified = f"{module_name}.{name}" if module_name else name
            for summary in summaries:
                ref = FunctionReference(bundle=bundle, summary=summary)
                self._by_simple[name].append(ref)
                self._by_qualified[qualified].append(ref)

    def lookup(self, names: Iterable[str]) -> List[FunctionReference]:
        matches: List[FunctionReference] = []
        seen: set[int] = set()
        for name in names:
            for ref in self._by_qualified.get(name, []):
                if id(ref) not in seen:
                    matches.append(ref)
                    seen.add(id(ref))
            simple = name.rsplit(".", 1)[-1]
            for ref in self._by_simple.get(simple, []):
                if id(ref) not in seen:
                    matches.append(ref)
                    seen.add(id(ref))
        return matches

    def _module_name(self, path: Path) -> str:
        relative = path.relative_to(self._source_root)
        parts = list(relative.with_suffix("").parts)
        return ".".join(parts)
