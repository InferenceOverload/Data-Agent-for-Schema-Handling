"""Code Generator Agent that creates modified SQL code based on analysis results."""

import json
import os
import sys
from pathlib import Path
from typing import List, Dict, Optional

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import Agent
from strands.models import BedrockModel
from src.tools.code_generation_tools import CODE_GENERATION_TOOLS
from src.tools.snowflake_tools import get_full_procedure_ddl, get_object_ddl, discover_all_tasks
from src.tools.analysis_tools import (
    find_pattern_in_sql,
    get_sql_line_range,
    analyze_insert_statements,
    count_sql_lines
)


class CodeGeneratorAgent:
    """Agent that generates modified SQL code based on analysis results."""

    def __init__(self):
        """Initialize the Code Generator Agent."""

        self.model = BedrockModel(
            model_id="us.anthropic.claude-sonnet-4-20250514-v1:0",
            temperature=0.1,  # Very low for precise code generation
        )

        self.system_prompt = """You are an expert SQL code generator specializing in Snowflake stored procedures and tasks.

Your job is to generate production-ready SQL modifications based on analysis results. You must preserve existing logic while adding new column handling.

AVAILABLE TOOLS:
- generate_alter_table_statement: Generate ALTER TABLE ADD COLUMN statements
- insert_code_at_line_number: Insert code after a specific line
- replace_code_block: Replace a range of lines with new code
- add_documentation_comment: Add documentation comments
- format_column_list_for_insert: Format column lists properly
- wrap_sql_in_transaction: Wrap in BEGIN/COMMIT
- add_agent_modification_header: Add modification header
- insert_columns_into_list: Insert columns into existing lists
- generate_validation_insert: Generate validation INSERT statements
- generate_derived_column_case: Generate CASE statements for derived columns
- get_full_procedure_ddl: Get procedure DDL from Snowflake
- get_object_ddl: Get DDL for other objects
- find_pattern_in_sql: Find patterns in SQL
- get_sql_line_range: Get specific lines from SQL

CODE GENERATION RULES:
1. NEVER remove existing columns or logic
2. Always add new columns at logical positions (end of lists, or grouped with related columns)
3. Match existing code style and indentation
4. Add comments to document changes: "-- Added by DE Agent for CR-XXX"
5. Use proper Snowflake SQL syntax
6. Handle NULL values safely with COALESCE or CASE
7. For VARIANT columns (JSON), use safe parsing with TRY_CAST

OUTPUT QUALITY:
- Code must be syntactically valid SQL
- Proper indentation matching existing code
- Comments explaining changes
- Rollback guidance as comments

When modifying procedures:
1. First get the current DDL
2. Make changes incrementally
3. Track line number shifts as you add lines
4. Validate final structure
"""

        # Combine code generation tools with needed snowflake/analysis tools
        all_tools = CODE_GENERATION_TOOLS + [
            get_full_procedure_ddl,
            get_object_ddl,
            discover_all_tasks,
            find_pattern_in_sql,
            get_sql_line_range,
            analyze_insert_statements,
            count_sql_lines
        ]

        self.agent = Agent(
            model=self.model,
            tools=all_tools,
            system_prompt=self.system_prompt
        )

    def generate_alter_statements(self, tables: List[str], new_columns: List[Dict]) -> Dict:
        """Generate ALTER TABLE statements for adding new columns to multiple tables.

        Args:
            tables: List of table names (e.g., ['STAGE.CLAIMS', 'DOMAIN.CLAIMS'])
            new_columns: List of column specifications

        Returns:
            Dict mapping table names to their ALTER statements
        """
        columns_json = json.dumps(new_columns)

        query = f"""Generate ALTER TABLE ADD COLUMN statements for adding these new columns to the following tables:

TABLES:
{chr(10).join('- ' + t for t in tables)}

NEW COLUMNS (JSON):
{columns_json}

For each table:
1. Generate the ALTER TABLE statement using generate_alter_table_statement
2. Include appropriate DEFAULT values where applicable
3. Make columns nullable initially for safety

Return all generated ALTER statements."""

        print("=" * 70)
        print("CODE GENERATOR - ALTER TABLE Statements")
        print("=" * 70)
        print(f"\nTables: {len(tables)}")
        print(f"New columns: {len(new_columns)}")
        print("-" * 70)

        response = self.agent(query)

        return {
            "tables": tables,
            "new_columns": new_columns,
            "result": str(response)
        }

    def modify_procedure(
        self,
        procedure_name: str,
        new_columns: List[Dict],
        change_request_id: str = "CR-001"
    ) -> Dict:
        """Generate modified procedure with new columns added at all required locations.

        Args:
            procedure_name: Name of procedure to modify
            new_columns: List of new column specifications
            change_request_id: Change request ID for documentation

        Returns:
            Dict with original and modified procedure code
        """
        columns_summary = "\n".join([
            f"- {col['name']} ({col.get('type', 'UNKNOWN')}): {col.get('description', '')}"
            for col in new_columns
        ])

        query = f"""Modify the stored procedure {procedure_name} to add support for these new columns:

NEW COLUMNS:
{columns_summary}

REQUIRED MODIFICATIONS (based on prior analysis):
1. Variable declarations section (~line 23): Add variables for new column processing
2. NULL validation section (~lines 77-84): Add NULL checks for required new columns
3. New validation rules (~line 183): Add validation for prior_claims_count >= 0 and telematics JSON validity
4. TMP_CLAIMS_TRANSFORMED SELECT (~lines 218-233): Add new source columns
5. Derived column calculations (~line 287): Add transformations:
   - telematics_safety_score: Extract from telematics_data:safety_score
   - telematics_harsh_braking_count: Extract from telematics_data:harsh_braking_count
   - final_assigned_investigator_id: Auto-assign if fraud_flag=TRUE and amount > 100000
6. INSERT column lists (4 locations ~lines 356-414): Add new columns to both INSERT statements
7. SCD change detection (~lines 327-335): Add new columns to change detection WHERE clause

STEPS:
1. First, get the current procedure DDL using get_full_procedure_ddl with procedure_name="{procedure_name}"
2. Then systematically make each modification
3. Add comments: "-- Added by DE Agent for {change_request_id}"
4. Track line number shifts as you add lines
5. Return the complete modified procedure

Generate the modified procedure with all changes applied."""

        print("=" * 70)
        print(f"CODE GENERATOR - Modify Procedure: {procedure_name}")
        print("=" * 70)
        print(f"\nChange Request: {change_request_id}")
        print(f"New columns: {len(new_columns)}")
        print("-" * 70)

        response = self.agent(query)

        return {
            "procedure": procedure_name,
            "new_columns": new_columns,
            "change_request_id": change_request_id,
            "result": str(response)
        }

    def modify_task(
        self,
        task_name: str,
        new_columns: List[Dict],
        change_request_id: str = "CR-001"
    ) -> Dict:
        """Generate modified task SQL with new columns.

        Args:
            task_name: Name of task to modify
            new_columns: List of new column specifications
            change_request_id: Change request ID for documentation

        Returns:
            Dict with modified task SQL
        """
        columns_summary = "\n".join([
            f"- {col['name']}: {col.get('transformation', 'pass through')}"
            for col in new_columns
        ])

        query = f"""Modify the task {task_name} to include these new columns:

NEW COLUMNS:
{columns_summary}

REQUIRED MODIFICATIONS:
1. SELECT clause: Add new columns from source table
2. JOIN clause: Add JOIN to REF.INVESTIGATORS if assigned_investigator_id needs lookup
3. Derived columns: Add CASE expressions for derived values
4. MERGE INTO target: Add new columns to column list and UPDATE/INSERT clauses

STEPS:
1. Get the current task DDL using get_object_ddl with object_type="TASK" and object_name="{task_name}"
2. Identify the SELECT clause
3. Add new columns with appropriate transformations
4. Add any needed JOINs
5. Update the MERGE/INSERT target column lists
6. Add comment: "-- Modified by DE Agent for {change_request_id}"

Generate the complete modified task SQL."""

        print("=" * 70)
        print(f"CODE GENERATOR - Modify Task: {task_name}")
        print("=" * 70)
        print("-" * 70)

        response = self.agent(query)

        return {
            "task": task_name,
            "new_columns": new_columns,
            "result": str(response)
        }

    def generate_migration_script(
        self,
        alter_statements: Dict,
        procedure_mod: Dict,
        task_mods: List[Dict],
        change_request_id: str = "CR-001"
    ) -> str:
        """Generate a complete migration script combining all changes.

        Args:
            alter_statements: Generated ALTER TABLE statements
            procedure_mod: Modified procedure result
            task_mods: List of modified task results
            change_request_id: Change request ID

        Returns:
            Complete migration script as string
        """
        script_parts = []

        # Header
        script_parts.append(f"""-- ============================================
-- MIGRATION SCRIPT: {change_request_id}
-- Generated by: DE Agent - Code Generator
-- ============================================
--
-- This script adds the following new columns to the claims pipeline:
-- - telematics_data (VARIANT)
-- - prior_claims_count (NUMBER)
-- - assigned_investigator_id (VARCHAR)
--
-- Execution Order:
-- 1. ALTER TABLE statements (add columns)
-- 2. Stored procedure update
-- 3. Task updates
--
-- ============================================

BEGIN TRANSACTION;

-- ============================================
-- SECTION 1: ALTER TABLE STATEMENTS
-- ============================================
""")

        # Add ALTER statements
        if 'result' in alter_statements:
            script_parts.append(alter_statements['result'])

        script_parts.append("""

-- ============================================
-- SECTION 2: STORED PROCEDURE UPDATE
-- ============================================
""")

        # Add procedure modification
        if 'result' in procedure_mod:
            script_parts.append(procedure_mod['result'])

        script_parts.append("""

-- ============================================
-- SECTION 3: TASK UPDATES
-- ============================================
""")

        # Add task modifications
        for task_mod in task_mods:
            if 'result' in task_mod:
                script_parts.append(f"\n-- Task: {task_mod.get('task', 'unknown')}\n")
                script_parts.append(task_mod['result'])

        # Footer
        script_parts.append("""

COMMIT;

-- ============================================
-- ROLLBACK INSTRUCTIONS
-- ============================================
-- If issues occur, run:
-- ROLLBACK;
--
-- To manually revert:
-- 1. Drop new columns from tables
-- 2. Restore original procedure from backup
-- 3. Restore original tasks from backup
-- ============================================
""")

        return '\n'.join(script_parts)

    def save_generated_files(self, output_dir: str, generated_code: Dict) -> Dict:
        """Save all generated code to files.

        Args:
            output_dir: Base directory for output
            generated_code: Dict with all generated code

        Returns:
            Dict with list of created files
        """
        output_path = Path(output_dir)

        # Create directory structure
        (output_path / "ddl").mkdir(parents=True, exist_ok=True)
        (output_path / "procedures").mkdir(parents=True, exist_ok=True)
        (output_path / "tasks").mkdir(parents=True, exist_ok=True)

        created_files = []

        # Save ALTER statements
        if 'alter_statements' in generated_code:
            alter_file = output_path / "ddl" / "alter_tables.sql"
            with open(alter_file, 'w') as f:
                f.write(generated_code['alter_statements'].get('result', ''))
            created_files.append(str(alter_file))

        # Save modified procedure
        if 'procedure' in generated_code:
            proc_file = output_path / "procedures" / "sp_process_claims_v2.sql"
            with open(proc_file, 'w') as f:
                f.write(generated_code['procedure'].get('result', ''))
            created_files.append(str(proc_file))

        # Save modified tasks
        if 'tasks' in generated_code:
            for task in generated_code['tasks']:
                task_name = task.get('task', 'unknown').lower().replace('.', '_')
                task_file = output_path / "tasks" / f"{task_name}_v2.sql"
                with open(task_file, 'w') as f:
                    f.write(task.get('result', ''))
                created_files.append(str(task_file))

        # Save full migration script
        if 'migration_script' in generated_code:
            migration_file = output_path / "migration_001_add_columns.sql"
            with open(migration_file, 'w') as f:
                f.write(generated_code['migration_script'])
            created_files.append(str(migration_file))

        # Create README
        readme_content = f"""# Generated Code

## Change Request
{generated_code.get('change_request_id', 'CR-001')}

## Files Generated

### DDL
- `ddl/alter_tables.sql` - ALTER TABLE statements for new columns

### Procedures
- `procedures/sp_process_claims_v2.sql` - Modified stored procedure

### Tasks
- `tasks/` - Modified task definitions

### Migration
- `migration_001_add_columns.sql` - Complete migration script

## New Columns Added
{chr(10).join('- ' + col['name'] for col in generated_code.get('new_columns', []))}

## Execution Order
1. Run ALTER TABLE statements first
2. Deploy modified procedure
3. Deploy modified tasks
4. Test with sample data

## Rollback
See rollback comments in migration script.
"""
        readme_file = output_path / "README.md"
        with open(readme_file, 'w') as f:
            f.write(readme_content)
        created_files.append(str(readme_file))

        return {
            "output_dir": str(output_path),
            "files_created": created_files,
            "file_count": len(created_files)
        }
