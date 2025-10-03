from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

import typer

from .edge_generator import EdgeGenerator, GeneratorConfig
from .lineage_printer import print_lineage
from .lineage_exporter import export_tree_to_json

app = typer.Typer(help="Generate lineage edges for do_sql invocations.")


@app.command()
def generate(
    source: Path = typer.Argument(..., exists=True, file_okay=False, readable=True, help="Root directory containing Python sources."),
    output: Path = typer.Option("./edge_output", help="Directory where nodes.json and edges.json will be written."),
    target: str = typer.Option("do_sql", help="Function name whose first argument should be analyzed."),
    include_snippets: bool = typer.Option(True, help="Include source snippets in node attributes."),
    show_tree: bool = typer.Option(False, help="Print lineage tree after generation."),
    export_tree_json: Optional[str] = typer.Option(None, help="Export lineage tree to JSON file (specify path)."),
    export_format: str = typer.Option("both", help="JSON export format: 'hierarchical', 'flat', or 'both'."),
) -> None:
    """Generate lineage edge and node files from the provided source tree."""

    config = GeneratorConfig(
        source_root=source.resolve(),
        output_dir=output.resolve(),
        target_function=target,
        include_snippets=include_snippets,
    )
    generator = EdgeGenerator(config)
    typer.echo(f"Scanning {config.source_root} for {config.target_function} invocations...")
    generator.run()
    typer.echo(f"Edges written to {config.output_dir}")
    
    if show_tree:
        typer.echo()
        typer.echo("Lineage tree:")
        print_lineage(generator.nodes, generator.edges, stream=sys.stdout)
    
    if export_tree_json:
        export_path = Path(export_tree_json)
        typer.echo(f"\nExporting lineage tree to JSON ({export_format} format)...")
        export_tree_to_json(
            nodes=generator.nodes,
            edges=generator.edges,
            output_path=export_path,
            format_type=export_format,
            target_function=config.target_function,
            source_directory=str(config.source_root),
        )
        if export_format == "both":
            base_path = export_path.with_suffix("")
            typer.echo(f"  Hierarchical: {base_path}_hierarchical.json")
            typer.echo(f"  Flat: {base_path}_flat.json")
        else:
            typer.echo(f"  Exported: {export_path}")
        typer.echo("✓ JSON export complete")


if __name__ == "__main__":
    app()
