"""
Validation Tools for the Validator Agent.

These tools verify generated SQL code for correctness before deployment.
"""

import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Any

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import tool
from src.utils.snowflake_client import SnowflakeClient


@tool
def validate_sql_syntax(sql_code: str) -> Dict[str, Any]:
    """
    Validate SQL syntax by attempting to explain/parse the statement in Snowflake.

    This tool checks if SQL code is syntactically valid by using Snowflake's
    EXPLAIN command which will fail on syntax errors without executing the statement.

    Args:
        sql_code: SQL code to validate

    Returns:
        Dictionary with:
        - valid: bool indicating if syntax is valid
        - errors: list of syntax errors found
        - warnings: list of potential issues
    """
    errors = []
    warnings = []

    # Basic syntax checks before hitting Snowflake
    basic_issues = _check_basic_sql_syntax(sql_code)
    if basic_issues["errors"]:
        errors.extend(basic_issues["errors"])
    if basic_issues["warnings"]:
        warnings.extend(basic_issues["warnings"])

    # If basic checks pass, try Snowflake EXPLAIN
    if not errors:
        try:
            with SnowflakeClient() as client:
                # For DDL statements (CREATE, ALTER, DROP), we can't use EXPLAIN
                # Instead, check if it's valid DDL structure
                sql_upper = sql_code.strip().upper()

                if sql_upper.startswith(("CREATE", "ALTER", "DROP")):
                    # DDL validation - just check structure
                    ddl_result = _validate_ddl_structure(sql_code)
                    errors.extend(ddl_result.get("errors", []))
                    warnings.extend(ddl_result.get("warnings", []))
                elif sql_upper.startswith(("SELECT", "INSERT", "UPDATE", "DELETE", "MERGE")):
                    # Try to explain DML statements
                    try:
                        explain_sql = f"EXPLAIN {sql_code}"
                        client.execute_query(explain_sql)
                    except Exception as e:
                        error_msg = str(e)
                        if "syntax error" in error_msg.lower():
                            errors.append(f"Syntax error: {error_msg}")
                        elif "does not exist" in error_msg.lower():
                            # This is a semantic error, not syntax
                            warnings.append(f"Reference warning: {error_msg}")
                        else:
                            warnings.append(f"Validation warning: {error_msg}")
        except Exception as e:
            warnings.append(f"Could not connect to Snowflake for validation: {str(e)}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "sql_preview": sql_code[:200] + "..." if len(sql_code) > 200 else sql_code
    }


def _check_basic_sql_syntax(sql: str) -> Dict[str, List[str]]:
    """Check basic SQL syntax rules."""
    errors = []
    warnings = []

    # Check for unbalanced parentheses
    open_parens = sql.count("(")
    close_parens = sql.count(")")
    if open_parens != close_parens:
        errors.append(f"Unbalanced parentheses: {open_parens} open, {close_parens} close")

    # Check for unclosed quotes
    single_quotes = sql.count("'") - sql.count("\\'")
    if single_quotes % 2 != 0:
        errors.append("Unclosed single quote detected")

    # Check for common SQL keywords with typos
    sql_upper = sql.upper()
    typo_patterns = [
        (r'\bSELCT\b', 'SELCT should be SELECT'),
        (r'\bFROM\s+WHERE\b', 'Missing table name between FROM and WHERE'),
        (r'\bINSERT\s+VALUES\b', 'INSERT INTO missing INTO or table name'),
        (r'\bUPDATE\s+SET\b', 'UPDATE missing table name'),
    ]

    for pattern, msg in typo_patterns:
        if re.search(pattern, sql_upper):
            errors.append(msg)

    # Check for common issues
    if sql_upper.count("BEGIN") != sql_upper.count("END"):
        warnings.append("Unbalanced BEGIN/END blocks")

    # Check for trailing commas before FROM/WHERE/VALUES
    if re.search(r',\s*(FROM|WHERE|VALUES|SET)\b', sql_upper):
        warnings.append("Possible trailing comma before keyword")

    return {"errors": errors, "warnings": warnings}


def _validate_ddl_structure(sql: str) -> Dict[str, List[str]]:
    """Validate DDL statement structure."""
    errors = []
    warnings = []

    sql_upper = sql.strip().upper()

    # ALTER TABLE validation
    if sql_upper.startswith("ALTER TABLE"):
        if "ADD COLUMN" not in sql_upper and "DROP COLUMN" not in sql_upper and "MODIFY" not in sql_upper:
            if "ADD" not in sql_upper and "DROP" not in sql_upper:
                warnings.append("ALTER TABLE statement may be missing ADD/DROP/MODIFY clause")

    # CREATE PROCEDURE validation
    if sql_upper.startswith("CREATE") and "PROCEDURE" in sql_upper:
        if "RETURNS" not in sql_upper:
            warnings.append("Procedure may be missing RETURNS clause")
        if "BEGIN" not in sql_upper or "END" not in sql_upper:
            errors.append("Procedure missing BEGIN/END block")

    # CREATE TASK validation
    if sql_upper.startswith("CREATE") and "TASK" in sql_upper:
        if "WAREHOUSE" not in sql_upper and "USER_TASK_MANAGED_INITIAL_WAREHOUSE_SIZE" not in sql_upper:
            warnings.append("Task may be missing WAREHOUSE specification")
        if "SCHEDULE" not in sql_upper and "AFTER" not in sql_upper:
            warnings.append("Task may be missing SCHEDULE or AFTER clause")

    return {"errors": errors, "warnings": warnings}


@tool
def check_table_exists(table_name: str, schema_name: str = "DOMAIN", database: str = "DE_AGENT_DEMO") -> Dict[str, Any]:
    """
    Check if a table exists in Snowflake.

    Args:
        table_name: Name of the table to check
        schema_name: Schema name (default: DOMAIN)
        database: Database name (default: DE_AGENT_DEMO)

    Returns:
        Dictionary with:
        - exists: bool indicating if table exists
        - full_name: fully qualified table name
        - column_count: number of columns if exists
        - error: error message if check failed
    """
    full_name = f"{database}.{schema_name}.{table_name}"

    try:
        with SnowflakeClient() as client:
            query = f"""
                SELECT COUNT(*) as cnt
                FROM {database}.INFORMATION_SCHEMA.TABLES
                WHERE TABLE_SCHEMA = '{schema_name}'
                AND TABLE_NAME = '{table_name}'
            """
            result = client.execute_query(query)
            exists = result[0]["CNT"] > 0 if result else False

            column_count = 0
            if exists:
                col_query = f"""
                    SELECT COUNT(*) as cnt
                    FROM {database}.INFORMATION_SCHEMA.COLUMNS
                    WHERE TABLE_SCHEMA = '{schema_name}'
                    AND TABLE_NAME = '{table_name}'
                """
                col_result = client.execute_query(col_query)
                column_count = col_result[0]["CNT"] if col_result else 0

            return {
                "exists": exists,
                "full_name": full_name,
                "column_count": column_count,
                "error": None
            }
    except Exception as e:
        return {
            "exists": False,
            "full_name": full_name,
            "column_count": 0,
            "error": str(e)
        }


@tool
def check_column_exists(table_name: str, column_name: str, schema_name: str = "DOMAIN", database: str = "DE_AGENT_DEMO") -> Dict[str, Any]:
    """
    Check if a column exists in a table.

    Args:
        table_name: Name of the table
        column_name: Name of the column to check
        schema_name: Schema name (default: DOMAIN)
        database: Database name (default: DE_AGENT_DEMO)

    Returns:
        Dictionary with:
        - exists: bool indicating if column exists
        - data_type: column data type if exists
        - is_nullable: whether column allows NULL
        - error: error message if check failed
    """
    try:
        with SnowflakeClient() as client:
            query = f"""
                SELECT
                    DATA_TYPE,
                    IS_NULLABLE,
                    COLUMN_DEFAULT,
                    COMMENT
                FROM {database}.INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = '{schema_name}'
                AND TABLE_NAME = '{table_name}'
                AND COLUMN_NAME = '{column_name.upper()}'
            """
            result = client.execute_query(query)

            if result:
                return {
                    "exists": True,
                    "table": f"{schema_name}.{table_name}",
                    "column": column_name,
                    "data_type": result[0]["DATA_TYPE"],
                    "is_nullable": result[0]["IS_NULLABLE"] == "YES",
                    "default_value": result[0]["COLUMN_DEFAULT"],
                    "comment": result[0]["COMMENT"],
                    "error": None
                }
            else:
                return {
                    "exists": False,
                    "table": f"{schema_name}.{table_name}",
                    "column": column_name,
                    "data_type": None,
                    "is_nullable": None,
                    "default_value": None,
                    "comment": None,
                    "error": None
                }
    except Exception as e:
        return {
            "exists": False,
            "table": f"{schema_name}.{table_name}",
            "column": column_name,
            "error": str(e)
        }


@tool
def compare_code_diff(original_code: str, modified_code: str) -> Dict[str, Any]:
    """
    Compare original and modified code to show differences.

    Args:
        original_code: Original SQL code
        modified_code: Modified SQL code

    Returns:
        Dictionary with:
        - lines_added: number of lines added
        - lines_removed: number of lines removed
        - lines_changed: number of lines modified
        - diff_summary: summary of changes
        - additions: list of added lines
        - removals: list of removed lines
    """
    original_lines = original_code.split('\n')
    modified_lines = modified_code.split('\n')

    # Simple line-by-line comparison
    original_set = set(line.strip() for line in original_lines if line.strip())
    modified_set = set(line.strip() for line in modified_lines if line.strip())

    added = modified_set - original_set
    removed = original_set - modified_set

    # Find lines with "Added by DE Agent" comments
    agent_additions = [
        line for line in modified_lines
        if "Added by DE Agent" in line or "Modified by DE Agent" in line
    ]

    return {
        "original_line_count": len(original_lines),
        "modified_line_count": len(modified_lines),
        "lines_added": len(added),
        "lines_removed": len(removed),
        "net_change": len(modified_lines) - len(original_lines),
        "agent_modification_comments": len(agent_additions),
        "additions_preview": list(added)[:10],  # First 10 additions
        "removals_preview": list(removed)[:10],  # First 10 removals
        "diff_summary": f"Added {len(added)} lines, removed {len(removed)} lines, net change: {len(modified_lines) - len(original_lines)} lines"
    }


@tool
def extract_new_columns_from_alter(alter_sql: str) -> Dict[str, Any]:
    """
    Extract column definitions from ALTER TABLE ADD COLUMN statements.

    Args:
        alter_sql: ALTER TABLE SQL statement(s)

    Returns:
        Dictionary with:
        - columns: list of column definitions extracted
        - tables_affected: list of tables being modified
        - is_valid: whether the ALTER statement is well-formed
    """
    columns = []
    tables = []
    errors = []

    # Split into individual statements
    statements = re.split(r';\s*', alter_sql)

    for stmt in statements:
        stmt = stmt.strip()
        if not stmt:
            continue

        # Extract table name
        table_match = re.search(r'ALTER\s+TABLE\s+(\S+)', stmt, re.IGNORECASE)
        if table_match:
            table_name = table_match.group(1)
            if table_name not in tables:
                tables.append(table_name)

        # Extract column definitions
        # Pattern: ADD COLUMN column_name TYPE [DEFAULT value] [COMMENT 'text']
        col_pattern = r'ADD\s+COLUMN\s+(\w+)\s+(\w+(?:\([^)]+\))?)\s*(?:DEFAULT\s+(\S+))?\s*(?:COMMENT\s+\'([^\']+)\')?'
        col_matches = re.findall(col_pattern, stmt, re.IGNORECASE)

        for match in col_matches:
            columns.append({
                "name": match[0],
                "type": match[1],
                "default": match[2] if match[2] else None,
                "comment": match[3] if len(match) > 3 and match[3] else None
            })

    # Validate
    if not tables:
        errors.append("No ALTER TABLE statement found")
    if not columns:
        errors.append("No ADD COLUMN clauses found")

    return {
        "columns": columns,
        "column_count": len(columns),
        "tables_affected": tables,
        "table_count": len(tables),
        "is_valid": len(errors) == 0,
        "errors": errors
    }


@tool
def verify_foreign_key_target(source_table: str, fk_column: str, target_table: str, target_column: str = "ID", database: str = "DE_AGENT_DEMO") -> Dict[str, Any]:
    """
    Verify that a foreign key relationship target exists.

    This checks if the target table and column exist for a foreign key reference.

    Args:
        source_table: Source table with FK (e.g., "DOMAIN.CLAIMS")
        fk_column: FK column name (e.g., "assigned_investigator_id")
        target_table: Target table (e.g., "REF.INVESTIGATORS")
        target_column: Target column (default: "ID")
        database: Database name (default: DE_AGENT_DEMO)

    Returns:
        Dictionary with:
        - target_exists: whether target table exists
        - target_column_exists: whether target column exists
        - target_column_type: data type of target column
        - recommendation: suggestion for FK setup
    """
    # Parse target table
    if "." in target_table:
        target_schema, target_tbl = target_table.split(".", 1)
    else:
        target_schema = "REF"
        target_tbl = target_table

    try:
        with SnowflakeClient() as client:
            # Check if target table exists
            table_query = f"""
                SELECT COUNT(*) as cnt
                FROM {database}.INFORMATION_SCHEMA.TABLES
                WHERE TABLE_SCHEMA = '{target_schema}'
                AND TABLE_NAME = '{target_tbl}'
            """
            table_result = client.execute_query(table_query)
            target_exists = table_result[0]["CNT"] > 0 if table_result else False

            target_column_exists = False
            target_column_type = None

            if target_exists:
                # Check if target column exists
                col_query = f"""
                    SELECT DATA_TYPE
                    FROM {database}.INFORMATION_SCHEMA.COLUMNS
                    WHERE TABLE_SCHEMA = '{target_schema}'
                    AND TABLE_NAME = '{target_tbl}'
                    AND COLUMN_NAME = '{target_column.upper()}'
                """
                col_result = client.execute_query(col_query)
                if col_result:
                    target_column_exists = True
                    target_column_type = col_result[0]["DATA_TYPE"]

            # Generate recommendation
            if target_exists and target_column_exists:
                recommendation = f"FK relationship is valid: {source_table}.{fk_column} -> {target_table}.{target_column}"
            elif target_exists:
                recommendation = f"Target table exists but column '{target_column}' not found. Available columns should be checked."
            else:
                recommendation = f"Target table '{target_table}' does not exist. Create it before adding FK column."

            return {
                "source_table": source_table,
                "fk_column": fk_column,
                "target_table": f"{target_schema}.{target_tbl}",
                "target_column": target_column,
                "target_exists": target_exists,
                "target_column_exists": target_column_exists,
                "target_column_type": target_column_type,
                "is_valid": target_exists and target_column_exists,
                "recommendation": recommendation,
                "error": None
            }
    except Exception as e:
        return {
            "source_table": source_table,
            "fk_column": fk_column,
            "target_table": target_table,
            "target_column": target_column,
            "target_exists": False,
            "target_column_exists": False,
            "target_column_type": None,
            "is_valid": False,
            "recommendation": "Could not verify FK target",
            "error": str(e)
        }


@tool
def validate_column_type_compatibility(source_type: str, target_type: str) -> Dict[str, Any]:
    """
    Check if two column types are compatible for assignment/comparison.

    Args:
        source_type: Source column data type
        target_type: Target column data type

    Returns:
        Dictionary with:
        - compatible: whether types are compatible
        - requires_cast: whether explicit cast is needed
        - cast_expression: suggested CAST expression if needed
        - notes: additional notes about compatibility
    """
    # Normalize types
    source = source_type.upper().split("(")[0]
    target = target_type.upper().split("(")[0]

    # Define type families
    numeric_types = {"NUMBER", "NUMERIC", "DECIMAL", "INT", "INTEGER", "BIGINT", "SMALLINT", "TINYINT", "FLOAT", "DOUBLE", "REAL"}
    string_types = {"VARCHAR", "CHAR", "STRING", "TEXT"}
    date_types = {"DATE", "DATETIME", "TIMESTAMP", "TIMESTAMP_NTZ", "TIMESTAMP_LTZ", "TIMESTAMP_TZ", "TIME"}
    variant_types = {"VARIANT", "OBJECT", "ARRAY"}

    compatible = False
    requires_cast = False
    cast_expr = None
    notes = []

    # Same type - always compatible
    if source == target:
        compatible = True
        notes.append("Exact type match")
    # Same type family
    elif source in numeric_types and target in numeric_types:
        compatible = True
        notes.append("Both are numeric types")
        if source != target:
            requires_cast = True
            cast_expr = f"CAST(column AS {target_type})"
    elif source in string_types and target in string_types:
        compatible = True
        notes.append("Both are string types")
    elif source in date_types and target in date_types:
        compatible = True
        requires_cast = True
        cast_expr = f"CAST(column AS {target_type})"
        notes.append("Date/time types may need explicit cast")
    elif source in variant_types and target in variant_types:
        compatible = True
        notes.append("Both are semi-structured types")
    # Cross-family conversions
    elif source in string_types and target in numeric_types:
        compatible = True
        requires_cast = True
        cast_expr = f"TRY_CAST(column AS {target_type})"
        notes.append("String to numeric requires TRY_CAST for safety")
    elif source in numeric_types and target in string_types:
        compatible = True
        requires_cast = True
        cast_expr = f"CAST(column AS {target_type})"
        notes.append("Numeric to string is safe but may need formatting")
    elif source == "VARIANT":
        compatible = True
        requires_cast = True
        cast_expr = f"column::{target_type}"
        notes.append("VARIANT can be cast to most types using :: notation")
    elif target == "VARIANT":
        compatible = True
        notes.append("Most types can be stored in VARIANT")
    else:
        compatible = False
        notes.append(f"Type conversion from {source} to {target} may not be safe")

    return {
        "source_type": source_type,
        "target_type": target_type,
        "compatible": compatible,
        "requires_cast": requires_cast,
        "cast_expression": cast_expr,
        "notes": notes
    }


@tool
def generate_test_case(test_type: str, table_name: str, column_name: str, expected_type: str = None) -> Dict[str, Any]:
    """
    Generate a test case SQL for validating a schema change.

    Args:
        test_type: Type of test ("column_exists", "null_check", "default_value", "data_type")
        table_name: Table to test (e.g., "DOMAIN.CLAIMS")
        column_name: Column to test
        expected_type: Expected data type for data_type tests

    Returns:
        Dictionary with:
        - test_sql: SQL to run for the test
        - expected_result: what the result should be
        - test_description: human-readable description
    """
    # Parse table name
    if "." in table_name:
        parts = table_name.split(".")
        if len(parts) == 2:
            schema, table = parts
            full_table = f"DE_AGENT_DEMO.{schema}.{table}"
        else:
            full_table = table_name
    else:
        full_table = f"DE_AGENT_DEMO.DOMAIN.{table_name}"

    tests = {
        "column_exists": {
            "sql": f"""
SELECT COUNT(*) as column_exists
FROM DE_AGENT_DEMO.INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_NAME = '{table_name.split('.')[-1].upper()}'
AND COLUMN_NAME = '{column_name.upper()}'
""",
            "expected": "column_exists = 1",
            "description": f"Verify column {column_name} exists in {table_name}"
        },
        "null_check": {
            "sql": f"""
SELECT COUNT(*) as null_count
FROM {full_table}
WHERE {column_name} IS NULL
""",
            "expected": "Returns count of NULL values (check against business rules)",
            "description": f"Count NULL values in {column_name}"
        },
        "default_value": {
            "sql": f"""
SELECT COLUMN_DEFAULT
FROM DE_AGENT_DEMO.INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_NAME = '{table_name.split('.')[-1].upper()}'
AND COLUMN_NAME = '{column_name.upper()}'
""",
            "expected": "Returns the default value for the column",
            "description": f"Check default value for {column_name}"
        },
        "data_type": {
            "sql": f"""
SELECT DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, NUMERIC_PRECISION, NUMERIC_SCALE
FROM DE_AGENT_DEMO.INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_NAME = '{table_name.split('.')[-1].upper()}'
AND COLUMN_NAME = '{column_name.upper()}'
""",
            "expected": f"DATA_TYPE should be {expected_type}" if expected_type else "Verify data type matches specification",
            "description": f"Verify data type of {column_name} is {expected_type or 'as expected'}"
        },
        "sample_data": {
            "sql": f"""
SELECT {column_name}, COUNT(*) as cnt
FROM {full_table}
WHERE {column_name} IS NOT NULL
GROUP BY {column_name}
ORDER BY cnt DESC
LIMIT 10
""",
            "expected": "Returns distribution of values",
            "description": f"Sample data distribution for {column_name}"
        }
    }

    if test_type not in tests:
        return {
            "error": f"Unknown test type: {test_type}. Valid types: {list(tests.keys())}",
            "test_sql": None,
            "expected_result": None,
            "test_description": None
        }

    test = tests[test_type]
    return {
        "test_type": test_type,
        "table_name": table_name,
        "column_name": column_name,
        "test_sql": test["sql"].strip(),
        "expected_result": test["expected"],
        "test_description": test["description"],
        "error": None
    }


# Export all tools
VALIDATION_TOOLS = [
    validate_sql_syntax,
    check_table_exists,
    check_column_exists,
    compare_code_diff,
    extract_new_columns_from_alter,
    verify_foreign_key_target,
    validate_column_type_compatibility,
    generate_test_case,
]
