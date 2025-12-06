"""Code generation tools for Strands Agents to create SQL modifications."""

import sys
from pathlib import Path
from typing import List, Dict

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import tool
from src.utils import code_generator_utils as cgu


@tool
def generate_alter_table_statement(table_name: str, columns_json: str) -> dict:
    """Generate ALTER TABLE ADD COLUMN statements for new columns.

    Args:
        table_name: Fully qualified table name (e.g., 'DOMAIN.CLAIMS')
        columns_json: JSON string of columns list, each with: name, type, nullable (optional), default (optional), comment (optional)
                     Example: '[{"name": "new_col", "type": "VARCHAR(100)", "nullable": true}]'

    Returns:
        Dictionary with generated DDL statements
    """
    import json
    try:
        columns = json.loads(columns_json)
        ddl = cgu.generate_alter_table_add_columns(table_name, columns, separate_statements=True)

        # Add rollback comment
        rollback_cols = ', '.join([c['name'] for c in columns])
        rollback = f"-- ROLLBACK: ALTER TABLE {table_name} DROP COLUMN {rollback_cols};"

        return {
            "success": True,
            "table": table_name,
            "ddl": ddl,
            "rollback": rollback,
            "column_count": len(columns)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def insert_code_at_line_number(sql_code: str, line_number: int, code_to_insert: str) -> dict:
    """Insert new code AFTER a specified line number.

    Args:
        sql_code: Original SQL code
        line_number: Line number to insert after (1-indexed)
        code_to_insert: Code to insert (will be indented to match)

    Returns:
        Dictionary with modified SQL
    """
    try:
        modified = cgu.insert_at_line(sql_code, line_number, code_to_insert)
        original_lines = len(sql_code.split('\n'))
        new_lines = len(modified.split('\n'))

        return {
            "success": True,
            "modified_sql": modified,
            "inserted_after_line": line_number,
            "original_line_count": original_lines,
            "new_line_count": new_lines,
            "lines_added": new_lines - original_lines
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def replace_code_block(sql_code: str, start_line: int, end_line: int, replacement_code: str) -> dict:
    """Replace a range of lines with new code.

    Args:
        sql_code: Original SQL code
        start_line: First line to replace (1-indexed)
        end_line: Last line to replace (1-indexed, inclusive)
        replacement_code: New code to put in place

    Returns:
        Dictionary with modified SQL
    """
    try:
        modified = cgu.replace_line_range(sql_code, start_line, end_line, replacement_code)
        original_lines = len(sql_code.split('\n'))
        new_lines = len(modified.split('\n'))

        return {
            "success": True,
            "modified_sql": modified,
            "replaced_lines": f"{start_line}-{end_line}",
            "original_line_count": original_lines,
            "new_line_count": new_lines,
            "line_change": new_lines - original_lines
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def add_documentation_comment(sql_code: str, line_number: int, comment: str) -> dict:
    """Add a documentation comment before a specified line.

    Args:
        sql_code: Original SQL code
        line_number: Line number to add comment before (1-indexed)
        comment: Comment text (without --)

    Returns:
        Dictionary with modified SQL
    """
    try:
        lines = sql_code.split('\n')
        if line_number < 1 or line_number > len(lines) + 1:
            return {"success": False, "error": f"Line number {line_number} out of range"}

        # Get indentation from target line
        if line_number <= len(lines):
            indent = cgu.extract_indentation(lines[line_number - 1])
        else:
            indent = ''

        comment_line = f"{indent}-- {comment}"
        lines.insert(line_number - 1, comment_line)

        return {
            "success": True,
            "modified_sql": '\n'.join(lines),
            "comment_added_at_line": line_number
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def format_column_list_for_insert(column_names: str, indent_spaces: int = 8) -> dict:
    """Format a list of column names for SQL INSERT/SELECT statements.

    Args:
        column_names: Comma-separated column names
        indent_spaces: Number of spaces to indent each column

    Returns:
        Dictionary with formatted column list
    """
    try:
        columns = [c.strip() for c in column_names.split(',') if c.strip()]
        formatted = cgu.format_column_list(columns, indent_spaces, with_trailing_comma=True)

        return {
            "success": True,
            "formatted_columns": formatted,
            "column_count": len(columns)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def wrap_sql_in_transaction(sql_code: str, include_rollback_guidance: bool = True) -> dict:
    """Wrap SQL statements in BEGIN/COMMIT transaction block.

    Args:
        sql_code: SQL statements to wrap
        include_rollback_guidance: Whether to include rollback comments

    Returns:
        Dictionary with wrapped SQL
    """
    try:
        wrapped = cgu.wrap_in_transaction(sql_code, include_rollback_guidance)
        return {
            "success": True,
            "wrapped_sql": wrapped
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def add_agent_modification_header(sql_code: str, change_request_id: str, summary: str) -> dict:
    """Add a header documenting agent-made modifications.

    Args:
        sql_code: SQL code to add header to
        change_request_id: Change request or ticket ID
        summary: Brief summary of changes

    Returns:
        Dictionary with modified SQL including header
    """
    try:
        modified = cgu.add_agent_header(sql_code, "DE Agent - Code Generator", change_request_id, summary)
        return {
            "success": True,
            "modified_sql": modified
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def insert_columns_into_list(sql_code: str, list_start_line: int, new_columns: str, after_column: str = None) -> dict:
    """Insert new columns into an existing column list in SQL.

    Args:
        sql_code: Original SQL code
        list_start_line: Line number where the column list starts
        new_columns: Comma-separated new column names to add
        after_column: Column name to insert after (optional)

    Returns:
        Dictionary with modified SQL
    """
    try:
        columns = [c.strip() for c in new_columns.split(',') if c.strip()]
        modified = cgu.insert_columns_in_list(
            sql_code,
            list_start_line,
            columns,
            after_column=after_column
        )

        return {
            "success": True,
            "modified_sql": modified,
            "columns_inserted": columns
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def generate_validation_insert(
    table_name: str,
    source_table: str,
    column_name: str,
    validation_type: str,
    error_code: str,
    error_message: str
) -> dict:
    """Generate a validation INSERT statement for the error log.

    Args:
        table_name: Error log table (e.g., 'DOMAIN.ERROR_LOG')
        source_table: Source table being validated (e.g., 'STAGE.CLAIMS')
        column_name: Column being validated
        validation_type: Type of validation (NULL_CHECK, RANGE_CHECK, FK_CHECK, etc.)
        error_code: Error code for this validation
        error_message: Human-readable error message

    Returns:
        Dictionary with generated INSERT statement
    """
    try:
        sql = f"""INSERT INTO {table_name} (
    batch_id, source_table, source_record_id, source_claim_number,
    error_category, error_code, error_severity, error_message,
    field_name, field_value
)
SELECT
    :P_BATCH_ID,
    '{source_table}',
    s.claim_id,
    s.claim_number,
    'VALIDATION',
    '{error_code}',
    'WARNING',
    '{error_message}',
    '{column_name}',
    s.{column_name}::VARCHAR
FROM {source_table} s
WHERE (s.batch_id LIKE :P_BATCH_ID || '%' OR :P_BATCH_ID = 'ALL')
  AND /* Add validation condition here */;"""

        return {
            "success": True,
            "validation_sql": sql,
            "validation_type": validation_type
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def generate_derived_column_case(
    column_name: str,
    source_expression: str,
    alias: str = None,
    null_handling: str = "NULL"
) -> dict:
    """Generate a CASE statement for a derived column.

    Args:
        column_name: Source column to derive from
        source_expression: Expression to calculate value
        alias: Alias for the derived column
        null_handling: What to return when source is NULL

    Returns:
        Dictionary with CASE statement
    """
    try:
        case_sql = f"""CASE
    WHEN {column_name} IS NOT NULL THEN {source_expression}
    ELSE {null_handling}
END AS {alias or column_name + '_derived'}"""

        return {
            "success": True,
            "case_statement": case_sql
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# Export all code generation tools
CODE_GENERATION_TOOLS = [
    generate_alter_table_statement,
    insert_code_at_line_number,
    replace_code_block,
    add_documentation_comment,
    format_column_list_for_insert,
    wrap_sql_in_transaction,
    add_agent_modification_header,
    insert_columns_into_list,
    generate_validation_insert,
    generate_derived_column_case,
]
