"""Code generation utilities for modifying SQL code."""

import re
from typing import List, Dict, Optional


def extract_indentation(line: str) -> str:
    """Get the leading whitespace from a line.

    Args:
        line: A line of code

    Returns:
        String of leading spaces/tabs
    """
    match = re.match(r'^(\s*)', line)
    return match.group(1) if match else ''


def insert_at_line(sql: str, line_number: int, new_code: str, match_indent: bool = True) -> str:
    """Insert new code AFTER the specified line.

    Args:
        sql: Original SQL code
        line_number: Line number to insert after (1-indexed)
        new_code: Code to insert
        match_indent: Whether to match the indentation of the target line

    Returns:
        Modified SQL code with new_code inserted
    """
    lines = sql.split('\n')

    if line_number < 1 or line_number > len(lines):
        raise ValueError(f"Line number {line_number} out of range (1-{len(lines)})")

    # Get indentation from target line
    if match_indent and line_number <= len(lines):
        indent = extract_indentation(lines[line_number - 1])
    else:
        indent = ''

    # Apply indentation to each line of new_code
    new_code_lines = new_code.split('\n')
    indented_new_code = '\n'.join(indent + line if line.strip() else line for line in new_code_lines)

    # Insert after the specified line
    lines.insert(line_number, indented_new_code)

    return '\n'.join(lines)


def replace_line_range(sql: str, start_line: int, end_line: int, new_code: str) -> str:
    """Replace lines start_line through end_line with new_code.

    Args:
        sql: Original SQL code
        start_line: First line to replace (1-indexed)
        end_line: Last line to replace (1-indexed, inclusive)
        new_code: Replacement code

    Returns:
        Modified SQL code
    """
    lines = sql.split('\n')

    if start_line < 1 or end_line > len(lines) or start_line > end_line:
        raise ValueError(f"Invalid line range: {start_line}-{end_line} (file has {len(lines)} lines)")

    # Get indentation from start line
    indent = extract_indentation(lines[start_line - 1])

    # Apply indentation to new code
    new_code_lines = new_code.split('\n')
    indented_new_code = [indent + line if line.strip() else line for line in new_code_lines]

    # Replace the range
    result_lines = lines[:start_line - 1] + indented_new_code + lines[end_line:]

    return '\n'.join(result_lines)


def format_column_list(columns: List[str], indent: int = 4, with_trailing_comma: bool = True) -> str:
    """Format a list of column names with proper SQL syntax.

    Args:
        columns: List of column names or expressions
        indent: Number of spaces to indent each column
        with_trailing_comma: Whether to add trailing comma on last item

    Returns:
        Formatted column list string
    """
    indent_str = ' ' * indent
    lines = []

    for i, col in enumerate(columns):
        if i < len(columns) - 1:
            lines.append(f"{indent_str}{col},")
        else:
            if with_trailing_comma:
                lines.append(f"{indent_str}{col},")
            else:
                lines.append(f"{indent_str}{col}")

    return '\n'.join(lines)


def add_sql_comment(code: str, comment: str, position: str = 'before') -> str:
    """Add a SQL comment to code.

    Args:
        code: The code to comment
        comment: Comment text
        position: 'before' or 'inline'

    Returns:
        Code with comment added
    """
    if position == 'before':
        return f"-- {comment}\n{code}"
    else:
        # Add inline comment to first line
        lines = code.split('\n')
        if lines:
            lines[0] = f"{lines[0]}  -- {comment}"
        return '\n'.join(lines)


def generate_alter_table_add_columns(
    table_name: str,
    columns: List[Dict],
    separate_statements: bool = False
) -> str:
    """Generate ALTER TABLE ADD COLUMN statement(s).

    Args:
        table_name: Fully qualified table name (e.g., 'DOMAIN.CLAIMS')
        columns: List of dicts with keys: name, type, nullable (optional), default (optional)
        separate_statements: If True, generate separate ALTER for each column

    Returns:
        ALTER TABLE statement(s) as string
    """
    if separate_statements:
        statements = []
        for col in columns:
            col_def = _format_column_definition(col)
            statements.append(f"ALTER TABLE {table_name} ADD COLUMN {col_def};")
        return '\n'.join(statements)
    else:
        col_defs = [_format_column_definition(col) for col in columns]
        cols_str = ',\n    '.join(col_defs)
        return f"ALTER TABLE {table_name} ADD\n    {cols_str};"


def _format_column_definition(col: Dict) -> str:
    """Format a single column definition for ALTER/CREATE statements.

    Args:
        col: Dict with name, type, nullable, default, comment

    Returns:
        Column definition string
    """
    parts = [col['name'], col['type']]

    if col.get('nullable') is False:
        parts.append('NOT NULL')

    if 'default' in col and col['default'] is not None:
        parts.append(f"DEFAULT {col['default']}")

    if 'comment' in col and col['comment']:
        parts.append(f"COMMENT '{col['comment']}'")

    return ' '.join(parts)


def wrap_in_transaction(sql: str, include_rollback: bool = True) -> str:
    """Wrap SQL in transaction BEGIN/COMMIT.

    Args:
        sql: SQL statements to wrap
        include_rollback: Include commented rollback guidance

    Returns:
        SQL wrapped in transaction
    """
    header = """-- Migration Script
-- Generated by DE Agent
-- ============================================

BEGIN TRANSACTION;

"""

    footer = """

COMMIT;
"""

    if include_rollback:
        footer += """

-- ============================================
-- ROLLBACK COMMANDS (if needed):
-- ============================================
-- ROLLBACK;
-- See individual rollback sections below for specific undo operations
"""

    return header + sql + footer


def generate_rollback_comment(change_type: str, details: str) -> str:
    """Generate a rollback comment for a change.

    Args:
        change_type: Type of change (ALTER, MODIFY PROCEDURE, etc.)
        details: Specific details for rollback

    Returns:
        Comment string with rollback instructions
    """
    return f"""
-- ROLLBACK: {change_type}
-- {details}
"""


def insert_columns_in_list(
    sql: str,
    list_start_line: int,
    new_columns: List[str],
    before_column: Optional[str] = None,
    after_column: Optional[str] = None
) -> str:
    """Insert new columns into an existing column list in SQL.

    Args:
        sql: Original SQL
        list_start_line: Line where column list starts
        new_columns: New column names/expressions to add
        before_column: Insert before this column (pattern match)
        after_column: Insert after this column (pattern match)

    Returns:
        Modified SQL with columns inserted
    """
    lines = sql.split('\n')

    # Find the column to insert before/after
    insert_line = None
    for i in range(list_start_line - 1, min(list_start_line + 50, len(lines))):
        line = lines[i]
        if before_column and before_column.upper() in line.upper():
            insert_line = i  # Insert before this line
            break
        if after_column and after_column.upper() in line.upper():
            insert_line = i + 1  # Insert after this line
            break

    if insert_line is None:
        # Default: insert after list_start_line
        insert_line = list_start_line

    # Get indentation
    indent = extract_indentation(lines[insert_line]) if insert_line < len(lines) else '    '

    # Format new columns
    new_col_lines = [f"{indent}{col}," for col in new_columns]

    # Insert
    for j, new_line in enumerate(new_col_lines):
        lines.insert(insert_line + j, new_line)

    return '\n'.join(lines)


def add_agent_header(sql: str, agent_name: str, change_request_id: str, summary: str) -> str:
    """Add a header comment documenting agent-generated changes.

    Args:
        sql: The SQL code
        agent_name: Name of the agent that made changes
        change_request_id: CR or ticket ID
        summary: Summary of changes

    Returns:
        SQL with header added
    """
    header = f"""-- ============================================
-- Modified by: {agent_name}
-- Change Request: {change_request_id}
-- Summary: {summary}
-- ============================================

"""
    return header + sql
