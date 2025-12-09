#!/usr/bin/env python3
"""
DE Agent - Data Engineering Automation Agent

Main entry point for running the full workflow with mapping document support.

Usage:
    python main.py --mapping docs/mapping_document_example.json
    python main.py --mapping docs/my_mapping.json --auto
    python main.py --mapping docs/my_mapping.json --cr CR-2024-001

Legacy mode (without mapping document):
    python main.py --legacy                    # Run old hardcoded workflow
    python main.py --legacy --auto             # Auto-approve all phases
"""

import json
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))


def run_new_workflow(args):
    """Run the new mapping-document-based workflow."""
    from src.agents.orchestrator_agent import OrchestratorAgent

    # Load mapping document if provided
    mapping_content = None
    if args.mapping:
        mapping_path = Path(args.mapping)
        if not mapping_path.exists():
            print(f"ERROR: Mapping file not found: {args.mapping}")
            return 1

        print(f"\nLoading mapping document: {args.mapping}")
        with open(mapping_path, 'r') as f:
            mapping_content = json.load(f)

        # Extract info for display
        metadata = mapping_content.get("metadata", {})
        columns = mapping_content.get("columns", [])

        print(f"""
╔══════════════════════════════════════════════════════════════════════╗
║  DE AGENT - Data Engineering Automation                              ║
╠══════════════════════════════════════════════════════════════════════╣
║  Mapping Document Workflow                                           ║
╚══════════════════════════════════════════════════════════════════════╝

Change Request: {metadata.get('change_id', 'Not specified')}
Description: {metadata.get('description', 'Not specified')}
Priority: {metadata.get('priority', 'Not specified')}
Requested By: {metadata.get('requested_by', 'Not specified')}

Columns to Process: {len(columns)}
""")
        for col in columns[:5]:
            op = col.get('operation', 'ADD')
            print(f"  [{op}] {col.get('column_name')} ({col.get('data_type')})")
        if len(columns) > 5:
            print(f"  ... and {len(columns) - 5} more columns")

        print("""
Workflow Phases:
  1. ALIGNMENT   - Parse mapping document, extract requirements
  2. VALIDATION  - Verify all referenced objects exist
  3. DESIGN      - Generate SQL code (DDL, procedures, tasks)
  4. PR          - Create pull request with changes
""")

    else:
        print("""
╔══════════════════════════════════════════════════════════════════════╗
║  DE AGENT - Data Engineering Automation                              ║
╠══════════════════════════════════════════════════════════════════════╣
║  Interactive Mode - No Mapping Document                              ║
╚══════════════════════════════════════════════════════════════════════╝

No mapping document provided. Please provide one with:
    python main.py --mapping path/to/mapping.json

Or use legacy mode:
    python main.py --legacy
""")
        return 1

    if not args.auto:
        response = input("Press Enter to start, or 'q' to quit: ")
        if response.lower() == 'q':
            print("\nExiting.")
            return 0

    # Create and run orchestrator
    orchestrator = OrchestratorAgent(change_request_id=args.cr)

    try:
        result = orchestrator.process_mapping_document(
            mapping_content=mapping_content,
            auto_approve=args.auto
        )

        if result.status == "completed":
            print("\n✓ SUCCESS - Workflow completed!")
            return 0
        elif result.status == "cancelled":
            print(f"\n✗ Workflow cancelled at phase: {result.current_phase}")
            return 1
        elif result.status == "needs_clarification":
            print("\n? Workflow paused - clarification needed")
            print("  Please review the questions above and provide answers.")
            return 2
        else:
            print(f"\n✗ Workflow ended with status: {result.status}")
            if result.error_message:
                print(f"  Error: {result.error_message}")
            return 1

    except KeyboardInterrupt:
        print("\n\nInterrupted by user.")
        return 130
    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


def run_legacy_workflow(args):
    """Run the legacy hardcoded workflow for backwards compatibility."""
    from src.orchestrator import Orchestrator

    # Define the new columns to add (Hartford telematics use case)
    new_columns = [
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

    target_tables = ["STAGE.CLAIMS", "DOMAIN.CLAIMS"]

    # Print banner
    print("""
╔══════════════════════════════════════════════════════════════════════╗
║  DE AGENT - Data Engineering Schema Change Automation                ║
╠══════════════════════════════════════════════════════════════════════╣
║  LEGACY MODE - Hardcoded Workflow                                    ║
╚══════════════════════════════════════════════════════════════════════╝

This agent will:
  1. DISCOVER - Explore the Snowflake pipeline structure
  2. ANALYZE  - Determine impact of adding new columns
  3. GENERATE - Create modified SQL code
  4. VALIDATE - Verify generated code correctness

New Columns to Add:
""")

    for col in new_columns:
        print(f"  - {col['name']} ({col['type']}): {col['description']}")

    print(f"""
Target Procedure: {args.procedure}
Target Tables: {', '.join(target_tables)}
""")

    if not args.auto:
        response = input("Press Enter to start, or 'q' to quit: ")
        if response.lower() == 'q':
            print("\nExiting.")
            return 0

    # Create and run orchestrator
    orchestrator = Orchestrator(change_request_id=args.cr)

    try:
        results = orchestrator.run_full_workflow(
            new_columns=new_columns,
            target_procedure=args.procedure,
            target_tables=target_tables,
            auto_approve=args.auto
        )

        if results["status"] == "completed":
            print("\n✓ SUCCESS - All files generated!")
            return 0
        elif results["status"] == "cancelled":
            print(f"\n✗ Workflow cancelled at: {results.get('cancelled_at', 'unknown')}")
            return 1
        else:
            print(f"\n✗ Workflow ended with status: {results['status']}")
            return 1

    except KeyboardInterrupt:
        print("\n\nInterrupted by user.")
        return 130
    except Exception as e:
        print(f"\n✗ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="DE Agent - Automated Data Engineering Pipeline Changes",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # New workflow with mapping document
    python main.py --mapping docs/mapping_document_example.json
    python main.py --mapping docs/my_mapping.json --auto
    python main.py --mapping docs/my_mapping.json --cr CR-2024-001

    # Legacy workflow (hardcoded columns)
    python main.py --legacy
    python main.py --legacy --auto

For more information, see docs/ARCHITECTURE.md
        """
    )

    # New workflow arguments
    parser.add_argument(
        "--mapping",
        type=str,
        help="Path to mapping document JSON file"
    )

    # Common arguments
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Auto-approve all phases (no prompts)"
    )
    parser.add_argument(
        "--cr",
        type=str,
        help="Change request ID (e.g., CR-2024-001)"
    )

    # Legacy mode
    parser.add_argument(
        "--legacy",
        action="store_true",
        help="Run legacy hardcoded workflow"
    )
    parser.add_argument(
        "--procedure",
        type=str,
        default="SP_PROCESS_CLAIMS",
        help="[Legacy] Target procedure to modify"
    )

    args = parser.parse_args()

    # Determine which workflow to run
    if args.legacy:
        return run_legacy_workflow(args)
    else:
        return run_new_workflow(args)


if __name__ == "__main__":
    sys.exit(main())
