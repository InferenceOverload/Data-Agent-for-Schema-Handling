#!/usr/bin/env python3
"""Test the Code Generator Agent."""

import json
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.agents.code_generator_agent import CodeGeneratorAgent


# Define new columns for testing
NEW_COLUMNS = [
    {
        "name": "telematics_data",
        "type": "VARIANT",
        "nullable": True,
        "description": "JSON data from vehicle telematics",
        "transformation": "Parse JSON to extract safety_score and harsh_braking_count"
    },
    {
        "name": "prior_claims_count",
        "type": "NUMBER(10,0)",
        "nullable": True,
        "default": "0",
        "description": "Count of customer's previous claims",
        "transformation": "Pass through with validation >= 0"
    },
    {
        "name": "assigned_investigator_id",
        "type": "VARCHAR(50)",
        "nullable": True,
        "description": "FK to investigators table",
        "transformation": "Auto-assign if fraud_flag=TRUE and amount > $100K"
    }
]

# Tables that need ALTER statements
TABLES_TO_MODIFY = [
    "STAGE.CLAIMS",
    "DOMAIN.CLAIMS",
    "DOMAIN.CLAIMS_ENRICHED",
    "PRODUCT.CLAIMS_CURRENT_STATE"
]


def test_alter_statements():
    """Test generating ALTER TABLE statements."""
    print("\n" + "=" * 70)
    print("TEST 1: Generate ALTER TABLE Statements")
    print("=" * 70)

    agent = CodeGeneratorAgent()

    result = agent.generate_alter_statements(TABLES_TO_MODIFY, NEW_COLUMNS)

    print("\n" + "=" * 70)
    print("GENERATED ALTER STATEMENTS:")
    print("=" * 70)
    print(result["result"])

    return result


def test_procedure_modification():
    """Test modifying the stored procedure."""
    print("\n" + "=" * 70)
    print("TEST 2: Modify Stored Procedure")
    print("=" * 70)

    agent = CodeGeneratorAgent()

    result = agent.modify_procedure(
        procedure_name="SP_PROCESS_CLAIMS",
        new_columns=NEW_COLUMNS,
        change_request_id="CR-2024-001"
    )

    print("\n" + "=" * 70)
    print("MODIFIED PROCEDURE (excerpt):")
    print("=" * 70)

    # Show first 100 lines of result
    result_text = result["result"]
    lines = result_text.split('\n')
    for i, line in enumerate(lines[:100], 1):
        print(f"{i:4d} | {line}")

    if len(lines) > 100:
        print(f"\n... ({len(lines) - 100} more lines)")

    return result


def test_task_modification():
    """Test modifying a task."""
    print("\n" + "=" * 70)
    print("TEST 3: Modify Task")
    print("=" * 70)

    agent = CodeGeneratorAgent()

    # Columns relevant for task enrichment
    task_columns = [
        {
            "name": "telematics_data",
            "transformation": "pass through"
        },
        {
            "name": "telematics_safety_score",
            "transformation": "telematics_data:safety_score::NUMBER"
        },
        {
            "name": "prior_claims_count",
            "transformation": "pass through"
        },
        {
            "name": "assigned_investigator_id",
            "transformation": "pass through"
        },
        {
            "name": "investigator_name",
            "transformation": "JOIN REF.INVESTIGATORS on assigned_investigator_id"
        }
    ]

    result = agent.modify_task(
        task_name="TASK_ENRICH_CLAIMS",
        new_columns=task_columns,
        change_request_id="CR-2024-001"
    )

    print("\n" + "=" * 70)
    print("MODIFIED TASK:")
    print("=" * 70)
    print(result["result"][:2000])

    return result


def test_full_generation():
    """Test full code generation pipeline."""
    print("\n" + "=" * 70)
    print("FULL CODE GENERATION TEST")
    print("=" * 70)

    agent = CodeGeneratorAgent()

    # Step 1: Generate ALTER statements
    print("\nStep 1: Generating ALTER statements...")
    alter_result = agent.generate_alter_statements(TABLES_TO_MODIFY, NEW_COLUMNS)

    # Step 2: Modify procedure
    print("\nStep 2: Modifying stored procedure...")
    proc_result = agent.modify_procedure(
        procedure_name="SP_PROCESS_CLAIMS",
        new_columns=NEW_COLUMNS,
        change_request_id="CR-2024-001"
    )

    # Step 3: Modify task
    print("\nStep 3: Modifying task...")
    task_result = agent.modify_task(
        task_name="TASK_ENRICH_CLAIMS",
        new_columns=NEW_COLUMNS,
        change_request_id="CR-2024-001"
    )

    # Step 4: Generate migration script
    print("\nStep 4: Generating migration script...")
    migration_script = agent.generate_migration_script(
        alter_statements=alter_result,
        procedure_mod=proc_result,
        task_mods=[task_result],
        change_request_id="CR-2024-001"
    )

    # Step 5: Save files
    print("\nStep 5: Saving generated files...")
    output_dir = project_root / "generated_code"
    generated_code = {
        "change_request_id": "CR-2024-001",
        "new_columns": NEW_COLUMNS,
        "alter_statements": alter_result,
        "procedure": proc_result,
        "tasks": [task_result],
        "migration_script": migration_script
    }

    save_result = agent.save_generated_files(str(output_dir), generated_code)

    # Print summary
    print("\n" + "=" * 70)
    print("GENERATION COMPLETE")
    print("=" * 70)
    print(f"\nOutput directory: {save_result['output_dir']}")
    print(f"Files created: {save_result['file_count']}")
    print("\nFiles:")
    for f in save_result['files_created']:
        print(f"  - {f}")

    return {
        "alter_result": alter_result,
        "proc_result": proc_result,
        "task_result": task_result,
        "migration_script": migration_script,
        "save_result": save_result
    }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--alter-only", action="store_true", help="Only run ALTER statement generation")
    parser.add_argument("--procedure", action="store_true", help="Run procedure modification")
    parser.add_argument("--task", action="store_true", help="Run task modification")
    parser.add_argument("--full", action="store_true", help="Run full generation")
    args = parser.parse_args()

    if args.alter_only or (not args.procedure and not args.task and not args.full):
        # Default: just run ALTER statements
        alter_result = test_alter_statements()

    if args.procedure:
        proc_result = test_procedure_modification()

    if args.task:
        task_result = test_task_modification()

    if args.full:
        full_result = test_full_generation()

    print("\n" + "=" * 70)
    print("TESTS COMPLETE")
    print("=" * 70)
