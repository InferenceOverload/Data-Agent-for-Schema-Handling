#!/usr/bin/env python3
"""Test the Analysis Agent with tool-based Strands architecture."""

import json
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.agents.analysis_agent import AnalysisAgent


def test_procedure_analysis():
    """Test analyzing a stored procedure."""
    print("\n" + "=" * 70)
    print("TEST: Procedure Impact Analysis")
    print("=" * 70)

    agent = AnalysisAgent()

    # Define new columns to add
    new_columns = [
        {
            "name": "telematics_data",
            "type": "VARIANT",
            "description": "JSON data from vehicle telematics",
            "transformation": "Parse JSON to extract safety_score and harsh_braking_count"
        },
        {
            "name": "prior_claims_count",
            "type": "NUMBER",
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

    # Analyze impact on stored procedure
    result = agent.analyze_procedure_impact(
        procedure_name="SP_PROCESS_CLAIMS",
        new_columns=new_columns
    )

    print("\n" + "=" * 70)
    print("ANALYSIS RESULTS:")
    print("=" * 70)
    print(result["analysis"])

    # Save results
    output_file = project_root / "procedure_impact_analysis.json"
    with open(output_file, "w") as f:
        json.dump({
            "procedure": result["procedure"],
            "new_columns": result["new_columns"],
            "analysis": result["analysis"]
        }, f, indent=2, default=str)

    print(f"\nSaved to {output_file}")


def test_task_analysis():
    """Test analyzing a task."""
    print("\n" + "=" * 70)
    print("TEST: Task Impact Analysis")
    print("=" * 70)

    agent = AnalysisAgent()

    new_columns = [
        {
            "name": "telematics_score",
            "type": "NUMBER",
            "transformation": "Derived from telematics_data:safety_score JSON field"
        },
        {
            "name": "investigator_name",
            "type": "VARCHAR",
            "transformation": "JOIN to REF.INVESTIGATORS on assigned_investigator_id"
        }
    ]

    result = agent.analyze_task_impact(
        task_name="TASK_ENRICH_CLAIMS",
        new_columns=new_columns
    )

    print("\n" + "=" * 70)
    print("ANALYSIS RESULTS:")
    print("=" * 70)
    print(result["analysis"])

    # Save results
    output_file = project_root / "task_impact_analysis.json"
    with open(output_file, "w") as f:
        json.dump({
            "task": result["task"],
            "new_columns": result["new_columns"],
            "analysis": result["analysis"]
        }, f, indent=2, default=str)

    print(f"\nSaved to {output_file}")


if __name__ == "__main__":
    # Run just procedure analysis first (most complex)
    test_procedure_analysis()

    # Uncomment to also run task analysis
    # test_task_analysis()
