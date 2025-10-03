from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, Iterable, List, Literal, Optional

EdgeType = Literal[
    "INVOCATION",
    "ASSIGNMENT",
    "REFERENCE",
    "FUNCTION_CALL",
    "RETURN",
    "LITERAL",
]


@dataclass
class Span:
    """Represents the location of a CST node."""

    path: Path
    start_line: int
    start_col: int
    end_line: int
    end_col: int

    def to_dict(self) -> Dict[str, object]:
        data = asdict(self)
        data["path"] = str(self.path)
        return data


@dataclass
class NodeRecord:
    """Serializable representation of a graph node."""

    node_id: str
    label: str
    span: Optional[Span] = None
    attributes: Dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        base = asdict(self)
        if self.span:
            base["span"] = self.span.to_dict()
        else:
            base.pop("span", None)
        return base


@dataclass
class EdgeRecord:
    """Serializable representation of lineage edges."""

    edge_id: str
    source_id: str
    target_id: str
    edge_type: EdgeType
    attributes: Dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def export_records(records: Iterable[EdgeRecord | NodeRecord]) -> List[Dict[str, object]]:
    return [record.to_dict() for record in records]
