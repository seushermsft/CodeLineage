from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

from sql_lineage.edge_generator import EdgeGenerator, EdgeGeneratorConfig
from sql_lineage.lineage_printer import print_lineage


def test_simple_assignment(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    output_dir = tmp_path / "out"
    source_dir.mkdir()
    script = source_dir / "sample.py"
    script.write_text(
        """
def helper(name: str) -> str:
    prefix = "SELECT * FROM "
    return prefix + name


table = "users"
query = helper(table)
do_sql(query)
""",
        encoding="utf-8",
    )

    config = EdgeGeneratorConfig(source_root=source_dir, output_dir=output_dir)
    generator = EdgeGenerator(config)
    generator.run()

    edges = json.loads((output_dir / "edges.json").read_text(encoding="utf-8"))
    nodes = json.loads((output_dir / "nodes.json").read_text(encoding="utf-8"))

    assert edges, "edges should be generated"
    assert nodes, "nodes should be generated"
    invocation_edges = [edge for edge in edges if edge["edge_type"] == "INVOCATION"]
    assert invocation_edges, "should record invocation edge"
    function_edges = [edge for edge in edges if edge["edge_type"] == "FUNCTION_DEFINITION"]
    assert function_edges, "should link call to function definition"
    return_edges = [edge for edge in edges if edge["edge_type"] == "RETURN_VALUE"]
    assert return_edges, "should include return value lineage"
    parameter_edges = [edge for edge in edges if edge["edge_type"] == "PARAMETER"]
    assert parameter_edges, "should map parameters to call arguments"

    buffer = StringIO()
    print_lineage(generator.nodes, generator.edges, stream=buffer)
    output = buffer.getvalue()
    assert "call do_sql" in output
    assert "assignment -> assign query" in output
    assert "assignment -> SimpleString" in output


def test_control_flow_branches(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    output_dir = tmp_path / "out"
    source_dir.mkdir()
    script = source_dir / "branchy.py"
    script.write_text(
        """
def build(flag: bool) -> str:
    if flag:
        result = "SELECT * FROM foo"
    else:
        result = "SELECT * FROM bar"
    return result


query = build(True)
do_sql(query)
""",
        encoding="utf-8",
    )

    config = EdgeGeneratorConfig(source_root=source_dir, output_dir=output_dir)
    generator = EdgeGenerator(config)
    generator.run()

    edges = json.loads((output_dir / "edges.json").read_text(encoding="utf-8"))

    assignments = [edge for edge in edges if edge["edge_type"] == "ASSIGNMENT"]
    assert len(assignments) >= 2, "should capture both branch assignments"
    control_flow_edges = [edge for edge in edges if edge["edge_type"] == "CONTROL_FLOW"]
    assert control_flow_edges, "should emit control-flow edges from guards to assignments"


def test_cross_module_function_resolution(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    output_dir = tmp_path / "out"
    source_dir.mkdir()

    helper = source_dir / "helpers.py"
    helper.write_text(
        """
def build(table: str) -> str:
    return "SELECT * FROM " + table
""",
        encoding="utf-8",
    )

    consumer = source_dir / "consumer.py"
    consumer.write_text(
        """
from helpers import build

table = "users"
query = build(table)
do_sql(query)
""",
        encoding="utf-8",
    )

    config = EdgeGeneratorConfig(source_root=source_dir, output_dir=output_dir)
    generator = EdgeGenerator(config)
    generator.run()

    edges = json.loads((output_dir / "edges.json").read_text(encoding="utf-8"))
    nodes = json.loads((output_dir / "nodes.json").read_text(encoding="utf-8"))

    def_nodes = [node for node in nodes if node["label"] == "def build"]
    assert def_nodes, "should include definition node for helper"
    helper_modules = {node["attributes"].get("module") for node in def_nodes}
    assert "helpers.py" in helper_modules, "definition should originate from helpers module"
    external_edges = [edge for edge in edges if edge["edge_type"] == "EXTERNAL_REFERENCE"]
    assert not external_edges, "resolved helper should not create external placeholder"


def test_external_placeholder_for_missing_helper(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    output_dir = tmp_path / "out"
    source_dir.mkdir()
    script = source_dir / "missing.py"
    script.write_text(
        """
from external import builder

do_sql(builder("users"))
""",
        encoding="utf-8",
    )

    config = EdgeGeneratorConfig(source_root=source_dir, output_dir=output_dir)
    generator = EdgeGenerator(config)
    generator.run()

    edges = json.loads((output_dir / "edges.json").read_text(encoding="utf-8"))
    external_edges = [edge for edge in edges if edge["edge_type"] == "EXTERNAL_REFERENCE"]
    assert external_edges, "missing helper should produce external placeholder edge"
