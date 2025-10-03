from __future__ import annotations

from pathlib import Path
from typing import Optional

import libcst as cst
from libcst import metadata

from .edge_models import Span


def compute_span(wrapper: metadata.MetadataWrapper, node: cst.CSTNode, path: Path) -> Optional[Span]:
    provider = metadata.PositionProvider
    try:
        position = wrapper.resolve(provider).get(node)
    except KeyError:
        return None
    return Span(
        path=path,
        start_line=position.start.line,
        start_col=position.start.column,
        end_line=position.end.line,
        end_col=position.end.column,
    )


def compute_fingerprint(
    wrapper: metadata.MetadataWrapper,
    node: cst.CSTNode,
    path: Path,
) -> Optional[str]:
    span = compute_span(wrapper, node, path)
    if span is None:
        return None
    return "::".join(
        [
            str(span.path),
            str(span.start_line),
            str(span.start_col),
            str(span.end_line),
            str(span.end_col),
        ]
    )
