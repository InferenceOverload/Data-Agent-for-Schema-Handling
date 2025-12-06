#!/usr/bin/env python3
"""Simpler test for Code Generator - demonstrates core functionality without max token issues."""

import json
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.utils import code_generator_utils as cgu
from src.tools.snowflake_tools import get_full_procedure_ddl
from src.utils.snowflake_client import SnowflakeClient


# Define new columns
NEW_COLUMNS = [
    {"name": "telematics_data", "type": "VARIANT", "nullable": True, "comment": "JSON data from vehicle telematics"},
    {"name": "prior_claims_count", "type": "NUMBER(10,0)", "nullable": True, "default": "0", "comment": "Count of previous claims"},
    {"name": "assigned_investigator_id", "type": "VARCHAR(50)", "nullable": True, "comment": "FK to investigators table"}
]

TABLES = ["STAGE.CLAIMS", "DOMAIN.CLAIMS", "DOMAIN.CLAIMS_ENRICHED", "PRODUCT.CLAIMS_CURRENT_STATE"]


def test_alter_statements():
    """Generate ALTER TABLE statements."""
    print("=" * 70)
    print("TEST 1: ALTER TABLE Statements")
    print("=" * 70)

    for table in TABLES:
        ddl = cgu.generate_alter_table_add_columns(table, NEW_COLUMNS, separate_statements=True)
        print(f"\n-- {table}")
        print(ddl)

    print("\n-- ROLLBACK (if needed):")
    for table in TABLES:
        cols = ", ".join(c["name"] for c in NEW_COLUMNS)
        print(f"-- ALTER TABLE {table} DROP COLUMN {cols};")


def test_insert_code():
    """Test inserting code at line numbers."""
    print("\n" + "=" * 70)
    print("TEST 2: Insert Code at Line Number")
    print("=" * 70)

    sample_sql = """CREATE OR REPLACE PROCEDURE SP_EXAMPLE()
AS
BEGIN
    -- Variable declarations
    v_count INTEGER DEFAULT 0;
    v_name VARCHAR;

    -- Business logic
    SELECT COUNT(*) INTO v_count FROM my_table;
END;"""

    # Insert new variable declaration after line 5
    new_var = """-- Added by DE Agent for CR-2024-001
v_telematics_processed INTEGER DEFAULT 0;
v_investigators_assigned INTEGER DEFAULT 0;"""

    modified = cgu.insert_at_line(sample_sql, 6, new_var)

    print("\nOriginal SQL (10 lines):")
    for i, line in enumerate(sample_sql.split('\n'), 1):
        print(f"{i:3d} | {line}")

    print(f"\nModified SQL ({len(modified.split(chr(10)))} lines):")
    for i, line in enumerate(modified.split('\n'), 1):
        print(f"{i:3d} | {line}")


def test_procedure_modification_direct():
    """Test modifying actual procedure DDL directly (no LLM)."""
    print("\n" + "=" * 70)
    print("TEST 3: Direct Procedure Modification (using utilities)")
    print("=" * 70)

    # Get actual procedure DDL
    with SnowflakeClient() as client:
        # Get procedure DDL from Snowflake
        try:
            ddl = client.fetch_ddl("PROCEDURE", "SP_PROCESS_CLAIMS(VARCHAR)", "DOMAIN", "DE_AGENT_DEMO")
        except Exception as e:
            print(f"Note: Could not fetch procedure DDL: {e}")
            print("Using sample procedure for demo...")
            ddl = """CREATE OR REPLACE PROCEDURE SP_PROCESS_CLAIMS(P_BATCH_ID VARCHAR)
RETURNS VARIANT
AS
BEGIN
    -- Variable Declarations
    v_procedure_name VARCHAR DEFAULT 'SP_PROCESS_CLAIMS';
    v_total_source INTEGER DEFAULT 0;
    v_validated INTEGER DEFAULT 0;

    -- 1. Data Quality Validation
    INSERT INTO DOMAIN.ERROR_LOG (batch_id, error_category)
    SELECT :P_BATCH_ID, 'NULL_FIELD'
    FROM STAGE.CLAIMS s
    WHERE s.claim_id IS NULL;

    -- 2. Transform and Insert
    INSERT INTO DOMAIN.CLAIMS (
        claim_id,
        claim_number,
        policy_id,
        customer_id,
        claim_status
    )
    SELECT
        claim_id,
        claim_number,
        policy_id,
        customer_id,
        claim_status
    FROM STAGE.CLAIMS
    WHERE batch_id = :P_BATCH_ID;

END;"""

    original_lines = len(ddl.split('\n'))
    print(f"\nOriginal procedure: {original_lines} lines")

    # Make modifications
    modified = ddl

    # 1. Add variable declarations after line 7
    new_vars = """    -- Added by DE Agent for CR-2024-001
    v_telematics_processed INTEGER DEFAULT 0;
    v_investigators_assigned INTEGER DEFAULT 0;"""

    modified = cgu.insert_at_line(modified, 8, new_vars)

    # 2. Add new columns to INSERT column list (find INSERT INTO DOMAIN.CLAIMS line)
    new_columns_text = """        -- New columns (Added by DE Agent for CR-2024-001)
        telematics_data,
        prior_claims_count,
        assigned_investigator_id,"""

    # Find the line with 'claim_status' in INSERT and add after
    lines = modified.split('\n')
    for i, line in enumerate(lines):
        if 'claim_status' in line.lower() and i > 15:  # In the INSERT section
            # Check if this is in column list (ends with comma or is followed by closing paren)
            if ')' not in line:
                lines.insert(i + 1, new_columns_text)
                break

    modified = '\n'.join(lines)

    # 3. Add new columns to SELECT list
    new_select_cols = """        -- New columns (Added by DE Agent for CR-2024-001)
        telematics_data,
        prior_claims_count,
        assigned_investigator_id,"""

    lines = modified.split('\n')
    for i, line in enumerate(lines):
        if 'claim_status' in line.lower() and 'SELECT' not in line and i > 25:
            if ')' not in line and 'FROM' not in lines[i+1].upper():
                lines.insert(i + 1, new_select_cols)
                break

    modified = '\n'.join(lines)

    new_lines = len(modified.split('\n'))

    print(f"Modified procedure: {new_lines} lines (+{new_lines - original_lines})")
    print("\nModified procedure (first 50 lines):")
    for i, line in enumerate(modified.split('\n')[:50], 1):
        print(f"{i:3d} | {line}")


def test_save_files():
    """Test saving generated files."""
    print("\n" + "=" * 70)
    print("TEST 4: Save Generated Files")
    print("=" * 70)

    output_dir = project_root / "generated_code"

    # Create directories
    (output_dir / "ddl").mkdir(parents=True, exist_ok=True)
    (output_dir / "procedures").mkdir(parents=True, exist_ok=True)
    (output_dir / "tasks").mkdir(parents=True, exist_ok=True)

    # Generate and save ALTER statements
    alter_sql = "-- ALTER TABLE Statements for CR-2024-001\n"
    alter_sql += "-- Generated by DE Agent Code Generator\n\n"
    for table in TABLES:
        alter_sql += f"-- {table}\n"
        alter_sql += cgu.generate_alter_table_add_columns(table, NEW_COLUMNS, separate_statements=True)
        alter_sql += "\n\n"

    alter_file = output_dir / "ddl" / "alter_tables.sql"
    with open(alter_file, 'w') as f:
        f.write(alter_sql)
    print(f"Created: {alter_file}")

    # Create README
    readme = f"""# Generated Code for CR-2024-001

## New Columns Added
- telematics_data (VARIANT) - JSON data from vehicle telematics
- prior_claims_count (NUMBER) - Count of previous claims
- assigned_investigator_id (VARCHAR) - FK to investigators table

## Files
- ddl/alter_tables.sql - ALTER TABLE statements for all tables
- procedures/ - Modified stored procedures (TBD)
- tasks/ - Modified tasks (TBD)

## Execution Order
1. Run ALTER TABLE statements
2. Deploy modified procedure
3. Deploy modified tasks
4. Run integration tests
"""
    readme_file = output_dir / "README.md"
    with open(readme_file, 'w') as f:
        f.write(readme)
    print(f"Created: {readme_file}")

    print(f"\nAll files saved to: {output_dir}")


def main():
    """Run all tests."""
    test_alter_statements()
    test_insert_code()
    test_procedure_modification_direct()
    test_save_files()

    print("\n" + "=" * 70)
    print("ALL TESTS COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()
