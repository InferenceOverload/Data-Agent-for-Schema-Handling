"""Analysis Agent that determines impact of schema changes on SQL code."""

import json
import sys
from pathlib import Path
from typing import List, Dict

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import Agent
from strands.models import BedrockModel
from src.tools.analysis_tools import ANALYSIS_TOOLS
from src.tools.snowflake_tools import (
    get_object_ddl,
    get_full_procedure_ddl,
    discover_all_tasks,
)


class AnalysisAgent:
    """Agent that analyzes SQL code to determine where changes are needed."""

    def __init__(self):
        """Initialize the Analysis Agent with tools."""

        self.model = BedrockModel(
            model_id="us.anthropic.claude-sonnet-4-20250514-v1:0",
            temperature=0.2,  # Lower for precise analysis
        )

        self.system_prompt = """You are an expert SQL code analyzer specializing in impact analysis for schema changes.

Your job is to analyze stored procedures and tasks to determine exactly where new columns need to be added.

AVAILABLE TOOLS:
- get_full_procedure_ddl: Get DDL for a stored procedure
- get_object_ddl: Get DDL for tasks, tables, etc.
- discover_all_tasks: Get all tasks with their SQL
- extract_table_references_from_sql: Find which tables are referenced
- extract_columns_from_select_clause: Get columns from SELECT statements
- find_pattern_in_sql: Search for specific patterns (INSERT, MERGE, column names)
- get_sql_line_range: Extract specific line ranges with line numbers
- analyze_insert_statements: Find all INSERT statements with locations
- analyze_merge_statements: Find all MERGE statements with locations
- count_sql_lines: Get total line count
- find_variable_declarations: Find variable declarations
- find_code_sections: Find major code sections marked by comments
- find_case_statements: Find CASE statements (often used for derived columns)
- analyze_column_list_after_insert: Find column list following INSERT statement

ANALYSIS APPROACH:
1. First, get the DDL for the object being analyzed
2. Count total lines to understand scope
3. Find all INSERT and MERGE statements (column lists need updating)
4. Find variable declarations (new variables might be needed)
5. Find code sections (understand structure)
6. Find CASE statements (derived columns might need new cases)
7. Search for validation patterns
8. Identify exact line numbers for each change location

When analyzing impact:
- Be SPECIFIC: provide exact line numbers
- Be THOROUGH: don't miss any location where changes are needed
- Be CLEAR: explain WHY each change is needed
- Consider RISKS: identify potential issues

OUTPUT FORMAT:
Provide a structured analysis with:

## Summary
- Object name and type
- Total lines
- Complexity assessment (low/medium/high)

## Changes Required

### Change 1: [Description]
- **Location**: Line X or Lines X-Y
- **Type**: INSERT column list | derived calculation | validation | business rule
- **What to change**: Specific description
- **Why needed**: Explanation
- **Risk level**: low/medium/high
- **Suggested code**: Example if applicable

[Repeat for each change...]

## Implementation Order
1. First do X
2. Then do Y
...

## Risks and Considerations
- Risk 1
- Risk 2
"""

        # Combine analysis tools with key snowflake tools
        all_tools = ANALYSIS_TOOLS + [get_full_procedure_ddl, get_object_ddl, discover_all_tasks]

        self.agent = Agent(
            model=self.model,
            tools=all_tools,
            system_prompt=self.system_prompt
        )

    def analyze_procedure_impact(self, procedure_name: str, new_columns: List[Dict]) -> dict:
        """Analyze impact of adding new columns to a stored procedure.

        Args:
            procedure_name: Name of procedure (e.g., 'SP_PROCESS_CLAIMS')
            new_columns: List of dicts with column info [{name, type, description, transformation}]

        Returns:
            Impact analysis results
        """
        column_summary = "\n".join([
            f"- {col['name']} ({col.get('type', 'UNKNOWN')}): {col.get('description', 'No description')}. Transformation: {col.get('transformation', 'pass through')}"
            for col in new_columns
        ])

        query = f"""Analyze the stored procedure {procedure_name} to determine the exact impact of adding these new columns:

NEW COLUMNS TO ADD:
{column_summary}

ANALYSIS STEPS:
1. First, get the DDL for {procedure_name} using get_full_procedure_ddl
2. Count total lines to understand scope
3. Find all INSERT statements - each needs the new columns added to its column list
4. Find all MERGE statements - each needs the new columns in WHEN MATCHED and WHEN NOT MATCHED clauses
5. Find variable declarations section - new variables might be needed for transformations
6. Find code sections to understand the procedure structure
7. Find CASE statements - derived columns might need new calculation logic
8. Search for validation patterns (WHERE, IF, ERROR) - new validations might be needed
9. Search for existing column references to understand the pattern

For EACH location where changes are needed:
- Provide the EXACT line number(s)
- Show the current code at that location using get_sql_line_range
- Explain what change is needed
- Assess the risk level
- Provide suggested implementation

Return a comprehensive analysis with specific line numbers and actionable recommendations."""

        print("=" * 70)
        print(f"ANALYSIS AGENT - Procedure Impact Analysis")
        print("=" * 70)
        print(f"\nProcedure: {procedure_name}")
        print(f"New columns: {len(new_columns)}")
        for col in new_columns:
            print(f"  - {col['name']} ({col.get('type', '?')})")
        print("\n" + "-" * 70)

        response = self.agent(query)

        return {
            "procedure": procedure_name,
            "new_columns": new_columns,
            "analysis": str(response),
            "raw_response": response
        }

    def analyze_task_impact(self, task_name: str, new_columns: List[Dict]) -> dict:
        """Analyze impact of adding new columns to a task.

        Args:
            task_name: Name of task (e.g., 'TASK_ENRICH_CLAIMS')
            new_columns: List of column info dicts

        Returns:
            Impact analysis results
        """
        column_summary = "\n".join([
            f"- {col['name']}: {col.get('transformation', 'pass through')}"
            for col in new_columns
        ])

        query = f"""Analyze the task {task_name} to determine the exact impact of adding these columns:

NEW COLUMNS:
{column_summary}

ANALYSIS STEPS:
1. Get the DDL for task {task_name} using get_object_ddl with object_type="TASK"
2. Find the SELECT clause - new columns need to be added
3. Find any JOIN clauses - new joins might be needed for reference lookups
4. Find CASE statements - derived columns might need new calculation logic
5. Find the target table (MERGE INTO or INSERT INTO) - column lists need updating
6. Identify the complete SQL structure

For EACH location where changes are needed:
- Provide the EXACT line number(s)
- Show the current code
- Explain what change is needed
- Assess complexity

Return detailed analysis with line numbers."""

        print("=" * 70)
        print(f"ANALYSIS AGENT - Task Impact Analysis")
        print("=" * 70)
        print(f"\nTask: {task_name}")
        print(f"New columns: {len(new_columns)}")
        print("\n" + "-" * 70)

        response = self.agent(query)

        return {
            "task": task_name,
            "new_columns": new_columns,
            "analysis": str(response),
            "raw_response": response
        }

    def analyze_full_pipeline_impact(self, new_columns: List[Dict]) -> dict:
        """Analyze impact across the entire pipeline for new columns.

        Args:
            new_columns: List of column specifications

        Returns:
            Comprehensive impact analysis across all objects
        """
        column_summary = "\n".join([
            f"- {col['name']} ({col.get('type', 'UNKNOWN')}): {col.get('description', '')}"
            for col in new_columns
        ])

        query = f"""Perform comprehensive impact analysis for adding these new columns to the entire pipeline:

NEW COLUMNS:
{column_summary}

ANALYSIS STEPS:
1. First, discover all tasks in the pipeline using discover_all_tasks
2. Get DDL for the main stored procedure (SP_PROCESS_CLAIMS) using get_full_procedure_ddl
3. For each task, analyze where columns need to be added
4. For the procedure, analyze INSERT, MERGE, validations, and calculations
5. Determine the order of changes (what depends on what)

PROVIDE:
1. List of ALL objects that need modification
2. For each object:
   - Line numbers where changes are needed
   - Type of change (column list, calculation, validation, etc.)
   - Complexity (number of lines affected)
   - Risk level
3. Recommended implementation order
4. Overall effort estimate (number of total changes)
5. Key risks and considerations

Return comprehensive analysis suitable for planning the implementation."""

        print("=" * 70)
        print("ANALYSIS AGENT - Full Pipeline Impact Analysis")
        print("=" * 70)
        print(f"\nNew columns: {len(new_columns)}")
        print("\n" + "-" * 70)

        response = self.agent(query)

        return {
            "new_columns": new_columns,
            "analysis": str(response),
            "raw_response": response
        }
