"""
Validator Agent - Validates requirements and generated code.

This agent performs TWO types of validation:
1. PRE-VALIDATION: Before code generation, verify that referenced objects exist
2. POST-VALIDATION: After code generation, verify syntax and semantics

The pre-validation ensures we don't generate code for non-existent tables,
and the post-validation ensures the generated code is correct.
"""

import json
import os
import sys
from pathlib import Path
from typing import List, Dict, Optional, Any

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import Agent
from strands.models import BedrockModel
from src.tools.validation_tools import VALIDATION_TOOLS
from src.tools.pre_validation_tools import PRE_VALIDATION_TOOLS
from src.tools.snowflake_tools import (
    get_object_ddl,
    discover_all_tables,
    query_snowflake_metadata
)

from src.models.agent_contracts import (
    ValidationResult,
    ValidationCheckResult,
    ValidationStatus,
    AlignmentResult,
)


class ValidatorAgent:
    """Agent that validates requirements before code generation and code after generation."""

    def __init__(self):
        """Initialize the Validator Agent."""

        self.model = BedrockModel(
            model_id="us.anthropic.claude-sonnet-4-20250514-v1:0",
            temperature=0.1,  # Low temperature for consistent validation
        )

        self.system_prompt = """You are an expert Snowflake validator for a Data Engineering automation system.

You perform TWO types of validation:

1. PRE-VALIDATION (before code generation):
   - Verify source tables exist
   - Verify target tables exist (for ALTER operations)
   - Verify reference tables exist (for FK relationships)
   - Verify required columns exist
   - Verify procedures and tasks exist (for modifications)

2. POST-VALIDATION (after code generation):
   - Validate SQL syntax
   - Check semantic correctness
   - Verify dependencies
   - Generate test cases

AVAILABLE TOOLS FOR PRE-VALIDATION:
- validate_table_exists: Check if a table exists
- validate_columns_exist: Check if columns exist in a table
- validate_procedure_exists: Check if a procedure exists
- validate_task_exists: Check if a task exists
- validate_stream_exists: Check if a stream exists
- validate_schema_exists: Check if a schema exists
- validate_reference_table: Validate reference table for FK
- batch_validate_tables: Validate multiple tables at once

AVAILABLE TOOLS FOR POST-VALIDATION:
- validate_sql_syntax: Check SQL syntax
- check_table_exists: Verify table existence
- check_column_exists: Verify column existence
- compare_code_diff: Compare original vs modified code
- extract_new_columns_from_alter: Parse ALTER statements
- verify_foreign_key_target: Validate FK relationships
- validate_column_type_compatibility: Check type compatibility
- generate_test_case: Create validation test SQL

SEVERITY LEVELS:
- ERROR: Must be fixed (blocks execution)
- WARNING: Should be reviewed
- INFO: Informational note

OUTPUT FORMAT:
Always provide structured results with:
- Overall status (PASS/FAIL/WARN)
- List of checks performed
- Issues found by severity
- Recommendations

Be thorough but practical. Focus on issues that could cause runtime errors."""

        # Combine all tools
        all_tools = PRE_VALIDATION_TOOLS + VALIDATION_TOOLS + [
            get_object_ddl,
            discover_all_tables,
            query_snowflake_metadata
        ]

        self.agent = Agent(
            model=self.model,
            tools=all_tools,
            system_prompt=self.system_prompt
        )

    # =========================================================================
    # PRE-VALIDATION METHODS (Before Code Generation)
    # =========================================================================

    def pre_validate(self, alignment_result: AlignmentResult) -> ValidationResult:
        """
        Perform pre-validation before code generation.

        This validates that all referenced objects exist in Snowflake.

        Args:
            alignment_result: Result from Alignment Agent

        Returns:
            ValidationResult with pre-validation checks
        """
        print("\n" + "=" * 70)
        print("PRE-VALIDATION - Verifying Referenced Objects")
        print("=" * 70)

        result = ValidationResult(
            success=True,
            status=ValidationStatus.PASSED,
            can_proceed=True
        )

        # Build list of objects to validate
        tables_to_check = []
        ref_tables_to_check = []
        procedures_to_check = []

        # Target tables (tables being modified)
        for target in alignment_result.target_products:
            tables_to_check.append(target.full_name)

        # Reference tables (for FK relationships)
        ref_tables_to_check.extend(alignment_result.reference_tables_needed)

        # Procedures to modify
        procedures_to_check.extend(alignment_result.required_procedures)

        # Build validation query
        validation_items = []

        if tables_to_check:
            validation_items.append(f"TARGET TABLES: {', '.join(tables_to_check)}")

        if ref_tables_to_check:
            validation_items.append(f"REFERENCE TABLES: {', '.join(ref_tables_to_check)}")

        if procedures_to_check:
            validation_items.append(f"PROCEDURES: {', '.join(procedures_to_check)}")

        if not validation_items:
            print("  No objects to validate")
            result.warnings.append("No objects specified for validation")
            return result

        query = f"""Perform pre-validation for these objects:

{chr(10).join(validation_items)}

VALIDATION STEPS:
1. For each target table, use validate_table_exists to verify it exists
2. For each reference table, use validate_reference_table to verify FK targets
3. For each procedure, use validate_procedure_exists to verify it exists

Report findings as:
- PASS: Object exists and is ready
- FAIL: Object does not exist (blocking)
- WARN: Object exists but has issues

Provide specific recommendations for any failures."""

        print(f"\n  Validating {len(tables_to_check)} tables, {len(ref_tables_to_check)} reference tables, {len(procedures_to_check)} procedures...")

        response = self.agent(query)

        # Parse response and update result
        response_text = str(response)

        # Count checks
        result.total_checks = len(tables_to_check) + len(ref_tables_to_check) + len(procedures_to_check)

        # Analyze response for failures
        if "FAIL" in response_text.upper() or "DOES NOT EXIST" in response_text.upper():
            result.status = ValidationStatus.FAILED
            result.can_proceed = False
            result.success = False

            # Try to extract missing objects
            for table in tables_to_check:
                if table.upper() in response_text.upper() and "NOT EXIST" in response_text.upper():
                    result.tables_missing.append(table)
                else:
                    result.tables_validated.append(table)

            for ref in ref_tables_to_check:
                if ref.upper() in response_text.upper() and "NOT EXIST" in response_text.upper():
                    result.ref_tables_missing.append(ref)
                else:
                    result.ref_tables_validated.append(ref)

        elif "WARN" in response_text.upper():
            result.status = ValidationStatus.WARNING
            result.can_proceed = True
            result.tables_validated = tables_to_check
            result.ref_tables_validated = ref_tables_to_check
        else:
            result.status = ValidationStatus.PASSED
            result.tables_validated = tables_to_check
            result.ref_tables_validated = ref_tables_to_check

        result.passed_checks = len(result.tables_validated) + len(result.ref_tables_validated)
        result.failed_checks = len(result.tables_missing) + len(result.ref_tables_missing)

        # Add check results
        for table in result.tables_validated:
            result.checks.append(ValidationCheckResult(
                check_name=f"Table exists: {table}",
                status=ValidationStatus.PASSED,
                message=f"Table {table} exists"
            ))

        for table in result.tables_missing:
            result.checks.append(ValidationCheckResult(
                check_name=f"Table exists: {table}",
                status=ValidationStatus.FAILED,
                message=f"Table {table} does not exist"
            ))
            result.errors.append(f"Table {table} does not exist")

        print(f"\n  Pre-validation completed:")
        print(f"    Status: {result.status.value}")
        print(f"    Checks: {result.passed_checks}/{result.total_checks} passed")
        print(f"    Can proceed: {result.can_proceed}")

        return result

    def validate_source_tables(self, table_names: List[str]) -> Dict[str, Any]:
        """
        Validate that source tables exist.

        Args:
            table_names: List of table names to validate

        Returns:
            Validation results
        """
        tables_str = ','.join(table_names)

        query = f"""Validate these source tables exist using batch_validate_tables:

TABLES: {tables_str}

For each table:
1. Check if it exists
2. Get column count
3. Report any issues"""

        print(f"\n  Validating {len(table_names)} source tables...")

        response = self.agent(query)

        return {
            "tables_checked": table_names,
            "result": str(response)
        }

    def validate_reference_tables(self, ref_tables: List[str]) -> Dict[str, Any]:
        """
        Validate reference tables for FK relationships.

        Args:
            ref_tables: List of reference table names

        Returns:
            Validation results
        """
        query = f"""Validate these reference tables for FK relationships:

REFERENCE TABLES: {', '.join(ref_tables)}

For each table, use validate_reference_table to check:
1. Table exists
2. Has standard ID/key columns for FK relationships

Report any missing tables as ERRORS."""

        print(f"\n  Validating {len(ref_tables)} reference tables...")

        response = self.agent(query)

        return {
            "ref_tables_checked": ref_tables,
            "result": str(response)
        }

    # =========================================================================
    # POST-VALIDATION METHODS (After Code Generation)
    # =========================================================================

    def validate_syntax_all_files(self, files: Dict[str, str]) -> Dict[str, Any]:
        """
        Validate syntax of all generated SQL files.

        Args:
            files: Dict mapping filename to SQL content

        Returns:
            Dict with validation results for each file
        """
        file_list = "\n".join([f"- {name}: {len(content)} chars" for name, content in files.items()])

        query = f"""Validate the SQL syntax for these generated files:

FILES TO VALIDATE:
{file_list}

FILE CONTENTS:
"""
        for name, content in files.items():
            preview = content[:2000] + "..." if len(content) > 2000 else content
            query += f"\n\n=== {name} ===\n{preview}"

        query += """

For each file:
1. Use validate_sql_syntax to check the SQL
2. Report any syntax errors found
3. Note any warnings or potential issues

Provide a summary with overall status (PASS/FAIL) and details for each file."""

        print("\n" + "=" * 70)
        print("POST-VALIDATION - Syntax Check")
        print("=" * 70)
        print(f"\n  Validating {len(files)} files...")

        response = self.agent(query)

        return {
            "validation_type": "syntax",
            "files_checked": list(files.keys()),
            "result": str(response)
        }

    def validate_semantics(self, sql_code: str, context: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Validate semantic correctness of SQL code.

        Args:
            sql_code: SQL code to validate
            context: Optional context with table/column info

        Returns:
            Dict with semantic validation results
        """
        context_str = ""
        if context:
            context_str = f"\nCONTEXT:\n{json.dumps(context, indent=2)}"

        query = f"""Perform semantic validation on this SQL code:

SQL CODE:
{sql_code[:3000]}...

{context_str}

VALIDATE:
1. All referenced tables exist (use check_table_exists)
2. All referenced columns exist (use check_column_exists)
3. Data types are compatible in expressions
4. JOIN conditions are valid
5. INSERT/MERGE column lists match value lists

For each issue found, categorize as ERROR, WARNING, or INFO.
Provide specific recommendations for fixes."""

        print("\n" + "=" * 70)
        print("POST-VALIDATION - Semantic Check")
        print("=" * 70)

        response = self.agent(query)

        return {
            "validation_type": "semantic",
            "result": str(response)
        }

    def validate_dependencies(self, alter_statements: str, new_columns: List[Dict]) -> Dict[str, Any]:
        """
        Validate dependencies and foreign key relationships.

        Args:
            alter_statements: ALTER TABLE statements to validate
            new_columns: List of new column specifications

        Returns:
            Dict with dependency validation results
        """
        columns_info = json.dumps(new_columns, indent=2)

        query = f"""Validate dependencies for these schema changes:

ALTER STATEMENTS:
{alter_statements}

NEW COLUMNS:
{columns_info}

VALIDATE:
1. Extract columns from ALTER statements using extract_new_columns_from_alter
2. For any FK columns, use verify_foreign_key_target to check the target exists
3. Check that tables being modified exist using check_table_exists
4. Verify column types are appropriate

If any FK targets don't exist, this is a blocking ERROR.
Provide clear deployment order recommendations."""

        print("\n" + "=" * 70)
        print("POST-VALIDATION - Dependencies")
        print("=" * 70)

        response = self.agent(query)

        return {
            "validation_type": "dependencies",
            "result": str(response)
        }

    def validate_backward_compatibility(
        self,
        original_code: str,
        modified_code: str,
        object_name: str
    ) -> Dict[str, Any]:
        """
        Validate that modifications are backward compatible.

        Args:
            original_code: Original SQL code
            modified_code: Modified SQL code
            object_name: Name of object being modified

        Returns:
            Dict with backward compatibility validation results
        """
        query = f"""Analyze backward compatibility for modifications to {object_name}:

Use compare_code_diff to analyze the changes between original and modified code.

ORIGINAL CODE (excerpt):
{original_code[:1500]}...

MODIFIED CODE (excerpt):
{modified_code[:1500]}...

VALIDATE:
1. No existing columns are removed
2. No existing columns have type changes that could break
3. New columns have appropriate defaults for existing data
4. Procedure signature hasn't changed (same parameters)
5. Error handling is preserved

Report any breaking changes as ERRORS.
Report potential issues as WARNINGS.
Note improvements as INFO."""

        print("\n" + "=" * 70)
        print(f"POST-VALIDATION - Backward Compatibility: {object_name}")
        print("=" * 70)

        response = self.agent(query)

        return {
            "validation_type": "backward_compatibility",
            "object_name": object_name,
            "result": str(response)
        }

    def generate_test_cases(self, new_columns: List[Dict], tables: List[str]) -> Dict[str, Any]:
        """
        Generate test cases for validating schema changes after deployment.

        Args:
            new_columns: List of new column specifications
            tables: List of tables being modified

        Returns:
            Dict with generated test cases
        """
        columns_info = "\n".join([f"- {col['name']} ({col.get('type', 'UNKNOWN')})" for col in new_columns])
        tables_info = "\n".join([f"- {t}" for t in tables])

        query = f"""Generate test cases to validate these schema changes after deployment:

NEW COLUMNS:
{columns_info}

TABLES MODIFIED:
{tables_info}

Generate test cases using generate_test_case for each combination:
1. column_exists - verify each new column exists in each table
2. data_type - verify column types match specifications
3. default_value - verify defaults are set correctly

Also create integration test suggestions for:
- Inserting a row with new columns
- Querying new columns
- Updating new columns
- Verifying derived column calculations

Output all test SQL that can be run after deployment."""

        print("\n" + "=" * 70)
        print("POST-VALIDATION - Generate Test Cases")
        print("=" * 70)

        response = self.agent(query)

        return {
            "validation_type": "test_generation",
            "new_columns": new_columns,
            "tables": tables,
            "result": str(response)
        }

    def run_full_validation(
        self,
        generated_files: Dict[str, str],
        new_columns: List[Dict],
        tables: List[str],
        change_request_id: str = "CR-001"
    ) -> Dict[str, Any]:
        """
        Run complete validation suite on generated code.

        Args:
            generated_files: Dict mapping filename to SQL content
            new_columns: List of new column specifications
            tables: List of tables being modified
            change_request_id: Change request ID

        Returns:
            Comprehensive validation report
        """
        print("\n" + "=" * 70)
        print(f"FULL VALIDATION SUITE - {change_request_id}")
        print("=" * 70)

        results = {
            "change_request_id": change_request_id,
            "validations": []
        }

        # 1. Syntax validation
        print("\n[1/4] Running syntax validation...")
        syntax_result = self.validate_syntax_all_files(generated_files)
        results["validations"].append(syntax_result)

        # 2. Dependency validation (for ALTER statements)
        print("\n[2/4] Running dependency validation...")
        alter_content = ""
        for name, content in generated_files.items():
            if "alter" in name.lower():
                alter_content = content
                break
        if alter_content:
            dep_result = self.validate_dependencies(alter_content, new_columns)
            results["validations"].append(dep_result)

        # 3. Generate test cases
        print("\n[3/4] Generating test cases...")
        test_result = self.generate_test_cases(new_columns, tables)
        results["validations"].append(test_result)

        # 4. Overall assessment
        print("\n[4/4] Generating overall assessment...")
        overall_query = f"""Based on the validation results, provide an overall deployment assessment:

CHANGE REQUEST: {change_request_id}
FILES VALIDATED: {len(generated_files)}
NEW COLUMNS: {len(new_columns)}
TABLES AFFECTED: {len(tables)}

Provide:
1. OVERALL STATUS: APPROVED / NEEDS_REVIEW / BLOCKED
2. Summary of any blocking issues
3. Summary of warnings to review
4. Recommended deployment steps
5. Rollback guidance

Be concise but complete."""

        overall_response = self.agent(overall_query)
        results["overall_assessment"] = str(overall_response)

        print("\n" + "=" * 70)
        print("VALIDATION COMPLETE")
        print("=" * 70)

        return results

    def quick_validate(self, sql_code: str) -> Dict[str, Any]:
        """
        Quick validation for a single SQL statement.

        Args:
            sql_code: SQL to validate

        Returns:
            Quick validation result
        """
        query = f"""Quickly validate this SQL code:

```sql
{sql_code}
```

Use validate_sql_syntax to check it.
Return: VALID/INVALID with brief explanation."""

        response = self.agent(query)

        return {
            "validation_type": "quick",
            "result": str(response)
        }
