"""Snowflake tools for Strands Agents to query metadata and DDL."""

import sys
from pathlib import Path

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import tool
from src.utils.snowflake_client import SnowflakeClient
from src.agents.config import AgentConfig

# Global discovery instance (lazy initialization)
_discovery_instance = None
_config = None


def _get_config():
    """Get or create config instance."""
    global _config
    if _config is None:
        _config = AgentConfig.load()
    return _config


def _get_discovery():
    """Get or create connected discovery instance."""
    global _discovery_instance
    if _discovery_instance is None:
        from src.utils.discovery_utils import DiscoveryUtils
        _discovery_instance = DiscoveryUtils(_get_config())
        _discovery_instance.connect()
    return _discovery_instance


@tool
def query_snowflake_metadata(sql_query: str) -> dict:
    """Execute a metadata query against Snowflake INFORMATION_SCHEMA.

    Args:
        sql_query: SQL query to execute (e.g., "SHOW TABLES", "SELECT * FROM INFORMATION_SCHEMA.COLUMNS WHERE...")

    Returns:
        Dictionary with query results
    """
    try:
        with SnowflakeClient() as client:
            results = client.execute_query(sql_query)
            # Convert to serializable format
            serializable_results = []
            for row in results:
                serializable_row = {}
                for key, value in row.items():
                    serializable_row[key] = str(value) if value is not None else None
                serializable_results.append(serializable_row)
            return {"success": True, "row_count": len(results), "data": serializable_results}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def get_object_ddl(object_type: str, object_name: str, schema_name: str = None) -> dict:
    """Get DDL (CREATE statement) for a Snowflake object.

    Args:
        object_type: Type of object (TABLE, TASK, PROCEDURE, STREAM, VIEW)
        object_name: Object name (e.g., 'CLAIMS', 'SP_PROCESS_CLAIMS')
        schema_name: Schema name (e.g., 'DOMAIN'). If not provided, uses object_name as qualified name.

    Returns:
        Dictionary with DDL text
    """
    try:
        config = _get_config()
        with SnowflakeClient() as client:
            ddl = client.fetch_ddl(
                object_type,
                object_name,
                schema=schema_name,
                database=config.snowflake.database
            )
            return {"success": True, "ddl": ddl, "object": f"{schema_name}.{object_name}" if schema_name else object_name}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def discover_all_tables(schema_pattern: str = "%") -> dict:
    """Discover all tables in the database matching schema pattern.

    Args:
        schema_pattern: Schema name pattern (use % for wildcard, e.g., "STAGE" or "%")

    Returns:
        Dictionary with table metadata (name, columns, row counts)
    """
    try:
        discovery = _get_discovery()
        tables = discovery.discover_tables(schema_pattern)

        # Simplify for output (remove full DDL to reduce size)
        simplified = {}
        for name, info in tables.items():
            simplified[name] = {
                "schema": info["schema"],
                "name": info["name"],
                "type": info["type"],
                "row_count": info.get("row_count", 0),
                "column_count": len(info.get("columns", [])),
                "columns": [
                    {"name": c["name"], "type": c["data_type"], "nullable": c["nullable"]}
                    for c in info.get("columns", [])
                ]
            }

        return {"success": True, "table_count": len(tables), "tables": simplified}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def discover_all_tasks() -> dict:
    """Discover all Snowflake tasks with their SQL, schedules, and dependencies.

    Returns:
        Dictionary with task metadata including dependency graph
    """
    try:
        discovery = _get_discovery()
        tasks = discovery.discover_tasks()

        # Simplify for output
        simplified = {}
        for name, info in tasks.items():
            simplified[name] = {
                "schema": info["schema"],
                "name": info["name"],
                "state": info.get("state", ""),
                "schedule": info.get("schedule"),
                "predecessors": info.get("predecessors", []),
                "warehouse": info.get("warehouse", ""),
                "definition": info.get("definition", "")[:500] + "..." if len(info.get("definition", "")) > 500 else info.get("definition", "")
            }

        return {"success": True, "task_count": len(tasks), "tasks": simplified}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def discover_all_procedures() -> dict:
    """Discover all stored procedures with their DDL.

    Returns:
        Dictionary with procedure metadata and DDL
    """
    try:
        discovery = _get_discovery()
        procedures = discovery.discover_procedures()

        # Simplify for output
        simplified = {}
        for name, info in procedures.items():
            simplified[name] = {
                "schema": info["schema"],
                "name": info["name"],
                "signature": info.get("signature", ""),
                "language": info.get("language", "SQL"),
                "line_count": info.get("line_count", 0),
                "parameters": info.get("parameters", []),
                "ddl_preview": info.get("ddl", "")[:1000] + "..." if len(info.get("ddl", "")) > 1000 else info.get("ddl", "")
            }

        return {"success": True, "procedure_count": len(procedures), "procedures": simplified}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def discover_all_streams() -> dict:
    """Discover all Snowflake streams and their source tables.

    Returns:
        Dictionary with stream metadata
    """
    try:
        discovery = _get_discovery()
        streams = discovery.discover_streams()

        # Simplify for output
        simplified = {}
        for name, info in streams.items():
            simplified[name] = {
                "schema": info["schema"],
                "name": info["name"],
                "source_table": info.get("source_table", ""),
                "source_type": info.get("source_type", ""),
                "mode": info.get("mode", "DEFAULT"),
                "stale": info.get("stale", False)
            }

        return {"success": True, "stream_count": len(streams), "streams": simplified}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def get_table_lineage(table_name: str) -> dict:
    """Build lineage map showing all objects that reference this table.

    Args:
        table_name: Fully qualified table name (e.g., 'STAGE.CLAIMS')

    Returns:
        Dictionary with downstream dependencies
    """
    try:
        discovery = _get_discovery()

        # Need to run full discovery first to populate metadata
        if not discovery.metadata:
            discovery.metadata["tables"] = discovery.discover_tables()
            discovery.metadata["tasks"] = discovery.discover_tasks()
            discovery.metadata["procedures"] = discovery.discover_procedures()
            discovery.metadata["streams"] = discovery.discover_streams()

        lineage = discovery.build_lineage_map(table_name)
        return {"success": True, "lineage": lineage}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def describe_table_structure(table_name: str) -> dict:
    """Get detailed column information for a specific table.

    Args:
        table_name: Fully qualified table name (e.g., 'DOMAIN.CLAIMS')

    Returns:
        Dictionary with column metadata (names, types, nullable, etc.)
    """
    try:
        with SnowflakeClient() as client:
            config = _get_config()
            # Use DESCRIBE TABLE for detailed info
            query = f"DESCRIBE TABLE {config.snowflake.database}.{table_name}"
            results = client.execute_query(query)

            # Convert to serializable format
            columns = []
            for row in results:
                columns.append({
                    "name": row.get("name", ""),
                    "type": row.get("type", ""),
                    "kind": row.get("kind", ""),
                    "null": row.get("null?", ""),
                    "default": str(row.get("default", "")) if row.get("default") else None,
                    "primary_key": row.get("primary key", ""),
                    "unique_key": row.get("unique key", ""),
                    "check": row.get("check", ""),
                    "expression": row.get("expression", ""),
                    "comment": row.get("comment", "")
                })

            return {"success": True, "table": table_name, "column_count": len(columns), "columns": columns}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def get_full_procedure_ddl(procedure_name: str, schema_name: str = "DOMAIN") -> dict:
    """Get the complete DDL for a stored procedure.

    Args:
        procedure_name: Name of the procedure (e.g., 'SP_PROCESS_CLAIMS')
        schema_name: Schema where procedure is located (default: DOMAIN)

    Returns:
        Dictionary with full procedure DDL
    """
    try:
        discovery = _get_discovery()

        # First get all procedures to find the signature
        if not discovery.metadata.get("procedures"):
            discovery.metadata["procedures"] = discovery.discover_procedures()

        # Find the matching procedure
        for name, info in discovery.metadata["procedures"].items():
            if procedure_name.upper() in name.upper():
                return {
                    "success": True,
                    "procedure": info["name"],
                    "schema": info["schema"],
                    "signature": info.get("signature", ""),
                    "line_count": info.get("line_count", 0),
                    "ddl": info.get("ddl", "")
                }

        return {"success": False, "error": f"Procedure {procedure_name} not found"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def get_task_dependency_chain() -> dict:
    """Get the complete task dependency chain visualization.

    Returns:
        Dictionary with task dependency tree and order
    """
    try:
        discovery = _get_discovery()

        # Ensure tasks are discovered
        if not discovery.metadata.get("tasks"):
            discovery.metadata["tasks"] = discovery.discover_tasks()

        # Get the tree visualization
        tree = discovery.get_task_dependency_tree()

        # Build execution order
        tasks = discovery.metadata["tasks"]
        root_tasks = []
        child_map = {}

        for name, info in tasks.items():
            preds = info.get("predecessors", [])
            if not preds:
                root_tasks.append(name)
            else:
                for pred in preds:
                    # Normalize predecessor name
                    pred_parts = pred.split(".")
                    if len(pred_parts) == 3:
                        pred_normalized = f"{pred_parts[1]}.{pred_parts[2]}"
                    elif len(pred_parts) == 2:
                        pred_normalized = pred
                    else:
                        pred_normalized = f"DOMAIN.{pred}"

                    if pred_normalized not in child_map:
                        child_map[pred_normalized] = []
                    child_map[pred_normalized].append(name)

        return {
            "success": True,
            "task_count": len(tasks),
            "root_tasks": root_tasks,
            "dependency_tree": tree,
            "child_map": child_map
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# Export all tools
ALL_TOOLS = [
    query_snowflake_metadata,
    get_object_ddl,
    discover_all_tables,
    discover_all_tasks,
    discover_all_procedures,
    discover_all_streams,
    get_table_lineage,
    describe_table_structure,
    get_full_procedure_ddl,
    get_task_dependency_chain,
]
