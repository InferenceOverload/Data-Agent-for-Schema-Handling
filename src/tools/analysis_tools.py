"""Analysis tools for Strands Agents to understand SQL code impact."""

import sys
from pathlib import Path

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import tool
from src.utils.sql_parser import SQLParser

parser = SQLParser()


@tool
def extract_table_references_from_sql(sql_code: str) -> dict:
    """Extract all table names referenced in SQL code.

    Args:
        sql_code: SQL code to analyze

    Returns:
        Dictionary with list of table references
    """
    try:
        tables = parser.extract_table_references(sql_code)
        return {"success": True, "tables": tables, "count": len(tables)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def extract_columns_from_select_clause(sql_code: str) -> dict:
    """Extract column names from SELECT clause.

    Args:
        sql_code: SQL SELECT statement

    Returns:
        Dictionary with list of columns
    """
    try:
        columns = parser.extract_columns_from_select(sql_code)
        return {"success": True, "columns": columns, "count": len(columns)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def find_pattern_in_sql(sql_code: str, search_pattern: str) -> dict:
    """Find line numbers where a pattern appears in SQL.

    Args:
        sql_code: SQL code to search
        search_pattern: Regex pattern to find (e.g., 'INSERT INTO', 'MERGE', 'CASE')

    Returns:
        Dictionary with matching line numbers
    """
    try:
        lines = parser.find_line_with_pattern(sql_code, search_pattern)
        return {"success": True, "pattern": search_pattern, "matching_lines": lines, "count": len(lines)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def get_sql_line_range(sql_code: str, start_line: int, end_line: int) -> dict:
    """Extract specific lines from SQL code with line numbers.

    Args:
        sql_code: SQL code
        start_line: Starting line number (1-indexed)
        end_line: Ending line number (1-indexed)

    Returns:
        Dictionary with extracted lines
    """
    try:
        lines = parser.get_line_range(sql_code, start_line, end_line)
        return {"success": True, "start_line": start_line, "end_line": end_line, "code": lines}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def analyze_insert_statements(sql_code: str) -> dict:
    """Find all INSERT statements and their locations.

    Args:
        sql_code: SQL code to analyze

    Returns:
        Dictionary with INSERT statement details including line numbers and target tables
    """
    try:
        inserts = parser.find_insert_statements(sql_code)
        return {"success": True, "insert_statements": inserts, "count": len(inserts)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def analyze_merge_statements(sql_code: str) -> dict:
    """Find all MERGE statements and their locations.

    Args:
        sql_code: SQL code to analyze

    Returns:
        Dictionary with MERGE statement details including line numbers and target tables
    """
    try:
        merges = parser.find_merge_statements(sql_code)
        return {"success": True, "merge_statements": merges, "count": len(merges)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def count_sql_lines(sql_code: str) -> dict:
    """Count total lines in SQL code.

    Args:
        sql_code: SQL code

    Returns:
        Dictionary with line count
    """
    try:
        count = parser.count_lines(sql_code)
        return {"success": True, "line_count": count}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def find_variable_declarations(sql_code: str) -> dict:
    """Find all variable declarations in a stored procedure.

    Args:
        sql_code: SQL procedure code

    Returns:
        Dictionary with variable declarations and their line numbers
    """
    try:
        declarations = parser.find_variable_declarations(sql_code)
        return {"success": True, "declarations": declarations, "count": len(declarations)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def find_code_sections(sql_code: str) -> dict:
    """Find major sections in SQL code marked by comment headers.

    Args:
        sql_code: SQL code to analyze

    Returns:
        Dictionary with section names and their starting line numbers
    """
    try:
        sections = parser.find_sections(sql_code)
        return {"success": True, "sections": sections, "count": len(sections)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def find_case_statements(sql_code: str) -> dict:
    """Find all CASE statements in SQL code (often used for derived columns).

    Args:
        sql_code: SQL code to analyze

    Returns:
        Dictionary with CASE statement locations
    """
    try:
        cases = parser.find_case_statements(sql_code)
        return {"success": True, "case_statements": cases, "count": len(cases)}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def analyze_column_list_after_insert(sql_code: str, insert_line_number: int) -> dict:
    """Find the column list that follows an INSERT INTO statement.

    Args:
        sql_code: SQL code
        insert_line_number: Line number of the INSERT INTO statement

    Returns:
        Dictionary with column list line range
    """
    try:
        result = parser.find_column_list_in_insert(sql_code, insert_line_number)
        return {"success": True, **result}
    except Exception as e:
        return {"success": False, "error": str(e)}


# Export all analysis tools
ANALYSIS_TOOLS = [
    extract_table_references_from_sql,
    extract_columns_from_select_clause,
    find_pattern_in_sql,
    get_sql_line_range,
    analyze_insert_statements,
    analyze_merge_statements,
    count_sql_lines,
    find_variable_declarations,
    find_code_sections,
    find_case_statements,
    analyze_column_list_after_insert,
]
