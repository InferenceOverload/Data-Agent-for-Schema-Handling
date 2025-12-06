#!/usr/bin/env python3
"""Test the Procedure Modifier - generates modified stored procedure."""

import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.utils.procedure_modifier import ProcedureModifier, modify_procedure_from_ddl
from src.utils.snowflake_client import SnowflakeClient


# New columns to add
NEW_COLUMNS = [
    {
        "name": "telematics_data",
        "type": "VARIANT",
        "description": "JSON data from vehicle telematics",
        "transformation": "Parse JSON to extract safety_score and harsh_braking_count"
    },
    {
        "name": "prior_claims_count",
        "type": "NUMBER(10,0)",
        "description": "Count of customer's previous claims",
        "transformation": "Pass through with validation >= 0"
    },
    {
        "name": "assigned_investigator_id",
        "type": "VARCHAR(50)",
        "description": "FK to investigators table",
        "transformation": "Auto-assign if fraud_flag=TRUE and amount > $100K"
    }
]


def get_procedure_ddl():
    """Get the stored procedure DDL from Snowflake."""
    print("Fetching procedure DDL from Snowflake...")

    try:
        with SnowflakeClient() as client:
            ddl = client.fetch_ddl(
                object_type="PROCEDURE",
                object_name="SP_PROCESS_CLAIMS(VARCHAR)",
                schema="DOMAIN",
                database="DE_AGENT_DEMO"
            )

            if ddl and not ddl.startswith("-- Error"):
                print(f"Successfully fetched DDL: {len(ddl)} characters, {len(ddl.split(chr(10)))} lines")
                return ddl
            else:
                print(f"Could not fetch DDL: {ddl[:200] if ddl else 'None'}")
                return None
    except Exception as e:
        print(f"Error fetching DDL: {e}")
        return None


def test_modify_procedure():
    """Test modifying the stored procedure."""
    print("\n" + "=" * 70)
    print("TEST: Modify Stored Procedure SP_PROCESS_CLAIMS")
    print("=" * 70)

    # Get the original DDL
    original_ddl = get_procedure_ddl()
    if not original_ddl:
        print("ERROR: Could not get procedure DDL. Exiting.")
        return None

    print(f"\nOriginal procedure: {len(original_ddl.split(chr(10)))} lines")

    # Create modifier and apply changes
    print("\nApplying modifications...")
    result = modify_procedure_from_ddl(
        original_ddl=original_ddl,
        new_columns=NEW_COLUMNS,
        change_request_id="CR-2024-001"
    )

    print(f"\nModification Results:")
    print(f"  Original lines: {result['original_lines']}")
    print(f"  New lines: {result['new_lines']}")
    print(f"  Lines added: {result['lines_added']}")
    print(f"  Modifications made: {result['modifications_count']}")

    print("\nModifications applied:")
    for i, mod in enumerate(result['modifications'], 1):
        print(f"  {i}. [{mod['type']}] Line {mod['line']}: {mod['description']}")

    # Save to file
    output_dir = project_root / "generated_code" / "procedures"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / "sp_process_claims_v2.sql"

    with open(output_file, 'w') as f:
        f.write(result['modified_ddl'])

    print(f"\n✅ Saved modified procedure to: {output_file}")
    print(f"   File size: {len(result['modified_ddl'])} characters")

    # Show preview of key sections
    print("\n" + "-" * 70)
    print("PREVIEW: Header and variable declarations (first 50 lines)")
    print("-" * 70)
    lines = result['modified_ddl'].split('\n')
    for i, line in enumerate(lines[:50], 1):
        print(f"{i:4d} | {line}")

    return result


def test_show_modifications():
    """Show specific modified sections of the procedure."""
    print("\n" + "=" * 70)
    print("Showing Modified Sections")
    print("=" * 70)

    output_file = project_root / "generated_code" / "procedures" / "sp_process_claims_v2.sql"
    if not output_file.exists():
        print("Modified procedure file not found. Run test_modify_procedure first.")
        return

    with open(output_file) as f:
        ddl = f.read()

    lines = ddl.split('\n')
    total_lines = len(lines)

    # Find and show specific sections
    sections = [
        ("Variable Declarations", "v_telematics_processed", 10),
        ("NULL Validation", "prior_claims_count", 5),
        ("New Validations", "INVALID_PRIOR_CLAIMS_COUNT", 20),
        ("Source Columns", "NEW SOURCE COLUMNS", 10),
        ("Derived Columns", "telematics_safety_score", 20),
        ("Insert Columns (new)", "telematics_data, prior_claims_count", 5),
        ("SCD Change Detection", "NEW COLUMN CHANGE DETECTION", 10),
    ]

    for section_name, pattern, context in sections:
        for i, line in enumerate(lines):
            if pattern in line:
                start = max(0, i - 2)
                end = min(total_lines, i + context)

                print(f"\n{section_name} (lines {start+1}-{end}):")
                print("-" * 50)
                for j in range(start, end):
                    print(f"{j+1:4d} | {lines[j]}")
                break


def main():
    """Run all tests."""
    result = test_modify_procedure()

    if result:
        test_show_modifications()

        print("\n" + "=" * 70)
        print("PROCEDURE MODIFICATION COMPLETE")
        print("=" * 70)
        print(f"\nSummary:")
        print(f"  - Original: {result['original_lines']} lines")
        print(f"  - Modified: {result['new_lines']} lines")
        print(f"  - Changes: {result['modifications_count']} modifications")
        print(f"\nOutput: generated_code/procedures/sp_process_claims_v2.sql")
    else:
        print("\n❌ Procedure modification failed")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
