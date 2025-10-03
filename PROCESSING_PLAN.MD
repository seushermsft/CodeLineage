# Plan for Python SQL Lineage Analysis using LibCST in Python

## Overview
Build a Python application powered by LibCST and its metadata providers to parse Python projects, trace the complete lineage of values passed to `do_sql()` calls (first argument only), and emit a dependency graph that highlights every statement influencing the final SQL string. All lineage expansion uses **breadth-first search (BFS)** to avoid recursion-induced cycles, especially around class instantiations and mutually recursive helpers.

## Guiding Principles
- Treat lineage as edges between `CodeNode` instances (assignments, calls, literals, returns, etc.).
- Collect all edges first via a BFS worklist, then perform a second pass to assemble the presentation graph.
- Operate entirely in Python; no JVM components or external sidecars are required.
- Gracefully handle missing imports/modules by emitting placeholder nodes while keeping the lineage chain intact.

### High-Level Architecture

The system is split into two cooperating components:

1. **Edge Generator** – A LibCST-powered analyzer that walks Python source, performs BFS lineage expansion, and serializes all discovered edges and node metadata to an extensible JSON format. The schema should be future-proof (e.g., optional `attributes` map) so we can attach snippets, inferred types, or annotations later. Because this output is language-agnostic, we can substitute alternate front-ends for other languages that emit the same edge JSON.
2. **Graph Builder** – A language-neutral processor that ingests one or more edge JSON files, reconstructs the dependency graph, applies deduplication/pruning, and produces final lineage representations (tree view, JSON, DOT, etc.). Reusing this component lets us mix edges from multiple sources while keeping visualization and analytics consistent.

### Context

In Java, I need to parse Python code and find all invocations of the `do_sql` method. This method takes a single argument of type String. This argument represents a Sybase query that `do_sql` will execute.

This query string can be built using any number of Python expressions, including f-strings, string concatenation, chained function calls, variable assingments, etc...

Using an example:

```
tableName = "table1"
query = "SELECT"
query = f"{builderSelect(tableName)}\n{buildWhere(getFilter())}"
do_sql(query)
```

Note that any Python construct can be used and the lineage of the variable can span multiple function calls, modules, etc...

My goal is two identify every line that is involved with generating the final value of the variable passed to `do_sql`.

Using this example, it means I would need to identify:

line 3: "INVOCATION":"do_sql" - `do_sql(query)`
line 3: "PRIMARY_VARIABLE_REFERENCE": "query" - `query`
line 2: "PRIMARY_VARIABLE_ASSIGNMENT": "query" - `query = f"{builderSelect(tableName)}\n{buildWhere(getFilter())}"`
line 2: "FUNCTION_CALL": "builderSelect" - `builderSelect(tableName)`
line 0: "VARIABLE_REFERENCE": "tableName" - `tableName = "table1"`
<....> here is where it should process the lineage of all of `buildSelect`'s return statements.
line 2: "FUNCTION_CALL": "buildWhere" - `buildWhere(getFilter())`
line 2: "FUNCTION_CALL": "getFilter" - `buildWhere(getFilter())`
<.....> here is where it should process the lineage of all of 'getFilter`'s return statements.
<.....> here is where it should process the lineage of all of 'buildWhere`'s return statements.
line 1: "PRIMARY_VARIABLE_ASSIGNMENT": "query" - `query = "SELECT"`

That is not the required format, and the real format should track start and end line numbers of any statements, as well as collect function definition spans.

Notice how we process the definition of any function call and we process all of their return statements. We also process all control-flow paths since it is possible as runtime that they would be executed and affect the final value.

My final goal is to build a graph to show something line:

```
do_sql (line 3)
     ├- query = f"{builderSelect(tableName)}\n{buildWhere(getFilter())}" (line 2)
                ├- tableName = "table1" (line 0)
                └ builderSelect(tableName) (line 2)
                        ├- <full lineage for buildSelect>
                └ getFilter() (line 2)
                        ├- <full lineage for getFilter>
                └ buildWhere() (line 2)
                        ├- <full lineage for buildWhere>
    └ query = "SELECT" (line 1)
```

This plan replaces the earlier Java/Tree-sitter approach with a Python-native strategy. By leveraging LibCST's rich metadata and operating entirely in Python, we can more easily reason about control flow, qualified names, and string-building constructs while keeping the lineage concept as edges between nodes.

In the plan below, each step focuses on collecting these edges so a second pass can assemble the resulting dependency graph. The final use case remains identifying relevant code that may need updates when we change what we pass to `do_sql`.

## Phase 1: Environment & Tooling

1. **Python Runtime**: Target CPython 3.11 (or latest stable). Package with Poetry or `pyproject.toml`.
2. **Dependencies**:
  - `libcst` and `libcst.metadata` providers
  - `networkx` (graph operations) and/or custom adjacency store
  - `typer` or `click` for CLI
  - `rich` for CLI/graph output (optional)
  - `pytest` for tests
3. **Project Structure**:
  ```
  python_sql_lineage/
    sql_lineage/
     __init__.py
     indexer.py
     call_finder.py
     lineage.py
     graph.py
     cli.py
     models.py
     utils/
    tests/
    pyproject.toml
  ```
4. **Metadata bootstrap**: Use `libcst.metadata.FullRepoManager` to build a repository-wide index, enabling cross-module qualified-name resolution without executing code.

## Phase 2: Repository Indexing & Symbol Tables

1. Walk target directory, collect `.py` files, and feed them into `FullRepoManager`.
2. For each module, cache:
  - CST root and resolved metadata providers (`ScopeProvider`, `QualifiedNameProvider`, `ParentNodeProvider`, `PositionProvider`).
  - Symbol table of assignments, function/class definitions, and import aliases.
  - Mapping from qualified name → `(module, node)` for fast lookups.
3. Capture import graph; mark modules that fail to load so we can emit placeholder nodes later.

## Phase 3: Locate `do_sql` Invocations

1. Implement `DoSqlCallCollector` (LibCST `CSTVisitor`) that:
  - Visits `Call` nodes, resolves callee names via `QualifiedNameProvider`.
  - Handles aliasing (`from module import do_sql as run`) and attribute access (`adapter.do_sql`).
  - Records each invocation with file path, module, span, and CST node for the first argument.
2. Seed a lineage analysis job per invocation.

## Phase 4: BFS Lineage Expansion (Edge Generation)

1. **Worklist initialization**: For each `do_sql` call, start a BFS queue containing the first-argument expression node wrapped in a `CodeNode` (with span, raw text, module).
2. **Visited tracking**: Maintain a set keyed by `(module, node_range, context_type)` to prevent cycles (class instantiations, recursive functions).
3. **Processing loop**:
  - Dequeue current node, classify by CST type, and emit `LineageEdge(target=current, source=child, edge_type=...)` for every contributing child.
  - **Name/Attribute**: Resolve binding via `ScopeProvider`. Enqueue matching assignments, default values, imports, or class attribute definitions. If binding lies in a missing module, emit an `ExternalSymbol` node.
  - **Call**: Resolve function/method definition, map actual arguments to formal parameters, enqueue all return expressions plus argument expressions (to capture parameter lineage). Guard against constructors by marking `__init__` and preventing infinite BFS.
  - **Formattable strings**: Enqueue each interpolation; record literal segments as terminal nodes.
  - **Binary/JoinedStr**: Enqueue both operands.
  - **Assignments/Augmented assignments**: Normalize to `AssignTarget → value`; enqueue value side.
  - **Walrus operator**: Treat as assignment producing both a value and target binding.
  - **Comprehensions/Generators**: Enqueue iterable sources and yielded expressions; include loop variables where they feed the string.
  - **Constants**: Emit terminal edge (no further enqueue).
4. **Control-flow awareness**: When resolving an assignment, inspect enclosing `If`, `For`, `While`, `Try`, etc., and enqueue sibling branch assignments that could run at runtime. Mark edge metadata with branch info.
5. **Queue discipline**: Always BFS (append to tail); never recurse directly. Enforce optional depth limit or iteration cap to prevent runaway graphs.
6. **Serialization**: After processing each `do_sql` root (or after the repository run), emit an edge record to JSON. Use an extensible schema, e.g.:
   ```json
   {
     "edge_id": "uuid",
     "source_id": "uuid",
     "target_id": "uuid",
     "edge_type": "ASSIGNMENT",
     "attributes": {
       "module": "pkg.module",
       "span": {
         "start_line": 10,
         "end_line": 12,
         "start_col": 4,
         "end_col": 18
       },
       "snippet": "query = f\"...\""
     }
   }
   ```
   Persist companion node metadata (`nodes.json`) capturing spans, snippets, and optional attributes.

## Phase 5: Cross-Module & Missing Import Handling

1. Use the import graph and qualified-name mappings to locate definitions across modules. If a module isn’t in the repo:
  - Create `CodeNode` placeholder (`ExternalSymbol@module.object`) with `unknown` span.
  - Emit edge from current node to placeholder and continue BFS for remaining queue items.
2. Cache summaries of analyzed functions/classes so subsequent references reuse computed return-lineage results (memoization).
3. Support type stub directories (`*.pyi`) to provide definitions when implementation is unavailable.

## Phase 6: Graph Assembly & Output (Graph Builder)

1. Load one or more edge/node JSON files emitted by the Edge Generator (optionally merging multiple languages/front-ends).
2. Build adjacency maps keyed by node ID, performing deduplication, cycle detection, and pruning rules.
3. Generate outputs:
  - **Tree view**: ASCII/Markdown similar to the original example with spans.
  - **JSON**: `{nodes: [...], edges: [...], roots: [...]}` for downstream processing.
  - **DOT/Graphviz** (optional) for visualization.
4. Provide CLI flags to filter by module, limit depth, or switch between raw BFS edges and condensed trees. Keep this component agnostic to the source language so new edge emitters can be added later.

## Phase 7: Testing & Validation

1. Unit tests (`pytest`) covering:
  - Simple assignments, concatenations, and f-strings.
  - Functions with multiple returns and nested calls.
  - Control-flow branching, loops, try/except.
  - Class methods, instance attributes, and `__str__` contributions.
  - Cross-module imports (including missing module placeholders).
2. Integration test: run analyzer on the provided `python_sample` directory and snapshot expected lineage graphs.
3. Add regression tests for previously fixed bugs (e.g., infinite loops from DFS, missing alias resolution).

## Phase 8: Performance & Operational Concerns

- Cache LibCST metadata per module (optionally serialize to disk for incremental runs).
- Use BFS to limit repeated exploration; memoize function summaries and string-building helper results.
- Provide progress logging and timing metrics for large repositories.
- Offer configuration file (`pyproject` section or `.sql_lineage.toml`) for ignored paths, missing-import policy, and depth limits.

## Implementation Challenges & Mitigations

| Challenge | Mitigation |
| --- | --- |
| Dynamic Python features (`eval`, metaprogramming) | Emit `DynamicSymbol` nodes and flag for manual review. |
| Aliasing & re-exports | Use `QualifiedNameProvider` and import table to resolve canonical targets; record alias edges. |
| Comprehensions / generator pipelines | Model intermediate nodes so string contributors are captured. |
| Missing modules | Produce placeholder nodes with warning metadata; allow strict vs. permissive CLI modes. |
| Large graphs | Enable depth limits, pruning of overwritten assignments, and optional grouping of identical subgraphs. |

## Success Metrics

1. **Completeness**: Every `do_sql` invocation has a lineage tree with explicit placeholders when definitions are missing.
2. **Accuracy**: BFS graph edges correctly map to source spans; no infinite loops or missed branches.
3. **Performance**: Analyze ~10k LOC in ≤5 seconds on a modern laptop (with caching).
4. **Usability**: CLI outputs actionable trees/JSON; warnings explain unresolved symbols.

## Next Steps After Plan Approval

1. Scaffold the Python package with dependencies and CLI entry point (modules for `edge_generator` and `graph_builder`).
2. Implement repository indexing and caching layer feeding the Edge Generator.
3. Build the BFS lineage engine and JSON serializers for edges/nodes.
4. Implement the language-agnostic Graph Builder that consumes JSON and outputs lineage views.
5. Validate end-to-end against `python_sample` and iterate on edge cases.
6. Document usage, configuration, and integration guidance for consumers.