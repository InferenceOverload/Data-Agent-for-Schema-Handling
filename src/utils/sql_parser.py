"""SQL parsing utilities for analyzing procedures and tasks."""

import re
from typing import Dict, List, Tuple


class SQLParser:
    """Utilities for parsing and analyzing SQL code."""

    @staticmethod
    def extract_table_references(sql: str) -> List[str]:
        """Extract all table names referenced in SQL.

        Args:
            sql: SQL code to analyze

        Returns:
            List of unique table names (schema.table format)
        """
        # Pattern to match schema.table references
        pattern = r'\b([A-Z_]+\.[A-Z_]+)\b'
        matches = re.findall(pattern, sql, re.IGNORECASE)
        # Filter out common false positives
        excluded = {'AS.VARCHAR', 'IS.NULL', 'NOT.NULL', 'AND.NOT', 'OR.NOT'}
        filtered = [m.upper() for m in matches if m.upper() not in excluded]
        return list(set(filtered))

    @staticmethod
    def extract_columns_from_select(sql: str) -> List[str]:
        """Extract column names from SELECT clause.

        Args:
            sql: SQL SELECT statement

        Returns:
            List of column names
        """
        # Find SELECT...FROM
        match = re.search(r'SELECT\s+(.*?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
        if not match:
            return []

        select_clause = match.group(1)

        # Split by comma, clean up
        columns = []
        for col in select_clause.split(','):
            col = col.strip()
            # Extract column name (handle aliases with AS)
            if ' AS ' in col.upper():
                # Get the alias (what comes after AS)
                parts = re.split(r'\s+AS\s+', col, flags=re.IGNORECASE)
                if len(parts) > 1:
                    col = parts[-1].strip()
            # Remove table prefixes (t.column_name -> column_name)
            if '.' in col:
                col = col.split('.')[-1]
            # Clean up any remaining whitespace or special chars
            col = re.sub(r'[^\w_]', '', col)
            if col:
                columns.append(col)

        return columns

    @staticmethod
    def find_line_with_pattern(sql: str, pattern: str) -> List[int]:
        """Find line numbers containing a specific pattern.

        Args:
            sql: SQL code
            pattern: Pattern to search for (regex)

        Returns:
            List of line numbers (1-indexed)
        """
        lines = sql.split('\n')
        matches = []
        for i, line in enumerate(lines, start=1):
            if re.search(pattern, line, re.IGNORECASE):
                matches.append(i)
        return matches

    @staticmethod
    def get_line_range(sql: str, start_line: int, end_line: int) -> str:
        """Extract specific line range from SQL.

        Args:
            sql: SQL code
            start_line: Starting line (1-indexed)
            end_line: Ending line (1-indexed)

        Returns:
            Lines in range with line numbers
        """
        lines = sql.split('\n')
        if start_line < 1:
            start_line = 1
        if end_line > len(lines):
            end_line = len(lines)

        result_lines = []
        for i in range(start_line - 1, end_line):
            result_lines.append(f"{i + 1:4d} | {lines[i]}")

        return '\n'.join(result_lines)

    @staticmethod
    def count_lines(sql: str) -> int:
        """Count number of lines in SQL code."""
        return len(sql.split('\n'))

    @staticmethod
    def find_insert_statements(sql: str) -> List[Dict]:
        """Find all INSERT statements in SQL.

        Returns:
            List of dicts with line_number, table_name, columns
        """
        lines = sql.split('\n')
        inserts = []

        for i, line in enumerate(lines, start=1):
            if re.search(r'\bINSERT\s+INTO\b', line, re.IGNORECASE):
                # Try to extract table name
                match = re.search(r'INSERT\s+INTO\s+([A-Z_\.]+)', line, re.IGNORECASE)
                table = match.group(1) if match else "unknown"
                inserts.append({
                    "line_number": i,
                    "table_name": table,
                    "line_text": line.strip()
                })

        return inserts

    @staticmethod
    def find_merge_statements(sql: str) -> List[Dict]:
        """Find all MERGE statements in SQL."""
        lines = sql.split('\n')
        merges = []

        for i, line in enumerate(lines, start=1):
            if re.search(r'\bMERGE\s+INTO\b', line, re.IGNORECASE):
                match = re.search(r'MERGE\s+INTO\s+([A-Z_\.]+)', line, re.IGNORECASE)
                table = match.group(1) if match else "unknown"
                merges.append({
                    "line_number": i,
                    "table_name": table,
                    "line_text": line.strip()
                })

        return merges

    @staticmethod
    def find_variable_declarations(sql: str) -> List[Dict]:
        """Find variable declarations in SQL procedure.

        Returns:
            List of dicts with line_number, variable_name, type
        """
        lines = sql.split('\n')
        declarations = []

        for i, line in enumerate(lines, start=1):
            # Match patterns like: variable_name TYPE DEFAULT value
            match = re.search(r'\b(v_\w+|p_\w+)\s+(\w+)', line, re.IGNORECASE)
            if match:
                declarations.append({
                    "line_number": i,
                    "variable_name": match.group(1),
                    "type": match.group(2),
                    "line_text": line.strip()
                })

        return declarations

    @staticmethod
    def find_sections(sql: str) -> List[Dict]:
        """Find major sections in SQL code marked by comments.

        Returns:
            List of dicts with line_number, section_name
        """
        lines = sql.split('\n')
        sections = []

        for i, line in enumerate(lines, start=1):
            # Look for section markers like -- ====== Section Name ======
            if re.search(r'[-=]{3,}.*[-=]{3,}', line):
                # Try to extract section name from this or next line
                section_name = line.strip().strip('-=').strip()
                if not section_name and i < len(lines):
                    section_name = lines[i].strip().strip('-').strip()
                if section_name:
                    sections.append({
                        "line_number": i,
                        "section_name": section_name
                    })

        return sections

    @staticmethod
    def find_case_statements(sql: str) -> List[Dict]:
        """Find CASE statements in SQL."""
        lines = sql.split('\n')
        cases = []

        for i, line in enumerate(lines, start=1):
            if re.search(r'\bCASE\b', line, re.IGNORECASE):
                cases.append({
                    "line_number": i,
                    "line_text": line.strip()
                })

        return cases

    @staticmethod
    def find_column_list_in_insert(sql: str, start_line: int) -> Dict:
        """Find the column list following an INSERT INTO statement.

        Args:
            sql: Full SQL code
            start_line: Line number of INSERT INTO

        Returns:
            Dict with column_list_start, column_list_end, columns
        """
        lines = sql.split('\n')
        if start_line < 1 or start_line > len(lines):
            return {"error": "Invalid start line"}

        # Look for opening paren after INSERT INTO
        in_parens = 0
        columns = []
        column_start = None
        column_end = None

        for i in range(start_line - 1, min(start_line + 20, len(lines))):
            line = lines[i]
            for j, char in enumerate(line):
                if char == '(':
                    if in_parens == 0:
                        column_start = i + 1
                    in_parens += 1
                elif char == ')':
                    in_parens -= 1
                    if in_parens == 0:
                        column_end = i + 1
                        break
            if column_end:
                break

        return {
            "column_list_start": column_start,
            "column_list_end": column_end
        }
