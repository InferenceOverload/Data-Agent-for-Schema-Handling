"""
Procedure Modifier - Applies targeted modifications to stored procedure DDL.

This module implements a sectional modification approach to handle large procedures
without hitting LLM token limits. Changes are applied from bottom to top to preserve
line numbers.
"""

import re
import json
from typing import List, Dict, Optional, Tuple
from pathlib import Path


def get_line_range(sql: str, start: int, end: int) -> str:
    """Extract lines from SQL.

    Args:
        sql: Full SQL code
        start: Start line (1-indexed)
        end: End line (1-indexed, inclusive)

    Returns:
        Extracted lines as string
    """
    lines = sql.split('\n')
    return '\n'.join(lines[start-1:end])


def insert_after_line(sql: str, line_number: int, new_code: str) -> str:
    """Insert code after a specific line.

    Args:
        sql: Full SQL code
        line_number: Line to insert after (1-indexed)
        new_code: Code to insert

    Returns:
        Modified SQL
    """
    lines = sql.split('\n')
    if line_number < 1 or line_number > len(lines):
        return sql

    # Get indentation from target line
    target_line = lines[line_number - 1]
    indent = len(target_line) - len(target_line.lstrip())
    indent_str = ' ' * indent

    # Apply indentation to new code
    new_lines = []
    for line in new_code.split('\n'):
        if line.strip():
            new_lines.append(indent_str + line.lstrip())
        else:
            new_lines.append('')

    # Insert after the line
    result = lines[:line_number] + new_lines + lines[line_number:]
    return '\n'.join(result)


def replace_lines(sql: str, start: int, end: int, new_code: str) -> str:
    """Replace a range of lines with new code.

    Args:
        sql: Full SQL code
        start: Start line (1-indexed)
        end: End line (1-indexed, inclusive)
        new_code: Replacement code

    Returns:
        Modified SQL
    """
    lines = sql.split('\n')
    if start < 1 or end > len(lines):
        return sql

    # Get indentation from start line
    target_line = lines[start - 1]
    indent = len(target_line) - len(target_line.lstrip())
    indent_str = ' ' * indent

    # Apply indentation to new code
    new_lines = []
    for line in new_code.split('\n'):
        if line.strip():
            new_lines.append(indent_str + line.lstrip())
        else:
            new_lines.append('')

    # Replace the range
    result = lines[:start-1] + new_lines + lines[end:]
    return '\n'.join(result)


def find_line_with_pattern(sql: str, pattern: str, start_after: int = 0) -> Optional[int]:
    """Find line number containing a pattern.

    Args:
        sql: SQL code
        pattern: Pattern to search for
        start_after: Start searching after this line

    Returns:
        Line number (1-indexed) or None
    """
    lines = sql.split('\n')
    for i, line in enumerate(lines[start_after:], start=start_after + 1):
        if pattern.upper() in line.upper():
            return i
    return None


class ProcedureModifier:
    """Applies targeted modifications to stored procedure DDL."""

    def __init__(self, new_columns: List[Dict], change_request_id: str = "CR-2024-001"):
        """Initialize with new column specifications.

        Args:
            new_columns: List of column specs with name, type, description, transformation
            change_request_id: Change request ID for documentation
        """
        self.new_columns = new_columns
        self.change_request_id = change_request_id
        self.modifications_made = []

    def modify_procedure(self, original_ddl: str) -> Tuple[str, List[Dict]]:
        """Apply all modifications to the procedure.

        Args:
            original_ddl: Original procedure DDL from Snowflake

        Returns:
            Tuple of (modified DDL, list of modifications made)
        """
        ddl = original_ddl
        self.modifications_made = []

        # Apply changes from bottom to top to preserve line numbers
        # Order matters - we process from bottom of file to top
        # For INSERT statements, we need to add to SELECT list before column list
        # because adding to column list shifts line numbers for the SELECT
        modifications = [
            self._add_scd_change_detection,      # SCD change detection (~line 336)
            self._add_insert_select_changed,     # SELECT for second INSERT
            self._add_insert_columns_changed,    # column list for second INSERT
            self._add_insert_select_new,         # SELECT for first INSERT
            self._add_insert_columns_new,        # column list for first INSERT
            self._add_derived_transformations,   # derived columns (~line 287)
            self._add_source_columns,            # source columns (~line 229)
            self._add_new_validations,           # validation rules (~line 183)
            self._add_null_validation,           # NULL checks (~line 83)
            self._add_variable_declarations,     # variables (~line 23)
        ]

        for mod_func in modifications:
            ddl = mod_func(ddl)

        # Add modification header
        header = f"""-- ============================================
-- Modified by: DE Agent - Code Generator
-- Change Request: {self.change_request_id}
-- Columns Added: {', '.join(c['name'] for c in self.new_columns)}
-- Modifications: {len(self.modifications_made)}
-- ============================================

"""
        ddl = header + ddl

        return ddl, self.modifications_made

    def _add_variable_declarations(self, ddl: str) -> str:
        """Add variable declarations for new column processing."""
        # Find the variable declarations section (look for pattern like "v_" variables)
        line = find_line_with_pattern(ddl, "v_tmp_count")
        if not line:
            line = find_line_with_pattern(ddl, "v_procedure_name")
        if not line:
            return ddl

        new_vars = f"""
    -- Added by DE Agent for {self.change_request_id}
    v_telematics_processed  INTEGER DEFAULT 0;
    v_investigators_assigned INTEGER DEFAULT 0;"""

        ddl = insert_after_line(ddl, line, new_vars)
        self.modifications_made.append({
            "type": "variable_declarations",
            "line": line,
            "description": "Added variables for telematics and investigator processing"
        })
        return ddl

    def _add_null_validation(self, ddl: str) -> str:
        """Add NULL validation for prior_claims_count."""
        # Find the NULL validation CASE statement
        line = find_line_with_pattern(ddl, "WHEN s.claim_status IS NULL")
        if not line:
            return ddl

        new_validation = f"""WHEN s.prior_claims_count IS NULL THEN 'prior_claims_count'  -- Added by DE Agent for {self.change_request_id}"""

        ddl = insert_after_line(ddl, line, new_validation)
        self.modifications_made.append({
            "type": "null_validation",
            "line": line,
            "description": "Added NULL check for prior_claims_count"
        })
        return ddl

    def _add_new_validations(self, ddl: str) -> str:
        """Add validation rules for new columns."""
        # Find after the negative amount validation
        line = find_line_with_pattern(ddl, "INVALID_NEGATIVE_AMOUNT")
        if not line:
            line = find_line_with_pattern(ddl, "-- 1.5")
        if not line:
            # Try to find end of validation section
            line = find_line_with_pattern(ddl, "v_total_source :=")
        if not line:
            return ddl

        new_validations = f"""
    -- 1.6: Validate prior_claims_count >= 0 (Added by DE Agent for {self.change_request_id})
    INSERT INTO DOMAIN.ERROR_LOG (
        batch_id, source_table, source_record_id, source_claim_number,
        error_category, error_code, error_severity, error_message,
        field_name, field_value
    )
    SELECT
        :P_BATCH_ID,
        'STAGE.CLAIMS',
        s.claim_id,
        s.claim_number,
        'VALIDATION',
        'INVALID_PRIOR_CLAIMS_COUNT',
        'WARNING',
        'Prior claims count must be >= 0',
        'prior_claims_count',
        s.prior_claims_count::VARCHAR
    FROM STAGE.CLAIMS s
    WHERE (s.batch_id LIKE :P_BATCH_ID || '%' OR :P_BATCH_ID = 'ALL')
      AND s.prior_claims_count < 0;

    -- 1.7: Validate telematics_data JSON structure (Added by DE Agent for {self.change_request_id})
    INSERT INTO DOMAIN.ERROR_LOG (
        batch_id, source_table, source_record_id, source_claim_number,
        error_category, error_code, error_severity, error_message,
        field_name, field_value
    )
    SELECT
        :P_BATCH_ID,
        'STAGE.CLAIMS',
        s.claim_id,
        s.claim_number,
        'VALIDATION',
        'INVALID_TELEMATICS_JSON',
        'WARNING',
        'Telematics data is not valid JSON',
        'telematics_data',
        LEFT(s.telematics_data::VARCHAR, 100)
    FROM STAGE.CLAIMS s
    WHERE (s.batch_id LIKE :P_BATCH_ID || '%' OR :P_BATCH_ID = 'ALL')
      AND s.telematics_data IS NOT NULL
      AND TRY_PARSE_JSON(s.telematics_data::VARCHAR) IS NULL;"""

        ddl = insert_after_line(ddl, line, new_validations)
        self.modifications_made.append({
            "type": "new_validations",
            "line": line,
            "description": "Added validation rules for prior_claims_count and telematics_data"
        })
        return ddl

    def _add_source_columns(self, ddl: str) -> str:
        """Add new source columns to TMP_CLAIMS_TRANSFORMED SELECT."""
        # Find stage_record_version in the SELECT
        line = find_line_with_pattern(ddl, "stage_record_version")
        if not line:
            line = find_line_with_pattern(ddl, "s.record_version")
        if not line:
            return ddl

        new_columns = f"""
        -- NEW SOURCE COLUMNS (Added by DE Agent for {self.change_request_id})
        s.telematics_data,
        s.prior_claims_count,
        s.assigned_investigator_id,"""

        ddl = insert_after_line(ddl, line, new_columns)
        self.modifications_made.append({
            "type": "source_columns",
            "line": line,
            "description": "Added new source columns to transformation SELECT"
        })
        return ddl

    def _add_derived_transformations(self, ddl: str) -> str:
        """Add derived column calculations."""
        # Find after previous_claim_count or customer_claim_frequency
        line = find_line_with_pattern(ddl, "previous_claim_count")
        if not line:
            line = find_line_with_pattern(ddl, "customer_claim_frequency")
        if not line:
            return ddl

        derived_cols = f"""
        -- DERIVED COLUMNS (Added by DE Agent for {self.change_request_id})
        -- telematics_safety_score: extracted from JSON
        CASE
            WHEN s.telematics_data IS NOT NULL
                 AND TRY_PARSE_JSON(s.telematics_data::VARCHAR) IS NOT NULL
            THEN TRY_CAST(s.telematics_data:safety_score::VARCHAR AS NUMBER)
            ELSE NULL
        END AS telematics_safety_score,

        -- telematics_harsh_braking_count: extracted from JSON
        CASE
            WHEN s.telematics_data IS NOT NULL
                 AND TRY_PARSE_JSON(s.telematics_data::VARCHAR) IS NOT NULL
            THEN TRY_CAST(s.telematics_data:harsh_braking_count::VARCHAR AS NUMBER)
            ELSE NULL
        END AS telematics_harsh_braking_count,

        -- final_assigned_investigator_id: auto-assign if fraud and high value
        CASE
            WHEN s.fraud_flag = TRUE AND COALESCE(s.total_incurred, 0) > 100000
                 AND s.assigned_investigator_id IS NULL
            THEN (
                SELECT MIN(i.investigator_id)
                FROM REF.INVESTIGATORS i
                WHERE i.status = 'ACTIVE'
                  AND i.specialization = 'FRAUD'
            )
            ELSE s.assigned_investigator_id
        END AS final_assigned_investigator_id,"""

        ddl = insert_after_line(ddl, line, derived_cols)
        self.modifications_made.append({
            "type": "derived_transformations",
            "line": line,
            "description": "Added derived columns for telematics parsing and investigator assignment"
        })
        return ddl

    def _add_insert_columns_new(self, ddl: str) -> str:
        """Add new columns to first INSERT column list (new claims)."""
        # Find "-- 3.5: INSERT new claims" marker
        marker_line = find_line_with_pattern(ddl, "3.5: INSERT new claims")
        if not marker_line:
            # Fallback to finding first INSERT INTO DOMAIN.CLAIMS
            marker_line = find_line_with_pattern(ddl, "INSERT INTO DOMAIN.CLAIMS")
        if not marker_line:
            return ddl

        # Find stage_record_version in the column list (within 15 lines of INSERT)
        line = find_line_with_pattern(ddl, "stage_record_version", start_after=marker_line)
        if not line or line > marker_line + 15:
            return ddl

        # Check if already modified
        lines = ddl.split('\n')
        if line < len(lines) and "telematics_data" in lines[line]:
            return ddl

        new_cols = f"""-- NEW COLUMNS (Added by DE Agent for {self.change_request_id})
        telematics_data, prior_claims_count, assigned_investigator_id,
        telematics_safety_score, telematics_harsh_braking_count, final_assigned_investigator_id,"""

        ddl = insert_after_line(ddl, line, new_cols)
        self.modifications_made.append({
            "type": "insert_columns_new",
            "line": line,
            "description": "Added new columns to INSERT column list (new claims)"
        })
        return ddl

    def _add_insert_select_new(self, ddl: str) -> str:
        """Add new columns to first INSERT SELECT list (new claims).

        The SELECT needs to include the new columns to match the INSERT column list.
        """
        # Find "-- 3.5: INSERT new claims" marker
        marker_line = find_line_with_pattern(ddl, "3.5: INSERT new claims")
        if not marker_line:
            marker_line = find_line_with_pattern(ddl, "INSERT INTO DOMAIN.CLAIMS")
        if not marker_line:
            return ddl

        # Find FROM TMP_NEW_CLAIMS after the INSERT (should be within ~35 lines)
        from_line = find_line_with_pattern(ddl, "FROM DOMAIN.TMP_NEW_CLAIMS", start_after=marker_line)
        if not from_line or from_line > marker_line + 40:
            return ddl

        # Find the SELECT statement for this INSERT
        select_line = find_line_with_pattern(ddl, "SELECT", start_after=marker_line + 10)  # Skip column list
        if not select_line or select_line > from_line:
            return ddl

        # Find stage_record_version in this SELECT (must be before FROM)
        line = find_line_with_pattern(ddl, "stage_record_version", start_after=select_line)
        if not line or line > from_line:
            return ddl

        # Check if already modified
        lines = ddl.split('\n')
        if line < len(lines) and "telematics_data" in lines[line]:
            self.modifications_made.append({
                "type": "insert_select_new",
                "line": line,
                "description": "Skipped - new columns already present"
            })
            return ddl

        new_cols = f"""-- NEW COLUMNS (Added by DE Agent for {self.change_request_id})
        telematics_data, prior_claims_count, assigned_investigator_id,
        telematics_safety_score, telematics_harsh_braking_count, final_assigned_investigator_id,"""

        ddl = insert_after_line(ddl, line, new_cols)
        self.modifications_made.append({
            "type": "insert_select_new",
            "line": line,
            "description": "Added new columns to INSERT SELECT list (new claims)"
        })
        return ddl

    def _add_insert_columns_changed(self, ddl: str) -> str:
        """Add new columns to second INSERT column list (changed claims SCD)."""
        # Find "-- 3.6: INSERT new version for changed claims" marker
        marker_line = find_line_with_pattern(ddl, "3.6: INSERT")
        if not marker_line:
            # Fallback: find second INSERT by looking after TMP_NEW_CLAIMS
            tmp_new = find_line_with_pattern(ddl, "FROM DOMAIN.TMP_NEW_CLAIMS")
            if not tmp_new:
                return ddl
            marker_line = find_line_with_pattern(ddl, "INSERT INTO DOMAIN.CLAIMS", start_after=tmp_new)
        if not marker_line:
            return ddl

        # Find stage_record_version in the column list (within 15 lines)
        line = find_line_with_pattern(ddl, "stage_record_version", start_after=marker_line)
        if not line or line > marker_line + 15:
            return ddl

        # Check if already modified
        lines = ddl.split('\n')
        if line < len(lines) and "telematics_data" in lines[line]:
            return ddl

        new_cols = f"""-- NEW COLUMNS (Added by DE Agent for {self.change_request_id})
        telematics_data, prior_claims_count, assigned_investigator_id,
        telematics_safety_score, telematics_harsh_braking_count, final_assigned_investigator_id,"""

        ddl = insert_after_line(ddl, line, new_cols)
        self.modifications_made.append({
            "type": "insert_columns_changed",
            "line": line,
            "description": "Added new columns to INSERT column list (changed claims SCD)"
        })
        return ddl

    def _add_insert_select_changed(self, ddl: str) -> str:
        """Add new columns to second INSERT SELECT list (changed claims SCD).

        The SELECT needs to include the new columns to match the INSERT column list.
        """
        # Find "-- 3.6: INSERT new version for changed claims" marker
        marker_line = find_line_with_pattern(ddl, "3.6: INSERT")
        if not marker_line:
            # Fallback
            tmp_new = find_line_with_pattern(ddl, "FROM DOMAIN.TMP_NEW_CLAIMS")
            if not tmp_new:
                return ddl
            marker_line = find_line_with_pattern(ddl, "INSERT INTO DOMAIN.CLAIMS", start_after=tmp_new)
        if not marker_line:
            return ddl

        # Find FROM TMP_CHANGED_CLAIMS (should be within ~35 lines)
        from_changed = find_line_with_pattern(ddl, "FROM DOMAIN.TMP_CHANGED_CLAIMS", start_after=marker_line)
        if not from_changed or from_changed > marker_line + 40:
            return ddl

        # Find the SELECT statement (skip the column list, around +15 lines)
        select_line = find_line_with_pattern(ddl, "SELECT", start_after=marker_line + 10)
        if not select_line or select_line > from_changed:
            return ddl

        # Find stage_record_version in the SELECT (must be before FROM)
        line = find_line_with_pattern(ddl, "stage_record_version", start_after=select_line)
        if not line or line > from_changed:
            return ddl

        # Check if already modified
        lines = ddl.split('\n')
        if line < len(lines) and "telematics_data" in lines[line]:
            self.modifications_made.append({
                "type": "insert_select_changed",
                "line": line,
                "description": "Skipped - new columns already present"
            })
            return ddl

        new_cols = f"""-- NEW COLUMNS (Added by DE Agent for {self.change_request_id})
        telematics_data, prior_claims_count, assigned_investigator_id,
        telematics_safety_score, telematics_harsh_braking_count, final_assigned_investigator_id,"""

        ddl = insert_after_line(ddl, line, new_cols)
        self.modifications_made.append({
            "type": "insert_select_changed",
            "line": line,
            "description": "Added new columns to INSERT SELECT list (changed claims SCD)"
        })
        return ddl

    def _add_scd_change_detection(self, ddl: str) -> str:
        """Add new columns to SCD change detection logic."""
        # Find the TMP_CHANGED_CLAIMS WHERE clause
        line = find_line_with_pattern(ddl, "t.litigation_flag")
        if not line:
            line = find_line_with_pattern(ddl, "d.litigation_flag")
        if not line:
            return ddl

        new_checks = f"""
        -- NEW COLUMN CHANGE DETECTION (Added by DE Agent for {self.change_request_id})
        OR COALESCE(t.prior_claims_count, -1) != COALESCE(d.prior_claims_count, -1)
        OR COALESCE(t.assigned_investigator_id, 'NULL') != COALESCE(d.assigned_investigator_id, 'NULL')
        OR HASH(COALESCE(t.telematics_data::VARCHAR, 'NULL')) != HASH(COALESCE(d.telematics_data::VARCHAR, 'NULL'))"""

        ddl = insert_after_line(ddl, line, new_checks)
        self.modifications_made.append({
            "type": "scd_change_detection",
            "line": line,
            "description": "Added new columns to SCD Type 2 change detection"
        })
        return ddl


def modify_procedure_from_ddl(
    original_ddl: str,
    new_columns: List[Dict],
    change_request_id: str = "CR-2024-001"
) -> Dict:
    """Convenience function to modify a procedure.

    Args:
        original_ddl: Original procedure DDL
        new_columns: New column specifications
        change_request_id: Change request ID

    Returns:
        Dict with modified_ddl, original_lines, new_lines, modifications
    """
    modifier = ProcedureModifier(new_columns, change_request_id)
    modified_ddl, modifications = modifier.modify_procedure(original_ddl)

    return {
        "original_lines": len(original_ddl.split('\n')),
        "new_lines": len(modified_ddl.split('\n')),
        "lines_added": len(modified_ddl.split('\n')) - len(original_ddl.split('\n')),
        "modifications_count": len(modifications),
        "modifications": modifications,
        "modified_ddl": modified_ddl
    }
