#!/usr/bin/env python3
"""Test the Context Manager module."""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.utils.context_manager import (
    ContextManager,
    assess_modification_complexity,
    select_modification_strategy,
    chunk_by_section_markers,
    create_modification_outline
)


# Sample analysis results for testing
SIMPLE_ANALYSIS = {
    "procedure": "SP_SIMPLE",
    "complexity_assessment": "LOW",
    "changes_required": [
        {"type": "column_add", "location": "line 10", "description": "Add column", "risk_level": "low"},
        {"type": "column_add", "location": "line 20", "description": "Add column", "risk_level": "low"},
    ],
    "risks": ["Minor data type consideration"]
}

MEDIUM_ANALYSIS = {
    "procedure": "SP_MEDIUM",
    "complexity_assessment": "MEDIUM",
    "changes_required": [
        {"type": "column_add", "location": "lines 10-15", "description": "Add columns", "risk_level": "medium"},
        {"type": "column_add", "location": "line 50", "description": "Add column", "risk_level": "low"},
        {"type": "column_add", "location": "line 100", "description": "Add column", "risk_level": "low"},
        {"type": "insert_columns", "location": "line 150", "description": "Modify INSERT", "risk_level": "high"},
        {"type": "column_add", "location": "line 200", "description": "Add column", "risk_level": "low"},
        {"type": "column_add", "location": "line 250", "description": "Add column", "risk_level": "low"},
        {"type": "column_add", "location": "line 300", "description": "Add column", "risk_level": "low"},
        {"type": "column_add", "location": "line 350", "description": "Add column", "risk_level": "low"},
    ],
    "risks": ["High risk INSERT modification", "Data migration needed"]
}

COMPLEX_ANALYSIS = {
    "procedure": "SP_PROCESS_CLAIMS",
    "complexity_assessment": "HIGH",
    "changes_required": [
        {"type": "variable_declaration", "location": "lines 23-24", "description": "Add variables", "risk_level": "low"},
        {"type": "null_validation", "location": "lines 77-84", "description": "NULL checks", "risk_level": "medium"},
        {"type": "validation", "location": "after line 183", "description": "New validation rules", "risk_level": "medium"},
        {"type": "source_columns", "location": "lines 218-233", "description": "Add source columns", "risk_level": "low"},
        {"type": "derived_transformation", "location": "after line 287", "description": "JSON parsing and telematics", "risk_level": "high"},
        {"type": "insert_columns", "location": "lines 356-362", "description": "INSERT column list", "risk_level": "high"},
        {"type": "insert_select", "location": "lines 365-381", "description": "INSERT SELECT list", "risk_level": "high"},
        {"type": "insert_columns", "location": "lines 389-395", "description": "Second INSERT columns", "risk_level": "high"},
        {"type": "insert_select", "location": "lines 398-414", "description": "Second INSERT SELECT", "risk_level": "high"},
        {"type": "scd_change_detection", "location": "lines 327-335", "description": "SCD logic", "risk_level": "high"},
    ],
    "risks": [
        "High Risk: INSERT statement changes - Any error will break the entire procedure",
        "Medium Risk: JSON parsing logic - Invalid JSON could cause runtime errors",
        "Medium Risk: Investigator assignment logic - Need to ensure REF.INVESTIGATORS table exists"
    ],
    "new_logic": "JSON parsing for telematics, auto-assignment for investigators"
}

NEW_COLUMNS = [
    {"name": "telematics_data", "type": "VARIANT", "description": "JSON data from vehicle telematics"},
    {"name": "prior_claims_count", "type": "NUMBER(10,0)", "description": "Count of previous claims"},
    {"name": "assigned_investigator_id", "type": "VARCHAR(50)", "description": "FK to investigators table"}
]

SAMPLE_DDL = """CREATE OR REPLACE PROCEDURE SP_PROCESS_CLAIMS(P_BATCH_ID VARCHAR)
RETURNS VARCHAR
LANGUAGE SQL
AS
$$
DECLARE
    v_rows_processed INTEGER DEFAULT 0;
    v_new_count INTEGER DEFAULT 0;
BEGIN
    -- =============================================
    -- Section 1: VALIDATION
    -- =============================================

    -- 1.1: NULL validation
    INSERT INTO DOMAIN.ERROR_LOG
    SELECT * FROM validation_check;

    -- 1.2: Data type validation
    INSERT INTO DOMAIN.ERROR_LOG
    SELECT * FROM type_check;

    -- =============================================
    -- Section 2: TRANSFORMATION
    -- =============================================

    -- 2.1: Create temp table
    CREATE TEMPORARY TABLE TMP_CLAIMS AS
    SELECT
        claim_id,
        policy_id,
        customer_id,
        claim_date
    FROM STAGE.CLAIMS;

    -- 2.2: Apply transformations
    UPDATE TMP_CLAIMS SET processed = TRUE;

    -- =============================================
    -- Section 3: INSERT
    -- =============================================

    -- 3.5: INSERT new claims
    INSERT INTO DOMAIN.CLAIMS (
        claim_id, policy_id, customer_id,
        claim_date, stage_record_version
    )
    SELECT
        claim_id, policy_id, customer_id,
        claim_date, stage_record_version
    FROM DOMAIN.TMP_NEW_CLAIMS;

    -- 3.6: INSERT new version for changed claims
    INSERT INTO DOMAIN.CLAIMS (
        claim_id, policy_id, customer_id,
        claim_date, stage_record_version
    )
    SELECT
        claim_id, policy_id, customer_id,
        claim_date, stage_record_version
    FROM DOMAIN.TMP_CHANGED_CLAIMS;

    RETURN 'Success';
END;
$$;
"""


def test_assess_complexity_simple():
    """Test complexity assessment for simple analysis."""
    print("\n" + "=" * 70)
    print("TEST 1: Assess Complexity - Simple")
    print("=" * 70)

    complexity = assess_modification_complexity(SIMPLE_ANALYSIS)
    print(f"Analysis: {SIMPLE_ANALYSIS['procedure']}")
    print(f"Expected: simple")
    print(f"Result: {complexity}")

    assert complexity == "simple", f"Expected 'simple', got '{complexity}'"
    print("PASSED")
    return complexity


def test_assess_complexity_medium():
    """Test complexity assessment for medium analysis."""
    print("\n" + "=" * 70)
    print("TEST 2: Assess Complexity - Medium")
    print("=" * 70)

    complexity = assess_modification_complexity(MEDIUM_ANALYSIS)
    print(f"Analysis: {MEDIUM_ANALYSIS['procedure']}")
    print(f"Expected: medium")
    print(f"Result: {complexity}")

    assert complexity == "medium", f"Expected 'medium', got '{complexity}'"
    print("PASSED")
    return complexity


def test_assess_complexity_complex():
    """Test complexity assessment for complex analysis."""
    print("\n" + "=" * 70)
    print("TEST 3: Assess Complexity - Complex")
    print("=" * 70)

    complexity = assess_modification_complexity(COMPLEX_ANALYSIS)
    print(f"Analysis: {COMPLEX_ANALYSIS['procedure']}")
    print(f"Expected: complex")
    print(f"Result: {complexity}")

    assert complexity == "complex", f"Expected 'complex', got '{complexity}'"
    print("PASSED")
    return complexity


def test_select_strategy_single_pass():
    """Test strategy selection for single pass."""
    print("\n" + "=" * 70)
    print("TEST 4: Select Strategy - Single Pass")
    print("=" * 70)

    strategy = select_modification_strategy(200, "simple")
    print(f"Line count: 200, Complexity: simple")
    print(f"Expected: single_pass")
    print(f"Result: {strategy}")

    assert strategy == "single_pass", f"Expected 'single_pass', got '{strategy}'"
    print("PASSED")
    return strategy


def test_select_strategy_sectional():
    """Test strategy selection for sectional approach."""
    print("\n" + "=" * 70)
    print("TEST 5: Select Strategy - Sectional")
    print("=" * 70)

    # Medium size procedure
    strategy1 = select_modification_strategy(450, "medium")
    print(f"Line count: 450, Complexity: medium")
    print(f"Expected: sectional")
    print(f"Result: {strategy1}")
    assert strategy1 == "sectional", f"Expected 'sectional', got '{strategy1}'"

    # Simple but larger
    strategy2 = select_modification_strategy(350, "simple")
    print(f"\nLine count: 350, Complexity: simple")
    print(f"Expected: sectional")
    print(f"Result: {strategy2}")
    assert strategy2 == "sectional", f"Expected 'sectional', got '{strategy2}'"

    print("PASSED")
    return strategy1


def test_select_strategy_test_driven():
    """Test strategy selection for test-driven sectional."""
    print("\n" + "=" * 70)
    print("TEST 6: Select Strategy - Test Driven Sectional")
    print("=" * 70)

    # Large procedure
    strategy1 = select_modification_strategy(700, "medium")
    print(f"Line count: 700, Complexity: medium")
    print(f"Expected: test_driven_sectional")
    print(f"Result: {strategy1}")
    assert strategy1 == "test_driven_sectional", f"Expected 'test_driven_sectional', got '{strategy1}'"

    # Complex procedure
    strategy2 = select_modification_strategy(500, "complex")
    print(f"\nLine count: 500, Complexity: complex")
    print(f"Expected: test_driven_sectional")
    print(f"Result: {strategy2}")
    assert strategy2 == "test_driven_sectional", f"Expected 'test_driven_sectional', got '{strategy2}'"

    print("PASSED")
    return strategy1


def test_chunk_by_section_markers():
    """Test DDL chunking by section markers."""
    print("\n" + "=" * 70)
    print("TEST 7: Chunk by Section Markers")
    print("=" * 70)

    sections = chunk_by_section_markers(SAMPLE_DDL)

    print(f"\nFound {len(sections)} sections:")
    for section in sections:
        print(f"\n  Section: {section['name']}")
        print(f"  Lines: {section['start_line']} - {section['end_line']}")
        print(f"  Marker: {section['marker']}")
        print(f"  Code preview: {section['code'][:50]}...")

    # Should find the major sections
    assert len(sections) >= 3, f"Expected at least 3 sections, got {len(sections)}"

    # Check section names contain expected content
    section_names = [s['name'].lower() for s in sections]
    found_validation = any('validation' in name for name in section_names)
    found_transform = any('transform' in name for name in section_names)
    found_insert = any('insert' in name for name in section_names)

    print(f"\nFound VALIDATION section: {found_validation}")
    print(f"Found TRANSFORMATION section: {found_transform}")
    print(f"Found INSERT section: {found_insert}")

    assert found_validation, "Should find VALIDATION section"
    assert found_transform, "Should find TRANSFORMATION section"
    assert found_insert, "Should find INSERT section"

    print("PASSED")
    return sections


def test_create_modification_outline():
    """Test modification outline creation."""
    print("\n" + "=" * 70)
    print("TEST 8: Create Modification Outline")
    print("=" * 70)

    outline = create_modification_outline(COMPLEX_ANALYSIS, NEW_COLUMNS)

    print("\nOutline created:")
    print("-" * 70)
    print(outline[:2000])
    if len(outline) > 2000:
        print(f"\n... [{len(outline) - 2000} more characters]")
    print("-" * 70)

    # Check outline contains key elements
    assert "SP_PROCESS_CLAIMS" in outline, "Should contain procedure name"
    assert "telematics_data" in outline, "Should contain new column names"
    assert "prior_claims_count" in outline, "Should contain new column names"
    assert "IMPLEMENTATION ORDER" in outline, "Should contain implementation order"
    assert "RISKS" in outline, "Should contain risks section"

    print("\nPASSED")
    return outline


def test_get_sections_needing_modification():
    """Test identifying sections that need modification."""
    print("\n" + "=" * 70)
    print("TEST 9: Get Sections Needing Modification")
    print("=" * 70)

    manager = ContextManager()
    sections = manager.chunk_by_section_markers(SAMPLE_DDL)

    # Create analysis with specific line numbers matching our sample DDL
    analysis = {
        "changes_required": [
            {"location": "line 15", "description": "Add validation"},
            {"location": "lines 45-50", "description": "Modify INSERT"},
        ]
    }

    sections_to_modify = manager.get_sections_needing_modification(sections, analysis)

    print(f"\nSections needing modification: {len(sections_to_modify)}")
    for section in sections_to_modify:
        print(f"\n  Section: {section['name']}")
        print(f"  Lines: {section['start_line']} - {section['end_line']}")
        print(f"  Modification lines: {section.get('modification_lines', [])}")

    print("PASSED")
    return sections_to_modify


def test_token_estimation():
    """Test token count estimation."""
    print("\n" + "=" * 70)
    print("TEST 10: Token Estimation")
    print("=" * 70)

    manager = ContextManager()

    # Test with sample DDL
    tokens = manager.estimate_token_count(SAMPLE_DDL)
    print(f"Sample DDL length: {len(SAMPLE_DDL)} characters")
    print(f"Estimated tokens: {tokens}")

    # Test context fit - use small window that our sample won't fit in
    # Sample is ~416 tokens, 70% of 500 = 350, so it won't fit
    fits_small = manager.will_fit_in_context(SAMPLE_DDL, max_tokens=500)
    fits_large = manager.will_fit_in_context(SAMPLE_DDL, max_tokens=100000)

    print(f"\nFits in 500 token context: {fits_small}")
    print(f"Fits in 100K context: {fits_large}")

    assert not fits_small, "Sample DDL should not fit in 500 token context"
    assert fits_large, "Sample DDL should fit in 100K context"

    print("PASSED")
    return tokens


def test_with_real_procedure():
    """Test with the actual SP_PROCESS_CLAIMS procedure if available."""
    print("\n" + "=" * 70)
    print("TEST 11: Real Procedure Test (if available)")
    print("=" * 70)

    procedure_file = project_root / "generated_code" / "procedures" / "sp_process_claims_v2.sql"

    if not procedure_file.exists():
        print("Modified procedure file not found. Skipping real procedure test.")
        return None

    with open(procedure_file) as f:
        real_ddl = f.read()

    manager = ContextManager()

    # Test chunking
    sections = manager.chunk_by_section_markers(real_ddl)
    print(f"\nReal procedure: {len(real_ddl)} characters, {len(real_ddl.split(chr(10)))} lines")
    print(f"Sections found: {len(sections)}")

    for section in sections[:5]:  # Show first 5
        print(f"  - {section['name']} (lines {section['start_line']}-{section['end_line']})")
    if len(sections) > 5:
        print(f"  ... and {len(sections) - 5} more sections")

    # Test strategy selection
    line_count = len(real_ddl.split('\n'))
    complexity = manager.assess_modification_complexity(COMPLEX_ANALYSIS)
    strategy = manager.select_modification_strategy(line_count, complexity)

    print(f"\nLine count: {line_count}")
    print(f"Complexity: {complexity}")
    print(f"Recommended strategy: {strategy}")

    # Test token estimation
    tokens = manager.estimate_token_count(real_ddl)
    fits = manager.will_fit_in_context(real_ddl)

    print(f"\nEstimated tokens: {tokens}")
    print(f"Fits in default context: {fits}")

    print("PASSED")
    return {
        "sections": len(sections),
        "line_count": line_count,
        "strategy": strategy,
        "tokens": tokens
    }


def run_all_tests():
    """Run all context manager tests."""
    print("\n" + "=" * 70)
    print("CONTEXT MANAGER TESTS")
    print("=" * 70)

    results = []

    # Complexity assessment tests
    results.append(("test_assess_complexity_simple", test_assess_complexity_simple()))
    results.append(("test_assess_complexity_medium", test_assess_complexity_medium()))
    results.append(("test_assess_complexity_complex", test_assess_complexity_complex()))

    # Strategy selection tests
    results.append(("test_select_strategy_single_pass", test_select_strategy_single_pass()))
    results.append(("test_select_strategy_sectional", test_select_strategy_sectional()))
    results.append(("test_select_strategy_test_driven", test_select_strategy_test_driven()))

    # Chunking and outline tests
    results.append(("test_chunk_by_section_markers", test_chunk_by_section_markers()))
    results.append(("test_create_modification_outline", test_create_modification_outline()))
    results.append(("test_get_sections_needing_modification", test_get_sections_needing_modification()))
    results.append(("test_token_estimation", test_token_estimation()))

    # Real procedure test
    results.append(("test_with_real_procedure", test_with_real_procedure()))

    print("\n" + "=" * 70)
    print("ALL CONTEXT MANAGER TESTS COMPLETE")
    print("=" * 70)

    passed = sum(1 for _, r in results if r is not None)
    print(f"\nTests passed: {passed}/{len(results)}")

    return results


def main():
    """Run tests based on command line arguments."""
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="Run quick tests only")
    args = parser.parse_args()

    if args.quick:
        # Run just the basic tests
        test_assess_complexity_simple()
        test_select_strategy_sectional()
        test_chunk_by_section_markers()
    else:
        run_all_tests()


if __name__ == "__main__":
    main()
