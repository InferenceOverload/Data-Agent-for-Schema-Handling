"""
Discovery Utilities - Queries Snowflake metadata to understand the existing pipeline.

This module extracts metadata about tables, columns, tasks, procedures, and streams
without using any LLM calls - pure metadata extraction.
"""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .snowflake_client import SnowflakeClient
from ..agents.config import AgentConfig


class DiscoveryUtils:
    """
    Agent that discovers and catalogs Snowflake pipeline metadata.

    Queries INFORMATION_SCHEMA and SHOW commands to build a complete
    picture of the data pipeline structure.
    """

    def __init__(self, config: Optional[AgentConfig] = None):
        """
        Initialize the Discovery Agent.

        Args:
            config: AgentConfig instance. Loaded automatically if not provided.
        """
        self.config = config or AgentConfig.load()
        self.client: Optional[SnowflakeClient] = None
        self.metadata: dict[str, Any] = {}

    def connect(self) -> "DiscoveryUtils":
        """Establish connection to Snowflake."""
        self.client = SnowflakeClient().connect()
        return self

    def close(self) -> None:
        """Close the Snowflake connection."""
        if self.client:
            self.client.close()
            self.client = None

    def __enter__(self) -> "DiscoveryUtils":
        """Context manager entry."""
        return self.connect()

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit."""
        self.close()

    def discover_tables(self, schema_pattern: str = "%") -> dict[str, Any]:
        """
        Discover tables and their column metadata.

        Args:
            schema_pattern: SQL LIKE pattern for schemas (default: all)

        Returns:
            Dict mapping table names to metadata including columns and row counts
        """
        if not self.client:
            raise RuntimeError("Not connected. Use 'with' statement or call connect()")

        database = self.config.snowflake.database
        tables_result: dict[str, Any] = {}

        # Get all tables matching pattern
        tables_query = f"""
            SELECT
                TABLE_SCHEMA,
                TABLE_NAME,
                TABLE_TYPE,
                ROW_COUNT,
                BYTES,
                CREATED,
                LAST_ALTERED
            FROM {database}.INFORMATION_SCHEMA.TABLES
            WHERE TABLE_SCHEMA LIKE '{schema_pattern}'
              AND TABLE_SCHEMA NOT IN ('INFORMATION_SCHEMA')
              AND TABLE_TYPE IN ('BASE TABLE', 'VIEW')
            ORDER BY TABLE_SCHEMA, TABLE_NAME
        """
        tables = self.client.execute_query(tables_query)

        for table in tables:
            schema = table["TABLE_SCHEMA"]
            table_name = table["TABLE_NAME"]
            full_name = f"{schema}.{table_name}"

            # Get columns for this table
            columns_query = f"""
                SELECT
                    COLUMN_NAME,
                    DATA_TYPE,
                    IS_NULLABLE,
                    COLUMN_DEFAULT,
                    CHARACTER_MAXIMUM_LENGTH,
                    NUMERIC_PRECISION,
                    NUMERIC_SCALE,
                    ORDINAL_POSITION,
                    COMMENT
                FROM {database}.INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = '{schema}'
                  AND TABLE_NAME = '{table_name}'
                ORDER BY ORDINAL_POSITION
            """
            columns = self.client.execute_query(columns_query)

            # Get DDL for the table
            ddl = self.client.fetch_ddl("TABLE", table_name, schema, database)

            tables_result[full_name] = {
                "schema": schema,
                "name": table_name,
                "type": table["TABLE_TYPE"],
                "row_count": table["ROW_COUNT"],
                "bytes": table["BYTES"],
                "created": str(table["CREATED"]) if table["CREATED"] else None,
                "last_altered": str(table["LAST_ALTERED"]) if table["LAST_ALTERED"] else None,
                "columns": [
                    {
                        "name": col["COLUMN_NAME"],
                        "data_type": col["DATA_TYPE"],
                        "nullable": col["IS_NULLABLE"] == "YES",
                        "default": col["COLUMN_DEFAULT"],
                        "max_length": col["CHARACTER_MAXIMUM_LENGTH"],
                        "precision": col["NUMERIC_PRECISION"],
                        "scale": col["NUMERIC_SCALE"],
                        "position": col["ORDINAL_POSITION"],
                        "comment": col["COMMENT"]
                    }
                    for col in columns
                ],
                "ddl": ddl
            }

        return tables_result

    def discover_tasks(self) -> dict[str, Any]:
        """
        Discover tasks and their dependencies.

        Returns:
            Dict mapping task names to metadata including SQL, schedule, and dependencies
        """
        if not self.client:
            raise RuntimeError("Not connected")

        database = self.config.snowflake.database
        tasks_result: dict[str, Any] = {}

        # Query tasks from all schemas
        for schema in self.config.get_schemas():
            try:
                self.client.execute_ddl(f"USE SCHEMA {database}.{schema}")
                show_result = self.client.execute_query("SHOW TASKS")

                for task in show_result:
                    task_name = task.get("name", "")
                    full_name = f"{schema}.{task_name}"

                    # Parse predecessors
                    predecessors_str = task.get("predecessors", "[]")
                    if isinstance(predecessors_str, str):
                        try:
                            predecessors = json.loads(predecessors_str) if predecessors_str else []
                        except json.JSONDecodeError:
                            predecessors = [p.strip() for p in predecessors_str.split(",") if p.strip()]
                    else:
                        predecessors = predecessors_str or []

                    # Get DDL
                    ddl = self.client.fetch_ddl("TASK", task_name, schema, database)

                    tasks_result[full_name] = {
                        "schema": schema,
                        "name": task_name,
                        "state": task.get("state", ""),
                        "schedule": task.get("schedule"),
                        "predecessors": predecessors,
                        "warehouse": task.get("warehouse", ""),
                        "definition": task.get("definition", ""),
                        "condition": task.get("condition"),
                        "created_on": str(task.get("created_on", "")) if task.get("created_on") else None,
                        "ddl": ddl
                    }
            except Exception as e:
                # Schema might not exist or no tasks
                if self.config.settings.debug:
                    print(f"  Note: {schema} - {str(e)}")

        return tasks_result

    def discover_procedures(self) -> dict[str, Any]:
        """
        Discover stored procedures and their definitions.

        Returns:
            Dict mapping procedure names to metadata including DDL and parameters
        """
        if not self.client:
            raise RuntimeError("Not connected")

        database = self.config.snowflake.database
        procedures_result: dict[str, Any] = {}

        for schema in self.config.get_schemas():
            try:
                self.client.execute_ddl(f"USE SCHEMA {database}.{schema}")
                show_result = self.client.execute_query("SHOW PROCEDURES")

                for proc in show_result:
                    # Skip system procedures
                    proc_name = proc.get("name", "")
                    if proc_name.startswith("SYSTEM$") or proc_name in [
                        "ASSOCIATE_SEMANTIC_CATEGORY_TAGS",
                        "COMPUTE_AI_OBSERVABILITY_METRICS",
                        "STORE_CLASSIFICATION"
                    ]:
                        continue

                    arguments = proc.get("arguments", "")

                    # Parse argument types for DDL lookup
                    # Format: "PROC_NAME(TYPE1, TYPE2) RETURN TYPE"
                    arg_types = self._parse_procedure_signature(arguments)

                    # Build signature for GET_DDL
                    if arg_types:
                        signature = f"{proc_name}({', '.join(arg_types)})"
                    else:
                        signature = f"{proc_name}()"

                    full_name = f"{schema}.{signature}"

                    # Get DDL
                    try:
                        ddl = self.client.fetch_ddl("PROCEDURE", signature, schema, database)
                    except Exception:
                        ddl = f"-- Could not retrieve DDL for {signature}"

                    # Count lines in DDL
                    line_count = len(ddl.split('\n')) if ddl else 0

                    procedures_result[full_name] = {
                        "schema": schema,
                        "name": proc_name,
                        "signature": signature,
                        "arguments": arguments,
                        "parameters": self._parse_parameters(ddl),
                        "language": proc.get("language", "SQL"),
                        "created_on": str(proc.get("created_on", "")) if proc.get("created_on") else None,
                        "line_count": line_count,
                        "ddl": ddl
                    }
            except Exception as e:
                if self.config.settings.debug:
                    print(f"  Note: {schema} - {str(e)}")

        return procedures_result

    def _parse_procedure_signature(self, arguments: str) -> list[str]:
        """Extract argument types from procedure signature."""
        # Format: "PROC_NAME(TYPE1, TYPE2) RETURN TYPE"
        match = re.search(r'\(([^)]*)\)', arguments)
        if match:
            args = match.group(1)
            if args.strip():
                return [a.strip() for a in args.split(',')]
        return []

    def _parse_parameters(self, ddl: str) -> list[dict]:
        """Extract parameter information from procedure DDL."""
        parameters = []
        # Look for CREATE ... PROCEDURE name(param1 TYPE1, param2 TYPE2)
        match = re.search(r'PROCEDURE\s+\w+\s*\(([^)]*)\)', ddl, re.IGNORECASE)
        if match:
            params_str = match.group(1)
            for param in params_str.split(','):
                param = param.strip()
                if param:
                    parts = param.split()
                    if len(parts) >= 2:
                        parameters.append({
                            "name": parts[0],
                            "type": ' '.join(parts[1:])
                        })
        return parameters

    def discover_streams(self) -> dict[str, Any]:
        """
        Discover streams and their source tables.

        Returns:
            Dict mapping stream names to metadata including source table and mode
        """
        if not self.client:
            raise RuntimeError("Not connected")

        database = self.config.snowflake.database
        streams_result: dict[str, Any] = {}

        for schema in self.config.get_schemas():
            try:
                self.client.execute_ddl(f"USE SCHEMA {database}.{schema}")
                show_result = self.client.execute_query("SHOW STREAMS")

                for stream in show_result:
                    stream_name = stream.get("name", "")
                    full_name = f"{schema}.{stream_name}"

                    # Get DDL
                    ddl = self.client.fetch_ddl("STREAM", stream_name, schema, database)

                    streams_result[full_name] = {
                        "schema": schema,
                        "name": stream_name,
                        "source_table": stream.get("table_name", ""),
                        "source_type": stream.get("source_type", ""),
                        "mode": stream.get("mode", "DEFAULT"),
                        "stale": stream.get("stale", False),
                        "stale_after": str(stream.get("stale_after", "")) if stream.get("stale_after") else None,
                        "created_on": str(stream.get("created_on", "")) if stream.get("created_on") else None,
                        "ddl": ddl
                    }
            except Exception as e:
                if self.config.settings.debug:
                    print(f"  Note: {schema} - {str(e)}")

        return streams_result

    def build_lineage_map(self, table_name: str) -> dict[str, Any]:
        """
        Find all objects that reference a given table.

        Args:
            table_name: Fully qualified table name (SCHEMA.TABLE)

        Returns:
            Lineage map showing downstream dependencies
        """
        lineage: dict[str, Any] = {
            "table": table_name,
            "upstream": [],
            "downstream": []
        }

        # Search in tasks
        if "tasks" in self.metadata:
            for task_name, task_info in self.metadata["tasks"].items():
                definition = task_info.get("definition", "") or ""
                ddl = task_info.get("ddl", "") or ""
                sql_text = definition + " " + ddl

                if table_name.upper() in sql_text.upper():
                    lineage["downstream"].append({
                        "type": "task",
                        "name": task_name,
                        "relationship": "references"
                    })

        # Search in procedures
        if "procedures" in self.metadata:
            for proc_name, proc_info in self.metadata["procedures"].items():
                ddl = proc_info.get("ddl", "") or ""

                if table_name.upper() in ddl.upper():
                    lineage["downstream"].append({
                        "type": "procedure",
                        "name": proc_name,
                        "relationship": "references"
                    })

        # Search in streams
        if "streams" in self.metadata:
            for stream_name, stream_info in self.metadata["streams"].items():
                source = stream_info.get("source_table", "") or ""

                if table_name.upper() in source.upper():
                    lineage["downstream"].append({
                        "type": "stream",
                        "name": stream_name,
                        "relationship": "tracks_changes"
                    })

        return lineage

    def build_dependency_graph(self) -> dict[str, Any]:
        """
        Build a complete dependency graph of the pipeline.

        Returns:
            Graph structure showing relationships between all objects
        """
        graph: dict[str, Any] = {
            "nodes": [],
            "edges": []
        }

        # Add tables as nodes
        if "tables" in self.metadata:
            for table_name, table_info in self.metadata["tables"].items():
                graph["nodes"].append({
                    "id": table_name,
                    "type": "table",
                    "schema": table_info["schema"],
                    "row_count": table_info.get("row_count", 0)
                })

        # Add tasks as nodes and their edges
        if "tasks" in self.metadata:
            for task_name, task_info in self.metadata["tasks"].items():
                graph["nodes"].append({
                    "id": task_name,
                    "type": "task",
                    "schema": task_info["schema"],
                    "state": task_info.get("state", "")
                })

                # Add predecessor edges
                for pred in task_info.get("predecessors", []):
                    graph["edges"].append({
                        "from": pred,
                        "to": task_name,
                        "type": "triggers"
                    })

                # Find table references in task SQL
                definition = task_info.get("definition", "") or ""
                for table_node in [n for n in graph["nodes"] if n["type"] == "table"]:
                    table_id = table_node["id"]
                    if table_id.upper() in definition.upper():
                        # Determine if source or target
                        if "INTO " + table_id.upper() in definition.upper() or \
                           "MERGE INTO " + table_id.upper() in definition.upper():
                            graph["edges"].append({
                                "from": task_name,
                                "to": table_id,
                                "type": "writes_to"
                            })
                        else:
                            graph["edges"].append({
                                "from": table_id,
                                "to": task_name,
                                "type": "reads_from"
                            })

        # Add streams as nodes
        if "streams" in self.metadata:
            for stream_name, stream_info in self.metadata["streams"].items():
                graph["nodes"].append({
                    "id": stream_name,
                    "type": "stream",
                    "schema": stream_info["schema"]
                })

                # Edge from source table to stream
                source = stream_info.get("source_table", "")
                if source:
                    graph["edges"].append({
                        "from": source,
                        "to": stream_name,
                        "type": "tracked_by"
                    })

        # Add procedures as nodes
        if "procedures" in self.metadata:
            for proc_name, proc_info in self.metadata["procedures"].items():
                graph["nodes"].append({
                    "id": proc_name,
                    "type": "procedure",
                    "schema": proc_info["schema"],
                    "line_count": proc_info.get("line_count", 0)
                })

        return graph

    def discover_full_pipeline(self, save_to_file: bool = True) -> dict[str, Any]:
        """
        Run complete discovery of the pipeline.

        Args:
            save_to_file: Whether to save output to JSON file

        Returns:
            Complete metadata structure
        """
        print("Discovering Snowflake pipeline metadata...")
        print("=" * 50)

        # Discover all object types
        print("\n1. Discovering tables...")
        self.metadata["tables"] = self.discover_tables()
        print(f"   Found {len(self.metadata['tables'])} tables")

        print("\n2. Discovering tasks...")
        self.metadata["tasks"] = self.discover_tasks()
        print(f"   Found {len(self.metadata['tasks'])} tasks")

        print("\n3. Discovering procedures...")
        self.metadata["procedures"] = self.discover_procedures()
        print(f"   Found {len(self.metadata['procedures'])} procedures")

        print("\n4. Discovering streams...")
        self.metadata["streams"] = self.discover_streams()
        print(f"   Found {len(self.metadata['streams'])} streams")

        print("\n5. Building dependency graph...")
        self.metadata["dependency_graph"] = self.build_dependency_graph()
        print(f"   Found {len(self.metadata['dependency_graph']['nodes'])} nodes")
        print(f"   Found {len(self.metadata['dependency_graph']['edges'])} edges")

        # Build lineage for key tables
        print("\n6. Building lineage maps...")
        self.metadata["lineage"] = {}
        for table_name in self.metadata["tables"].keys():
            self.metadata["lineage"][table_name] = self.build_lineage_map(table_name)

        # Add metadata
        self.metadata["discovery_info"] = {
            "timestamp": datetime.now().isoformat(),
            "database": self.config.snowflake.database,
            "schemas_scanned": self.config.get_schemas()
        }

        # Save to file
        if save_to_file:
            output_path = self.config.project_root / "discovery_output.json"
            with open(output_path, 'w') as f:
                json.dump(self.metadata, f, indent=2, default=str)
            print(f"\n✓ Saved to {output_path}")

        return self.metadata

    def get_summary(self) -> str:
        """Generate a human-readable summary of discovered metadata."""
        if not self.metadata:
            return "No metadata discovered yet. Run discover_full_pipeline() first."

        lines = [
            "",
            "=" * 60,
            "DISCOVERY SUMMARY",
            "=" * 60,
            "",
            f"Database: {self.config.snowflake.database}",
            f"Schemas:  {', '.join(self.config.get_schemas())}",
            "",
            "OBJECTS DISCOVERED:",
            "-" * 40,
        ]

        # Tables by schema
        tables = self.metadata.get("tables", {})
        tables_by_schema: dict[str, list] = {}
        for name, info in tables.items():
            schema = info["schema"]
            if schema not in tables_by_schema:
                tables_by_schema[schema] = []
            tables_by_schema[schema].append(info)

        lines.append(f"\nTables ({len(tables)} total):")
        for schema, schema_tables in sorted(tables_by_schema.items()):
            lines.append(f"  {schema}:")
            for t in sorted(schema_tables, key=lambda x: x["name"]):
                row_count = t.get("row_count") or 0
                col_count = len(t.get("columns", []))
                lines.append(f"    - {t['name']}: {col_count} columns, {row_count:,} rows")

        # Tasks
        tasks = self.metadata.get("tasks", {})
        lines.append(f"\nTasks ({len(tasks)} total):")
        for name, info in sorted(tasks.items()):
            state = info.get("state", "unknown")
            preds = info.get("predecessors", [])
            pred_str = f" → after {preds}" if preds else " (root)"
            lines.append(f"  - {name}: {state}{pred_str}")

        # Procedures
        procedures = self.metadata.get("procedures", {})
        lines.append(f"\nProcedures ({len(procedures)} total):")
        for name, info in sorted(procedures.items()):
            line_count = info.get("line_count", 0)
            lines.append(f"  - {info['name']}: {line_count} lines")

        # Streams
        streams = self.metadata.get("streams", {})
        lines.append(f"\nStreams ({len(streams)} total):")
        for name, info in sorted(streams.items()):
            source = info.get("source_table", "unknown")
            lines.append(f"  - {name}: tracks {source}")

        # Dependency graph summary
        graph = self.metadata.get("dependency_graph", {})
        lines.append(f"\nDependency Graph:")
        lines.append(f"  Nodes: {len(graph.get('nodes', []))}")
        lines.append(f"  Edges: {len(graph.get('edges', []))}")

        lines.append("")
        lines.append("=" * 60)

        return "\n".join(lines)

    def get_task_dependency_tree(self) -> str:
        """Generate ASCII visualization of task dependencies."""
        tasks = self.metadata.get("tasks", {})
        if not tasks:
            return "No tasks discovered."

        lines = [
            "",
            "TASK DEPENDENCY TREE",
            "-" * 40,
        ]

        # Find root tasks (no predecessors)
        root_tasks = []
        child_tasks: dict[str, list] = {}

        for name, info in tasks.items():
            preds = info.get("predecessors", [])
            if not preds:
                root_tasks.append(name)
            else:
                for pred in preds:
                    # Normalize predecessor name - extract just schema.task from full path
                    # Handle DE_AGENT_DEMO.DOMAIN.TASK_NAME format
                    pred_parts = pred.split(".")
                    if len(pred_parts) == 3:  # DB.SCHEMA.TASK
                        pred_normalized = f"{pred_parts[1]}.{pred_parts[2]}"
                    elif len(pred_parts) == 2:  # SCHEMA.TASK
                        pred_normalized = pred
                    else:
                        pred_normalized = f"DOMAIN.{pred}"

                    if pred_normalized not in child_tasks:
                        child_tasks[pred_normalized] = []
                    child_tasks[pred_normalized].append(name)

        def print_tree(task_name: str, indent: int = 0) -> list[str]:
            result = []
            prefix = "  " * indent + ("└── " if indent > 0 else "")
            state = tasks.get(task_name, {}).get("state", "?")
            result.append(f"{prefix}{task_name} [{state}]")

            children = child_tasks.get(task_name, [])
            for child in children:
                result.extend(print_tree(child, indent + 1))
            return result

        for root in sorted(root_tasks):
            lines.extend(print_tree(root))

        return "\n".join(lines)
