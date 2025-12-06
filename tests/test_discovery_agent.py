#!/usr/bin/env python3
"""Test the Discovery Agent with tool-based Strands architecture."""

import json
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.agents.discovery_agent import DiscoveryAgent


def test_full_pipeline_discovery():
    """Test discovering the complete pipeline."""
    print("=" * 70)
    print("TEST: Full Pipeline Discovery with Strands Agent")
    print("=" * 70)

    agent = DiscoveryAgent()

    # Let agent autonomously discover
    result = agent.discover_pipeline()

    print("\n" + "=" * 70)
    print("DISCOVERY RESULTS:")
    print("=" * 70)
    print(result["discovery_result"])

    # Save to file
    output_file = project_root / "discovery_output.json"
    with open(output_file, "w") as f:
        # Can't serialize raw_response, so just save key parts
        json.dump({
            "query": result["query"],
            "discovery_result": result["discovery_result"]
        }, f, indent=2, default=str)

    print(f"\nSaved to {output_file}")


def test_impact_analysis():
    """Test impact analysis for new columns."""
    print("\n" + "=" * 70)
    print("TEST: Impact Analysis for New Columns")
    print("=" * 70)

    agent = DiscoveryAgent()

    # Test with new columns
    result = agent.discover_impact_for_new_columns(
        table_name="STAGE.CLAIMS",
        new_columns=["telematics_data", "prior_claims_count", "assigned_investigator_id"]
    )

    print("\n" + "=" * 70)
    print("IMPACT ANALYSIS:")
    print("=" * 70)
    print(result["discovery_result"])

    # Save to file
    output_file = project_root / "impact_analysis_output.json"
    with open(output_file, "w") as f:
        json.dump({
            "query": result["query"],
            "discovery_result": result["discovery_result"]
        }, f, indent=2, default=str)

    print(f"\nSaved to {output_file}")


if __name__ == "__main__":
    # Run just the pipeline discovery first
    test_full_pipeline_discovery()

    # Uncomment to also run impact analysis
    # test_impact_analysis()
