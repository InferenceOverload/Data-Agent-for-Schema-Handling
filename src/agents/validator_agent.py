"""Validator Agent that verifies generated code correctness before deployment."""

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
from src.tools.snowflake_tools import (
    get_object_ddl,
    discover_all_tables,
    query_snowflake_metadata
)


class ValidatorAgent:
    """Agent that validates generated SQL code before deployment."""

    def __init__(self):
        """Initialize the Validator Agent."""

        self.model = BedrockModel(
            model_id="us.anthropic.claude-sonnet-4-20250514-v1:0",
            temperature=0.1,  # Low temperature for consistent validation
        )

        self.system_prompt = """You are an expert SQL validator specializing in Snowflake code review.

Your job is to verify that generated SQL code is correct, safe, and ready for deployment.

AVAILABLE TOOLS:
- validate_sql_syntax: Check if SQL is syntactically valid
- check_table_exists: Verify a table exists in Snowflake
- check_column_exists: Verify a column exists in a table
- compare_code_diff: Compare original vs modified code
- extract_new_columns_from_alter: Parse ALTER TABLE statements
- verify_foreign_key_target: Validate FK relationships
- validate_column_type_compatibility: Check type compatibility
- generate_test_case: Create test SQL for validation
- get_object_ddl: Get current DDL from Snowflake
- discover_all_tables: List all tables
- query_snowflake_metadata: Query Snowflake metadata

VALIDATION CHECKLIST:
1. SYNTAX: All SQL must be syntactically valid
2. SEMANTICS: Table/column references must exist or be created in proper order
3. DEPENDENCIES: FK targets must exist, JOIN columns must match types
4. SAFETY: No destructive operations without explicit confirmation
5. CONSISTENCY: Changes must be applied consistently across all layers

SEVERITY LEVELS:
- ERROR: Must be fixed before deployment (blocks execution)
- WARNING: Should be reviewed (may cause issues)
- INFO: Informational note (best practice suggestions)

OUTPUT FORMAT:
Always provide a structured validation report with:
- Overall status (PASS/FAIL/WARN)
- List of issues by severity
- Specific line numbers where applicable
- Recommended fixes

Be thorough but practical. Focus on issues that could cause runtime errors or data problems.
"""

        # Combine validation tools with needed Snowflake tools
        all_tools = VALIDATION_TOOLS + [
            get_object_ddl,
            discover_all_tables,
            query_snowflake_metadata
        ]

        self.agent = Agent(
            model=self.model,
            tools=all_tools,
            system_prompt=self.system_prompt
        )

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
            # Truncate very long files for the prompt
            preview = content[:2000] + "..." if len(content) > 2000 else content
            query += f"\n\n=== {name} ===\n{preview}"

        query += """

For each file:
1. Use validate_sql_syntax to check the SQL
2. Report any syntax errors found
3. Note any warnings or potential issues

Provide a summary with overall status (PASS/FAIL) and details for each file."""

        print("=" * 70)
        print("VALIDATOR - Syntax Validation")
        print("=" * 70)
        print(f"\nValidating {len(files)} files...")
        print("-" * 70)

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

        print("=" * 70)
        print("VALIDATOR - Semantic Validation")
        print("=" * 70)
        print("-" * 70)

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
2. For any FK columns (like assigned_investigator_id), use verify_foreign_key_target to check the target exists
3. Check that tables being modified exist using check_table_exists
4. Verify column types are appropriate

If any FK targets don't exist, this is a blocking ERROR.
If tables don't exist, this is a blocking ERROR.

Provide clear deployment order recommendations."""

        print("=" * 70)
        print("VALIDATOR - Dependency Validation")
        print("=" * 70)
        print("-" * 70)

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

        print("=" * 70)
        print(f"VALIDATOR - Backward Compatibility: {object_name}")
        print("=" * 70)
        print("-" * 70)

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

        print("=" * 70)
        print("VALIDATOR - Generate Test Cases")
        print("=" * 70)
        print("-" * 70)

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

        # Summary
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
