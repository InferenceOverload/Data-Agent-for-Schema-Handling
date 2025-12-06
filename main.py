#!/usr/bin/env python3
"""
DE Agent - Data Engineering Schema Change Agent

Main entry point for running the full workflow.

Usage:
    python main.py                    # Interactive mode with approval prompts
    python main.py --auto             # Auto-approve all phases
    python main.py --cr CR-2024-001   # Specify change request ID
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from src.orchestrator import Orchestrator


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="DE Agent - Automated Schema Change Management",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python main.py                     Run with interactive approval
    python main.py --auto              Auto-approve all phases
    python main.py --cr CR-2024-001    Use specific change request ID
        """
    )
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
    parser.add_argument(
        "--procedure",
        type=str,
        default="SP_PROCESS_CLAIMS",
        help="Target procedure to modify"
    )

    args = parser.parse_args()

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
    =====================================================
    DE Agent - Data Engineering Schema Change Automation
    =====================================================

    This agent will:
    1. DISCOVER - Explore the Snowflake pipeline structure
    2. ANALYZE  - Determine impact of adding new columns
    3. GENERATE - Create modified SQL code
    4. VALIDATE - Verify generated code correctness

    New Columns to Add:
    """)

    for col in new_columns:
        print(f"      - {col['name']} ({col['type']}): {col['description']}")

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
            print("\n SUCCESS - All files generated!")
            return 0
        elif results["status"] == "cancelled":
            print(f"\n Workflow cancelled at: {results.get('cancelled_at', 'unknown')}")
            return 1
        else:
            print(f"\n Workflow ended with status: {results['status']}")
            return 1

    except KeyboardInterrupt:
        print("\n\nInterrupted by user.")
        return 130
    except Exception as e:
        print(f"\n ERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
