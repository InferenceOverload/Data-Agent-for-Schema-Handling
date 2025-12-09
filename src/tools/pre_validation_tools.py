"""
Pre-Validation Tools - Tools for validating requirements BEFORE code generation.

These tools verify that all referenced objects exist in Snowflake before
the Schema Design Agent starts generating code.
"""

import sys
from pathlib import Path
from typing import Dict, List, Any, Optional

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import tool
from src.utils.snowflake_client import SnowflakeClient


@tool
def validate_table_exists(
    table_name: str,
    database: str = "DE_AGENT_DEMO"
) -> Dict[str, Any]:
    """
    Validate that a table exists in Snowflake.

    Args:
        table_name: Fully qualified table name (SCHEMA.TABLE or DATABASE.SCHEMA.TABLE)
        database: Default database if not specified in table_name

    Returns:
        Dictionary with:
        - exists: bool
        - full_name: fully qualified name
        - row_count: approximate row count if exists
        - columns: list of column names if exists
        - error: error message if check failed
    """
    # Parse table name
    parts = table_name.replace('"', '').split('.')
    if len(parts) == 3:
        db, schema, table = parts
    elif len(parts) == 2:
        db = database
        schema, table = parts
    else:
        db = database
        schema = "DOMAIN"
        table = parts[0]

    full_name = f"{db}.{schema}.{table}"

    try:
        with SnowflakeClient() as client:
            # Check existence
            query = f"""
                SELECT TABLE_TYPE, ROW_COUNT, CREATED
                FROM {db}.INFORMATION_SCHEMA.TABLES
                WHERE TABLE_SCHEMA = '{schema.upper()}'
                AND TABLE_NAME = '{table.upper()}'
            """
            result = client.execute_query(query)

            if not result:
                return {
                    "exists": False,
                    "full_name": full_name,
                    "row_count": 0,
                    "columns": [],
                    "error": None,
                    "message": f"Table {full_name} does not exist"
                }

            # Get columns
            col_query = f"""
                SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE, COLUMN_DEFAULT
                FROM {db}.INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = '{schema.upper()}'
                AND TABLE_NAME = '{table.upper()}'
                ORDER BY ORDINAL_POSITION
            """
            col_result = client.execute_query(col_query)

            columns = [
                {
                    "name": row["COLUMN_NAME"],
                    "type": row["DATA_TYPE"],
                    "nullable": row["IS_NULLABLE"] == "YES",
                    "default": row["COLUMN_DEFAULT"]
                }
                for row in col_result
            ] if col_result else []

            return {
                "exists": True,
                "full_name": full_name,
                "table_type": result[0]["TABLE_TYPE"],
                "row_count": result[0]["ROW_COUNT"] or 0,
                "created": str(result[0]["CREATED"]),
                "columns": columns,
                "column_count": len(columns),
                "error": None
            }

    except Exception as e:
        return {
            "exists": False,
            "full_name": full_name,
            "row_count": 0,
            "columns": [],
            "error": str(e)
        }


@tool
def validate_columns_exist(
    table_name: str,
    column_names: str,
    database: str = "DE_AGENT_DEMO"
) -> Dict[str, Any]:
    """
    Validate that specific columns exist in a table.

    Args:
        table_name: Fully qualified table name (SCHEMA.TABLE)
        column_names: Comma-separated list of column names to check
        database: Default database

    Returns:
        Dictionary with:
        - all_exist: bool - True if all columns exist
        - existing_columns: list of columns that exist
        - missing_columns: list of columns that don't exist
        - column_details: details for existing columns
    """
    # Parse inputs
    columns_to_check = [c.strip().upper() for c in column_names.split(',')]

    parts = table_name.replace('"', '').split('.')
    if len(parts) == 3:
        db, schema, table = parts
    elif len(parts) == 2:
        db = database
        schema, table = parts
    else:
        db = database
        schema = "DOMAIN"
        table = parts[0]

    try:
        with SnowflakeClient() as client:
            # Get all columns in the table
            query = f"""
                SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE
                FROM {db}.INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = '{schema.upper()}'
                AND TABLE_NAME = '{table.upper()}'
            """
            result = client.execute_query(query)

            existing_in_table = {row["COLUMN_NAME"]: row for row in result} if result else {}

            existing = []
            missing = []
            details = {}

            for col in columns_to_check:
                if col in existing_in_table:
                    existing.append(col)
                    details[col] = {
                        "data_type": existing_in_table[col]["DATA_TYPE"],
                        "nullable": existing_in_table[col]["IS_NULLABLE"] == "YES"
                    }
                else:
                    missing.append(col)

            return {
                "table": f"{schema}.{table}",
                "all_exist": len(missing) == 0,
                "existing_columns": existing,
                "missing_columns": missing,
                "column_details": details,
                "checked_count": len(columns_to_check),
                "error": None
            }

    except Exception as e:
        return {
            "table": table_name,
            "all_exist": False,
            "existing_columns": [],
            "missing_columns": columns_to_check,
            "column_details": {},
            "error": str(e)
        }


@tool
def validate_procedure_exists(
    procedure_name: str,
    schema: str = "DOMAIN",
    database: str = "DE_AGENT_DEMO"
) -> Dict[str, Any]:
    """
    Validate that a stored procedure exists.

    Args:
        procedure_name: Name of the procedure (with or without signature)
        schema: Schema name
        database: Database name

    Returns:
        Dictionary with:
        - exists: bool
        - full_name: fully qualified name
        - signature: procedure signature if exists
        - created: creation timestamp
    """
    # Remove signature if present
    proc_base = procedure_name.split('(')[0].strip().upper()

    try:
        with SnowflakeClient() as client:
            query = f"""
                SELECT
                    PROCEDURE_NAME,
                    ARGUMENT_SIGNATURE,
                    PROCEDURE_DEFINITION IS NOT NULL as has_definition,
                    CREATED
                FROM {database}.INFORMATION_SCHEMA.PROCEDURES
                WHERE PROCEDURE_SCHEMA = '{schema.upper()}'
                AND PROCEDURE_NAME = '{proc_base}'
            """
            result = client.execute_query(query)

            if not result:
                return {
                    "exists": False,
                    "full_name": f"{database}.{schema}.{proc_base}",
                    "signature": None,
                    "created": None,
                    "error": None,
                    "message": f"Procedure {proc_base} does not exist in {schema}"
                }

            return {
                "exists": True,
                "full_name": f"{database}.{schema}.{proc_base}",
                "signature": result[0]["ARGUMENT_SIGNATURE"],
                "has_definition": result[0]["HAS_DEFINITION"],
                "created": str(result[0]["CREATED"]),
                "overload_count": len(result),
                "error": None
            }

    except Exception as e:
        return {
            "exists": False,
            "full_name": f"{database}.{schema}.{proc_base}",
            "signature": None,
            "created": None,
            "error": str(e)
        }


@tool
def validate_task_exists(
    task_name: str,
    schema: str = "DOMAIN",
    database: str = "DE_AGENT_DEMO"
) -> Dict[str, Any]:
    """
    Validate that a task exists.

    Args:
        task_name: Name of the task
        schema: Schema name
        database: Database name

    Returns:
        Dictionary with task details if exists
    """
    try:
        with SnowflakeClient() as client:
            query = f"""
                SELECT
                    NAME,
                    STATE,
                    SCHEDULE,
                    PREDECESSORS,
                    DEFINITION,
                    CREATED_ON
                FROM TABLE({database}.INFORMATION_SCHEMA.TASK_DEPENDENTS(
                    TASK_NAME => '{database}.{schema}.{task_name.upper()}',
                    RECURSIVE => FALSE
                ))
                WHERE NAME = '{task_name.upper()}'
            """

            # Alternative approach using SHOW TASKS
            show_query = f"SHOW TASKS LIKE '{task_name.upper()}' IN SCHEMA {database}.{schema}"
            result = client.execute_query(show_query)

            if not result:
                return {
                    "exists": False,
                    "full_name": f"{database}.{schema}.{task_name}",
                    "state": None,
                    "schedule": None,
                    "error": None,
                    "message": f"Task {task_name} does not exist"
                }

            task_info = result[0]
            return {
                "exists": True,
                "full_name": f"{database}.{schema}.{task_name}",
                "state": task_info.get("state"),
                "schedule": task_info.get("schedule"),
                "warehouse": task_info.get("warehouse"),
                "predecessors": task_info.get("predecessors"),
                "created": str(task_info.get("created_on", "")),
                "error": None
            }

    except Exception as e:
        return {
            "exists": False,
            "full_name": f"{database}.{schema}.{task_name}",
            "state": None,
            "error": str(e)
        }


@tool
def validate_stream_exists(
    stream_name: str,
    schema: str = "DOMAIN",
    database: str = "DE_AGENT_DEMO"
) -> Dict[str, Any]:
    """
    Validate that a stream exists.

    Args:
        stream_name: Name of the stream
        schema: Schema name
        database: Database name

    Returns:
        Dictionary with stream details if exists
    """
    try:
        with SnowflakeClient() as client:
            show_query = f"SHOW STREAMS LIKE '{stream_name.upper()}' IN SCHEMA {database}.{schema}"
            result = client.execute_query(show_query)

            if not result:
                return {
                    "exists": False,
                    "full_name": f"{database}.{schema}.{stream_name}",
                    "source_table": None,
                    "error": None,
                    "message": f"Stream {stream_name} does not exist"
                }

            stream_info = result[0]
            return {
                "exists": True,
                "full_name": f"{database}.{schema}.{stream_name}",
                "source_table": stream_info.get("table_name"),
                "type": stream_info.get("type"),
                "mode": stream_info.get("mode"),
                "stale": stream_info.get("stale"),
                "created": str(stream_info.get("created_on", "")),
                "error": None
            }

    except Exception as e:
        return {
            "exists": False,
            "full_name": f"{database}.{schema}.{stream_name}",
            "source_table": None,
            "error": str(e)
        }


@tool
def validate_schema_exists(
    schema_name: str,
    database: str = "DE_AGENT_DEMO"
) -> Dict[str, Any]:
    """
    Validate that a schema exists.

    Args:
        schema_name: Name of the schema
        database: Database name

    Returns:
        Dictionary with schema details if exists
    """
    try:
        with SnowflakeClient() as client:
            query = f"""
                SELECT SCHEMA_NAME, CREATED, LAST_ALTERED
                FROM {database}.INFORMATION_SCHEMA.SCHEMATA
                WHERE SCHEMA_NAME = '{schema_name.upper()}'
            """
            result = client.execute_query(query)

            if not result:
                return {
                    "exists": False,
                    "full_name": f"{database}.{schema_name}",
                    "error": None,
                    "message": f"Schema {schema_name} does not exist in {database}"
                }

            return {
                "exists": True,
                "full_name": f"{database}.{schema_name}",
                "created": str(result[0]["CREATED"]),
                "last_altered": str(result[0]["LAST_ALTERED"]),
                "error": None
            }

    except Exception as e:
        return {
            "exists": False,
            "full_name": f"{database}.{schema_name}",
            "error": str(e)
        }


@tool
def validate_reference_table(
    table_name: str,
    required_columns: str = "",
    database: str = "DE_AGENT_DEMO"
) -> Dict[str, Any]:
    """
    Validate a reference table exists and has required columns for FK relationships.

    Args:
        table_name: Reference table name (e.g., REF.INVESTIGATORS)
        required_columns: Comma-separated list of required columns (e.g., "ID,NAME")
        database: Database name

    Returns:
        Dictionary with validation results
    """
    # Parse table name
    parts = table_name.replace('"', '').split('.')
    if len(parts) == 2:
        schema, table = parts
    else:
        schema = "REF"
        table = parts[0]

    full_name = f"{database}.{schema}.{table}"

    try:
        with SnowflakeClient() as client:
            # Check table exists
            table_query = f"""
                SELECT TABLE_TYPE, ROW_COUNT
                FROM {database}.INFORMATION_SCHEMA.TABLES
                WHERE TABLE_SCHEMA = '{schema.upper()}'
                AND TABLE_NAME = '{table.upper()}'
            """
            table_result = client.execute_query(table_query)

            if not table_result:
                return {
                    "valid": False,
                    "table_exists": False,
                    "full_name": full_name,
                    "missing_columns": required_columns.split(',') if required_columns else [],
                    "error": None,
                    "message": f"Reference table {full_name} does not exist"
                }

            # Check required columns
            missing = []
            existing_cols = {}

            if required_columns:
                cols_to_check = [c.strip().upper() for c in required_columns.split(',') if c.strip()]

                col_query = f"""
                    SELECT COLUMN_NAME, DATA_TYPE
                    FROM {database}.INFORMATION_SCHEMA.COLUMNS
                    WHERE TABLE_SCHEMA = '{schema.upper()}'
                    AND TABLE_NAME = '{table.upper()}'
                """
                col_result = client.execute_query(col_query)

                existing_in_table = {row["COLUMN_NAME"]: row["DATA_TYPE"] for row in col_result} if col_result else {}

                for col in cols_to_check:
                    if col in existing_in_table:
                        existing_cols[col] = existing_in_table[col]
                    else:
                        missing.append(col)

            return {
                "valid": len(missing) == 0,
                "table_exists": True,
                "full_name": full_name,
                "row_count": table_result[0]["ROW_COUNT"] or 0,
                "required_columns": required_columns.split(',') if required_columns else [],
                "existing_columns": existing_cols,
                "missing_columns": missing,
                "error": None,
                "message": "Reference table is valid" if len(missing) == 0 else f"Missing columns: {missing}"
            }

    except Exception as e:
        return {
            "valid": False,
            "table_exists": False,
            "full_name": full_name,
            "error": str(e)
        }


@tool
def batch_validate_tables(
    table_names: str,
    database: str = "DE_AGENT_DEMO"
) -> Dict[str, Any]:
    """
    Validate multiple tables exist in a single call.

    Args:
        table_names: Comma-separated list of table names (e.g., "STAGE.CLAIMS,DOMAIN.CLAIMS,REF.INVESTIGATORS")
        database: Database name

    Returns:
        Dictionary with validation results for all tables
    """
    tables = [t.strip() for t in table_names.split(',') if t.strip()]

    results = {
        "all_exist": True,
        "existing": [],
        "missing": [],
        "details": {},
        "error": None
    }

    try:
        with SnowflakeClient() as client:
            for table_name in tables:
                # Parse table name
                parts = table_name.replace('"', '').split('.')
                if len(parts) == 2:
                    schema, table = parts
                elif len(parts) == 3:
                    _, schema, table = parts
                else:
                    schema = "DOMAIN"
                    table = parts[0]

                # Check existence
                query = f"""
                    SELECT COUNT(*) as cnt
                    FROM {database}.INFORMATION_SCHEMA.TABLES
                    WHERE TABLE_SCHEMA = '{schema.upper()}'
                    AND TABLE_NAME = '{table.upper()}'
                """
                result = client.execute_query(query)
                exists = result[0]["CNT"] > 0 if result else False

                full_name = f"{schema}.{table}"

                if exists:
                    results["existing"].append(full_name)
                else:
                    results["missing"].append(full_name)
                    results["all_exist"] = False

                results["details"][full_name] = {"exists": exists}

    except Exception as e:
        results["error"] = str(e)
        results["all_exist"] = False

    results["total_checked"] = len(tables)
    results["existing_count"] = len(results["existing"])
    results["missing_count"] = len(results["missing"])

    return results


# Export all pre-validation tools
PRE_VALIDATION_TOOLS = [
    validate_table_exists,
    validate_columns_exist,
    validate_procedure_exists,
    validate_task_exists,
    validate_stream_exists,
    validate_schema_exists,
    validate_reference_table,
    batch_validate_tables,
]
