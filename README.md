# Python Lineage Analyzer

A LibCST-based tool that traces SQL statement provenance in Python code by analyzing data flow, function calls, and control flow.

## Features

- **Data Flow Tracking**: Traces SQL strings through assignments, variables, f-strings, and binary operations
- **Cross-Module Resolution**: Follows function calls across module boundaries
- **Control Flow Analysis**: Captures guards (if/while/for conditions) that affect SQL execution
- **Parameter Binding**: Propagates bindings through function arguments
- **Scope-Aware Analysis**: Correctly resolves variables only within their lexical scope
- **Smart Deduplication**: Prevents duplicate edges while preserving correctness across different contexts
- **Tree Visualization**: Renders hierarchical lineage trees showing SQL provenance

## Installation

```bash
cd ./src
pip3 install -e '.[dev]'
```

## Troubleshooting

If you get an error running `pip install`, make sure pip is up to date:

```bash
(env) administrator@Mac src % pip3 install -e '.[dev]'
Defaulting to user installation because normal site-packages is not writeable
ERROR: File "setup.py" or "setup.cfg" not found. Directory cannot be installed in editable mode: /Users/administrator/Documents/GitHub/CodeLineage/src
(A "pyproject.toml" file was found, but editable mode currently requires a setuptools-based build.)
```

Fix that with:

```bash
python3 -m pip install --upgrade pip
```

## Usage

### Command Line

From the `src` directory:

Concrete example:

```bash
python3 -m sql_lineage.edge_cli ./sample_code/simple --output edge_output_cli  --export-tree-json ./lineage.json --export-format hierarchical 
```

That will create lineage.json that will have the hierarchical lineage for the code in `./sample_code/simple`.

Ways to run:

```bash
# Generate lineage edges and nodes as JSON
python -m sql_lineage.edge_cli ./path/to/code --output ./output_dir

# Generate with tree visualization
python -m sql_lineage.edge_cli ./path/to/code --output ./output_dir --show-tree

# Export lineage tree to JSON (hierarchical format)
python -m sql_lineage.edge_cli ./path/to/code --output ./output_dir \
    --export-tree-json ./lineage.json --export-format hierarchical

# Export lineage tree to JSON (flat paths format)
python -m sql_lineage.edge_cli ./path/to/code --output ./output_dir \
    --export-tree-json ./lineage.json --export-format flat

# Export both formats (creates lineage_hierarchical.json and lineage_flat.json)
python -m sql_lineage.edge_cli ./path/to/code --output ./output_dir \
    --export-tree-json ./lineage.json --export-format both

# Specify target function (default: do_sql)
python -m sql_lineage.edge_cli ./path/to/code --output ./output_dir --target execute_query

# Include code snippets in nodes
python -m sql_lineage.edge_cli ./path/to/code --output ./output_dir --include-snippets
```

### JSON Tree Export

The `--export-tree-json` option creates structured JSON representations of the lineage trees, ideal for programmatic processing and LLM-guided code analysis.

#### Hierarchical Format

The hierarchical format mirrors the tree structure exactly as shown in console output:

```json
{
  "format": "hierarchical",
  "version": "1.0",
  "metadata": {
    "total_invocations": 4,
    "target_function": "do_sql",
    "source_directory": "/path/to/code",
    "generated_at": "2025-10-02T14:30:00Z"
  },
  "lineage_trees": [
    {
      "invocation_id": "abc-123",
      "root": {
        "node_id": "abc-123",
        "label": "call do_sql",
        "file": "/path/to/main.py",
        "line": 14,
        "end_line": 14,
        "column": 4,
        "end_column": 17,
        "module": "main.py",
        "snippet": "do_sql(query)",
        "children": [
          {
            "edge_type": "REFERENCE",
            "node": {
              "node_id": "def-456",
              "label": "Name",
              "file": "/path/to/main.py",
              "line": 14,
              "column": 11,
              "module": "main.py",
              "snippet": "query",
              "children": [
                {
                  "edge_type": "ASSIGNMENT",
                  "node": {
                    "node_id": "ghi-789",
                    "label": "assign query",
                    "file": "/path/to/main.py",
                    "line": 13,
                    "snippet": "query = \"SELECT * FROM users\"",
                    "children": []
                  }
                }
              ]
            }
          }
        ]
      }
    }
  ]
}
```

**Best for:** Recursive traversal, understanding full context at each level, directly mapping to tree visualization.

#### Flat Paths Format

The flat format represents each lineage as a collection of paths from root to leaf:

```json
{
  "format": "flat",
  "version": "1.0",
  "metadata": {
    "total_invocations": 4,
    "total_paths": 12,
    "target_function": "do_sql"
  },
  "invocations": [
    {
      "invocation_id": "abc-123",
      "invocation_node": {
        "node_id": "abc-123",
        "label": "call do_sql",
        "file": "/path/to/main.py",
        "line": 14,
        "module": "main.py",
        "snippet": "do_sql(query)"
      },
      "total_paths": 1,
      "paths": [
        {
          "path_id": "path_abc-123_1",
          "length": 4,
          "nodes": [
            {
              "node_id": "abc-123",
              "label": "call do_sql",
              "file": "/path/to/main.py",
              "line": 14,
              "snippet": "do_sql(query)",
              "depth": 0,
              "edge_to_child": "REFERENCE"
            },
            {
              "node_id": "def-456",
              "label": "Name",
              "file": "/path/to/main.py",
              "line": 14,
              "snippet": "query",
              "depth": 1,
              "edge_to_child": "ASSIGNMENT"
            },
            {
              "node_id": "ghi-789",
              "label": "assign query",
              "file": "/path/to/main.py",
              "line": 13,
              "snippet": "query = \"SELECT * FROM users\"",
              "depth": 2
            }
          ]
        }
      ]
    }
  ]
}
```

**Best for:** Sequential processing by an LLM (path by path), analyzing specific execution paths, path-based filtering.

#### Accessing Line Information

Every node in both formats includes easily accessible location fields:

- `file`: Absolute path to the source file
- `line`: Starting line number (1-indexed)
- `end_line`: Ending line number
- `column`: Starting column (0-indexed)
- `end_column`: Ending column
- `module`: Relative module name (e.g., "main.py")
- `snippet`: The actual code snippet (if `--include-snippets` is used)

This makes it trivial to locate and examine the exact code for each node:

```python
import json

with open('lineage_tree_hierarchical.json') as f:
    data = json.load(f)

# Iterate through all nodes and extract line information
for tree in data['lineage_trees']:
    def visit_node(node):
        print(f"{node['label']} at {node['file']}:{node['line']}")
        print(f"  Code: {node.get('snippet', 'N/A')}")
        for child in node.get('children', []):
            visit_node(child['node'])
    
    visit_node(tree['root'])
```

### Programmatic API

```python
from sql_lineage.edge_generator import EdgeGenerator

generator = EdgeGenerator(
    source_dir="./sample_python_code",
    output_dir="./edge_output",
    target_function_name="do_sql"
)
generator.run()

# Access generated data
nodes = generator.get_nodes()
edges = generator.get_edges()
```

## Architecture

### Two-Tier Deduplication Strategy

The analyzer implements a sophisticated deduplication approach to prevent both duplicate edges and duplicate subgraph traversals:

#### 1. Edge-Level Deduplication

Every edge is uniquely identified by `(source_id, target_id, edge_type)`. Before adding an edge:

```python
edge_key = (source_id, target_id, edge_type)
if edge_key not in self._edge_keys:
    self._edge_keys.add(edge_key)
    self.edges.append(edge_record)
```

This prevents the same relationship from being recorded multiple times.

#### 2. Expansion-Level Deduplication

During BFS traversal, nodes are tracked by `(node_id, parent_id)` context:

```python
expansion_key = (node_id, parent_id)
if expansion_key not in self.expanded_nodes:
    self.expanded_nodes.add(expansion_key)
    # Expand this node
```

**Why context-aware?** The same node (e.g., a function call) can legitimately appear in multiple places in the lineage tree when it's referenced from different parent contexts. Using only `node_id` would incorrectly collapse these distinct paths; using `(node_id, parent_id)` preserves correctness while preventing infinite loops.

**Example**: If `get_base_query()` is called once but its result is used in two different return paths of a function, it will appear twice in the tree—once under each return path—which correctly represents the data flow.

### Scope-Based Variable Resolution

The analyzer uses LibCST's `ScopeProvider` to ensure variables only resolve to assignments within the same lexical scope:

```python
# When expanding a Name node
name_scope = self.scope_provider.get(expr)
for record in self.assignments.get(name):
    if record.scope == name_scope:
        # Only use assignments from the same scope
        yield WorkItem(...)
```

This prevents incorrect cross-function contamination. For example, if both `function_a` and `function_b` assign to a variable named `query`, references in `function_a` will only resolve to assignments within `function_a`, not to the assignment in `function_b`.

### Control Flow Guards

The analyzer captures conditional contexts (if/while/for statements) that affect SQL execution:

```python
# Guard edges show conditions influencing the lineage
if user_active:
    do_sql(query)  # This do_sql has a guard edge to the if condition
```

Guards are tracked via LibCST's `ParentNodeProvider` by walking the parent chain to find enclosing control structures.

## Edge Types

| Edge Type | Description | Example |
|-----------|-------------|---------|
| `INVOCATION` | Entry point: function invoked | `do_sql(query)` → `query` |
| `REFERENCE` | Expression references a name | `Name(query)` → `assign query` |
| `ASSIGNMENT` | Assignment to target | `assign query` → `"SELECT..."` |
| `FUNCTION_CALL` | Function invocation | `build_query(id)` → `def build_query` |
| `FUNCTION_DEFINITION` | Function definition | Links to function body |
| `RETURN` | Return statement | `return query` → return expression |
| `RETURN_VALUE` | Returned expression | Return expression → actual value |
| `PARAMETER` | Parameter binding | Argument → parameter name |
| `EXTERNAL_PLACEHOLDER` | Unresolved reference | Name → external module/unknown |
| `GUARD` | Control flow condition | SQL node → if/while condition |

## Node Types

| Node Type | Description |
|-----------|-------------|
| `Call` | Function/method invocation |
| `Name` | Variable reference |
| `SimpleString` | String literal |
| `FormattedString` | f-string with interpolation |
| `BinaryOperation` | String concatenation |
| `Assign` | Assignment statement |
| `AnnAssign` | Annotated assignment |
| `AugAssign` | Augmented assignment (`+=`, etc.) |
| `FunctionDef` | Function definition |
| `Return` | Return statement |
| `List`, `Dict`, `Tuple` | Collection literals |
| `If`, `While`, `For` | Control flow nodes (guards) |

## Output Format

### nodes.json

```json
[
  {
    "node_id": "uuid-1234",
    "node_type": "Call",
    "label": "do_sql(query)",
    "module": "main.py",
    "line": 42,
    "snippet": "do_sql(query)"
  }
]
```

### edges.json

```json
[
  {
    "source_id": "uuid-1234",
    "target_id": "uuid-5678",
    "edge_type": "REFERENCE",
    "attributes": {}
  }
]
```

## Development

### Running Tests

```bash
pytest tests/ -v
```

### Test Coverage

- `test_simple_assignment`: Basic variable-to-SQL tracing
- `test_control_flow_branches`: If/else guard edge generation
- `test_cross_module_function_resolution`: Cross-module function calls
- `test_external_placeholder_for_missing_helper`: External reference handling

## How It Works

1. **Scanning Phase**: Parses all Python files with LibCST and builds metadata (scope, qualified names, positions)
2. **Indexing Phase**: Creates a cross-module function index for resolution
3. **Collection Phase**: Collects all assignments and function definitions with scope tracking
4. **Traversal Phase**: 
   - Finds all target function invocations (e.g., `do_sql`)
   - Performs BFS traversal from each invocation's first argument
   - Expands nodes based on type (Name→Assignment, Call→FunctionDef, etc.)
   - Tracks expansion context to prevent duplicate subgraph traversal
   - Applies scope filtering to ensure correct variable resolution
   - Emits edges with appropriate types and attributes
5. **Output Phase**: Writes nodes and edges to JSON, optionally renders tree

## Limitations

- **Static Analysis Only**: Does not execute code; relies on source analysis
- **Simple String Operations**: Limited support for complex string manipulations (regex, `.format()`, etc.)
- **Dynamic Imports**: Cannot resolve `importlib` or `__import__` calls
- **No Type Inference**: Does not infer types; relies on structural analysis
- **LibCST Constraints**: Subject to LibCST parser capabilities and metadata provider accuracy

## Future Enhancements

- SQL dialect-aware parsing and validation
- Interactive visualization (web UI)
- Integration with SQL schema metadata
- Support for ORM query builders (SQLAlchemy, Django ORM)
- More sophisticated string operation tracking
- Taint analysis for security auditing
