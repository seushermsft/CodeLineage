from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import libcst as cst
from libcst import metadata


target_function_default = "do_sql"


@dataclass
class GeneratorConfig:
    source_root: Path
    output_dir: Path
    target_function: str = target_function_default
    include_snippets: bool = True


@dataclass
class ModuleBundle:
    module: cst.Module
    code: str
    path: Path
    metadata_wrapper: metadata.MetadataWrapper
