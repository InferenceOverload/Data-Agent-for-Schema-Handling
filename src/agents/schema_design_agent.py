"""
Schema Design Agent - Comprehensive SQL generation for all data engineering scenarios.

This agent replaces the limited CodeGeneratorAgent with full capabilities:
- ADD_COLUMNS: Add new columns to existing pipeline
- CREATE_DOMAIN: Create new domain table from stage tables
- CREATE_PRODUCT: Create product layer aggregations
- CREATE_PIPELINE: Full end-to-end pipeline creation
- MODIFY_TRANSFORMATION: Change business logic
- And more...

The agent uses discovery to understand existing structure before generating code.
"""

import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import Agent
from strands.models import BedrockModel

# Import tools
from src.tools.schema_design_tools import SCHEMA_DESIGN_TOOLS
from src.tools.code_generation_tools import CODE_GENERATION_TOOLS
from src.tools.snowflake_tools import (
    get_full_procedure_ddl,
    get_object_ddl,
    discover_all_tables,
    discover_all_tasks,
    describe_table_structure,
    get_table_lineage,
    query_snowflake_metadata
)
from src.tools.analysis_tools import (
    find_pattern_in_sql,
    get_sql_line_range,
    analyze_insert_statements,
    count_sql_lines
)

# Import models
from src.models.agent_contracts import (
    AlignmentResult, SchemaDesignResult, GeneratedFile,
    Intent, LayerType, ColumnDefinition, SourceTable
)


class SchemaDesignAgent:
    """
    Agent that designs and generates all SQL artifacts for data pipeline changes.

    This is the main code generation agent that handles all scenarios from
    simple column additions to full greenfield pipeline creation.
    """

    def __init__(self, output_dir: str = "generated_sql"):
        """Initialize the Schema Design Agent.

        Args:
            output_dir: Base directory for generated SQL files
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Configure model with low temperature for precise code generation
        self.model = BedrockModel(
            model_id="us.anthropic.claude-sonnet-4-20250514-v1:0",
            temperature=0.1,
        )

        self.system_prompt = """You are an expert Data Engineering SQL architect specializing in Snowflake data pipelines.

Your job is to design and generate production-ready SQL code for all types of pipeline changes:
- Adding columns to existing pipelines
- Creating new domain tables from stage data
- Creating product layer aggregations
- Full pipeline creation (stage -> domain -> product)
- Modifying transformations and business logic

## AVAILABLE TOOLS

### Discovery Tools (understand existing structure)
- discover_all_tables: Find all tables in schemas
- describe_table_structure: Get column details for a table
- get_table_lineage: Find downstream dependencies
- get_full_procedure_ddl: Get current procedure code
- get_object_ddl: Get DDL for tables, tasks, etc.
- discover_all_tasks: Find all tasks
- query_snowflake_metadata: Run metadata queries

### Schema Design Tools (generate new code)
- generate_create_table_ddl: Create new tables
- generate_scd_type2_table: Create SCD Type 2 tables with history tracking
- generate_alter_table_add_columns: Add columns to existing tables
- generate_domain_load_procedure: Create procedure for STAGE->DOMAIN
- generate_product_aggregation_procedure: Create procedure for DOMAIN->PRODUCT
- generate_task_ddl: Create individual tasks
- generate_task_chain: Create chain of dependent tasks
- generate_stream_ddl: Create streams for CDC
- generate_multi_source_domain: Create domain from multiple source tables
- generate_rollback_script: Create rollback script

### Code Editing Tools (modify existing code)
- find_pattern_in_sql: Find patterns in SQL
- insert_code_at_line_number: Insert code at specific line
- replace_code_block: Replace code range
- insert_columns_into_list: Add columns to existing lists

## DESIGN PRINCIPLES

1. **Discover First**: Before generating code, understand the existing structure
2. **SCD Type 2 by Default**: Use SCD Type 2 for domain tables unless specified otherwise
3. **Idempotent Code**: All procedures should be re-runnable safely
4. **Documentation**: Add clear comments explaining each section
5. **Rollback Ready**: Always generate corresponding rollback scripts
6. **Match Existing Style**: When modifying, match the existing code style

## CODE QUALITY STANDARDS

- Use COALESCE for NULL handling
- Use TRY_CAST for type conversions that might fail
- Add batch_id filtering for incremental processing
- Include error handling in procedures
- Use meaningful variable names
- Add comments for complex logic

## OUTPUT FORMAT

For each request, generate:
1. DDL statements (CREATE TABLE, ALTER TABLE)
2. Stored procedures (CREATE PROCEDURE)
3. Tasks (CREATE TASK with dependencies)
4. Streams (CREATE STREAM if needed)
5. Rollback script
6. Deployment order

Return the SQL in clearly labeled sections with headers.
"""

        # Combine all needed tools
        all_tools = (
            SCHEMA_DESIGN_TOOLS +
            CODE_GENERATION_TOOLS +
            [
                get_full_procedure_ddl,
                get_object_ddl,
                discover_all_tables,
                discover_all_tasks,
                describe_table_structure,
                get_table_lineage,
                query_snowflake_metadata,
                find_pattern_in_sql,
                get_sql_line_range,
                analyze_insert_statements,
                count_sql_lines
            ]
        )

        self.agent = Agent(
            model=self.model,
            tools=all_tools,
            system_prompt=self.system_prompt
        )

    def design_schema(
        self,
        alignment_result: AlignmentResult,
        change_request_id: str = ""
    ) -> SchemaDesignResult:
        """
        Main entry point - design schema based on alignment result.

        Args:
            alignment_result: Output from Alignment Agent with all requirements
            change_request_id: CR ID for documentation

        Returns:
            SchemaDesignResult with all generated files
        """
        intent = alignment_result.intent

        print("=" * 70)
        print("SCHEMA DESIGN AGENT")
        print("=" * 70)
        print(f"Intent: {intent.value if intent else 'unknown'}")
        print(f"Change Request: {change_request_id}")
        print("-" * 70)

        # Route to appropriate handler based on intent
        if intent == Intent.ADD_COLUMNS:
            return self._handle_add_columns(alignment_result, change_request_id)
        elif intent == Intent.CREATE_DOMAIN:
            return self._handle_create_domain(alignment_result, change_request_id)
        elif intent == Intent.CREATE_PRODUCT:
            return self._handle_create_product(alignment_result, change_request_id)
        elif intent == Intent.CREATE_PIPELINE:
            return self._handle_create_pipeline(alignment_result, change_request_id)
        elif intent == Intent.MODIFY_TRANSFORMATION:
            return self._handle_modify_transformation(alignment_result, change_request_id)
        else:
            # Let the agent figure it out
            return self._handle_generic(alignment_result, change_request_id)

    def _handle_add_columns(
        self,
        alignment: AlignmentResult,
        cr_id: str
    ) -> SchemaDesignResult:
        """Handle ADD_COLUMNS intent - add new columns to existing pipeline."""

        columns_desc = "\n".join([
            f"- {col.name} ({col.data_type}): {col.description or 'No description'}"
            for col in alignment.columns
        ])

        # Build list of target tables from source tables
        target_tables = []
        if alignment.target_domain:
            target_tables.append(alignment.target_domain.full_name)
        for st in alignment.source_tables:
            target_tables.append(st.full_name)

        query = f"""Add new columns to an existing data pipeline.

CHANGE REQUEST: {cr_id}

NEW COLUMNS TO ADD:
{columns_desc}

TARGET TABLES: {', '.join(target_tables) if target_tables else 'Discover from pipeline'}

EXISTING PROCEDURES TO MODIFY: {', '.join(alignment.required_procedures) if alignment.required_procedures else 'Discover from pipeline'}

TASKS TO MODIFY: {', '.join(alignment.required_tasks) if alignment.required_tasks else 'Discover from pipeline'}

STEPS:
1. First, discover the existing pipeline structure to understand what needs to change
2. Generate ALTER TABLE statements for each target table
3. Get the current procedure DDL and modify it to handle new columns:
   - Add to variable declarations if needed
   - Add to SELECT column lists
   - Add to INSERT column lists
   - Add any transformations specified
4. Modify any affected tasks
5. Generate a rollback script

Generate all SQL with clear section headers."""

        response = self.agent(query)
        return self._parse_agent_response(response, cr_id, "add_columns")

    def _handle_create_domain(
        self,
        alignment: AlignmentResult,
        cr_id: str
    ) -> SchemaDesignResult:
        """Handle CREATE_DOMAIN intent - create new domain from stage tables."""

        # Build source tables description
        sources_desc = "\n".join([
            f"- {st.full_name} (role: {st.role}, join on: {st.join_key or 'N/A'})"
            for st in alignment.source_tables
        ])

        # Build columns description
        columns_desc = "\n".join([
            f"- {col.name} ({col.data_type}): {col.description or ''}"
            for col in alignment.columns
        ])

        # Determine target domain
        domain_name = alignment.target_domain.full_name if alignment.target_domain else "DOMAIN.NEW_DOMAIN"
        business_key = alignment.target_domain.grain if alignment.target_domain else "ID"
        scd_type = alignment.target_domain.scd_type.value if alignment.target_domain else "type_2"

        query = f"""Create a new DOMAIN table from multiple STAGE source tables.

CHANGE REQUEST: {cr_id}

TARGET DOMAIN: {domain_name}
BUSINESS KEY: {business_key}
SCD TYPE: {scd_type}

SOURCE TABLES ({len(alignment.source_tables)} tables):
{sources_desc}

COLUMNS TO INCLUDE:
{columns_desc}

REQUIRED OUTPUTS:
1. CREATE TABLE DDL for the domain table (with SCD Type 2 columns if applicable)
2. CREATE PROCEDURE for loading data from stage to domain
   - Handle JOINs between all source tables
   - Apply any transformations
   - Implement SCD Type 2 logic if needed
3. CREATE STREAM on the new domain table for downstream CDC
4. CREATE TASK to run the load procedure
5. Rollback script

Use generate_multi_source_domain if appropriate, or build each component separately.
"""

        response = self.agent(query)
        return self._parse_agent_response(response, cr_id, "create_domain")

    def _handle_create_product(
        self,
        alignment: AlignmentResult,
        cr_id: str
    ) -> SchemaDesignResult:
        """Handle CREATE_PRODUCT intent - create product layer aggregations."""

        # Source domain
        source_domain = alignment.target_domain.full_name if alignment.target_domain else "DOMAIN.CLAIMS"

        # Target products
        products_desc = "\n".join([
            f"- {pt.full_name} (grain: {pt.grain})"
            for pt in alignment.target_products
        ]) if alignment.target_products else "- PRODUCT.CLAIMS_SUMMARY"

        # Aggregations
        aggs_desc = "\n".join([
            f"- {agg.target_column} = {agg.function}({agg.source_column})"
            for agg in alignment.aggregations
        ]) if alignment.aggregations else "- Determine aggregations from requirements"

        query = f"""Create PRODUCT layer tables with aggregations.

CHANGE REQUEST: {cr_id}

SOURCE DOMAIN: {source_domain}

TARGET PRODUCT TABLES:
{products_desc}

AGGREGATIONS:
{aggs_desc}

REQUIRED OUTPUTS:
1. CREATE TABLE DDL for each product table
2. CREATE PROCEDURE for each product table with:
   - GROUP BY logic
   - Aggregation functions
   - MERGE INTO for incremental updates
3. CREATE TASK for each procedure
4. Rollback script

Use generate_product_aggregation_procedure for the stored procedures.
"""

        response = self.agent(query)
        return self._parse_agent_response(response, cr_id, "create_product")

    def _handle_create_pipeline(
        self,
        alignment: AlignmentResult,
        cr_id: str
    ) -> SchemaDesignResult:
        """Handle CREATE_PIPELINE intent - full end-to-end pipeline."""

        sources_desc = "\n".join([
            f"- {st.full_name}"
            for st in alignment.source_tables
        ])

        columns_desc = "\n".join([
            f"- {col.name} ({col.data_type})"
            for col in alignment.columns[:10]  # First 10 columns
        ])
        if len(alignment.columns) > 10:
            columns_desc += f"\n... and {len(alignment.columns) - 10} more columns"

        domain_name = alignment.target_domain.full_name if alignment.target_domain else "DOMAIN.NEW_ENTITY"

        products = alignment.target_products if alignment.target_products else []

        query = f"""Create a complete data pipeline from STAGE through DOMAIN to PRODUCT layers.

CHANGE REQUEST: {cr_id}

=== STAGE LAYER ===
Source Tables:
{sources_desc}

=== DOMAIN LAYER ===
Target: {domain_name}
Columns:
{columns_desc}
SCD Type: {alignment.target_domain.scd_type.value if alignment.target_domain else 'type_2'}

=== PRODUCT LAYER ===
Target Products: {', '.join([p.full_name for p in products]) if products else 'None specified'}

=== REQUIRED OUTPUTS ===
1. DOMAIN table DDL
2. Domain load procedure
3. Stream on domain table
4. Task for domain load

If products specified:
5. PRODUCT table(s) DDL
6. Product aggregation procedure(s)
7. Task(s) for product load (chained after domain task)

8. Complete task chain with proper dependencies
9. Rollback script for all objects

Generate the complete pipeline using the schema design tools.
"""

        response = self.agent(query)
        return self._parse_agent_response(response, cr_id, "create_pipeline")

    def _handle_modify_transformation(
        self,
        alignment: AlignmentResult,
        cr_id: str
    ) -> SchemaDesignResult:
        """Handle MODIFY_TRANSFORMATION intent - change business logic."""

        query = f"""Modify existing transformation logic in the data pipeline.

CHANGE REQUEST: {cr_id}

PROCEDURES TO MODIFY: {', '.join(alignment.required_procedures)}

BUSINESS RULES TO APPLY:
{json.dumps([{
    'rule': rule.rule_name,
    'condition': rule.condition,
    'action': rule.action
} for rule in alignment.business_rules], indent=2)}

STEPS:
1. Get current procedure DDL
2. Find the locations that need modification
3. Apply the new business rules
4. Ensure existing logic is preserved
5. Generate modified procedure

Return the modified procedure SQL.
"""

        response = self.agent(query)
        return self._parse_agent_response(response, cr_id, "modify_transformation")

    def _handle_generic(
        self,
        alignment: AlignmentResult,
        cr_id: str
    ) -> SchemaDesignResult:
        """Handle generic/unknown intent - let agent figure it out."""

        # Serialize alignment to JSON for the agent
        alignment_summary = {
            "intent": alignment.intent.value if alignment.intent else "unknown",
            "source_tables": [st.full_name for st in alignment.source_tables],
            "target_domain": alignment.target_domain.full_name if alignment.target_domain else None,
            "columns_count": len(alignment.columns),
            "procedures": alignment.required_procedures,
            "tasks": alignment.required_tasks,
        }

        query = f"""Design and generate SQL for the following data engineering requirement.

CHANGE REQUEST: {cr_id}

ALIGNMENT SUMMARY:
{json.dumps(alignment_summary, indent=2)}

Analyze the requirements and generate appropriate SQL artifacts:
1. First discover existing structure if modifying
2. Generate all necessary DDL
3. Generate stored procedures
4. Generate tasks
5. Generate rollback script

Use appropriate tools based on what needs to be created/modified.
"""

        response = self.agent(query)
        return self._parse_agent_response(response, cr_id, "generic")

    def _parse_agent_response(
        self,
        response: Any,
        cr_id: str,
        design_type: str
    ) -> SchemaDesignResult:
        """Parse agent response and create SchemaDesignResult."""

        response_text = str(response)

        # Create output directory for this design
        design_dir = self.output_dir / cr_id.replace("-", "_") if cr_id else self.output_dir / "default"
        design_dir.mkdir(parents=True, exist_ok=True)

        # Parse SQL sections from response
        files = self._extract_sql_files(response_text, design_dir)

        # Determine what was created/modified
        result = SchemaDesignResult(
            success=True,
            files=files,
            total_lines_of_code=sum(f.line_count for f in files),
            rollback_available=any("rollback" in f.filename.lower() for f in files),
            deployment_order=[f.filename for f in files if f.file_type != "rollback"]
        )

        # Categorize files
        for f in files:
            if "alter" in f.filename.lower():
                result.tables_modified.append(f.filename)
            elif "create_table" in f.filename.lower() or "domain" in f.filename.lower():
                if "procedure" not in f.filename.lower():
                    result.tables_created.append(f.filename)
            elif "procedure" in f.filename.lower() or "sp_" in f.filename.lower():
                if any(x in f.filename.lower() for x in ["create", "new"]):
                    result.procedures_created.append(f.filename)
                else:
                    result.procedures_modified.append(f.filename)
            elif "task" in f.filename.lower():
                result.tasks_created.append(f.filename)
            elif "stream" in f.filename.lower():
                result.streams_created.append(f.filename)

        result.total_ddl_statements = len(result.tables_created) + len(result.tables_modified)

        print(f"\n  Generated {len(files)} SQL files")
        print(f"  Total lines of code: {result.total_lines_of_code}")

        return result

    def _extract_sql_files(
        self,
        response_text: str,
        output_dir: Path
    ) -> List[GeneratedFile]:
        """Extract SQL from response and save to files."""

        files = []
        current_content = []
        current_filename = None
        current_type = None

        # Create subdirectories
        (output_dir / "ddl").mkdir(exist_ok=True)
        (output_dir / "procedures").mkdir(exist_ok=True)
        (output_dir / "tasks").mkdir(exist_ok=True)
        (output_dir / "streams").mkdir(exist_ok=True)

        # Simple parsing - look for SQL blocks
        lines = response_text.split('\n')

        for line in lines:
            # Detect section headers
            if '===' in line.upper() or 'CREATE TABLE' in line.upper() or 'ALTER TABLE' in line.upper():
                # Save previous section
                if current_content and current_filename:
                    content = '\n'.join(current_content)
                    filepath = output_dir / current_type / current_filename
                    filepath.write_text(content)
                    files.append(GeneratedFile(
                        filename=current_filename,
                        filepath=str(filepath),
                        content=content,
                        file_type=current_type,
                        description=f"Generated {current_type}",
                        line_count=len(current_content)
                    ))
                    current_content = []

                # Determine new section
                lower_line = line.lower()
                if 'create table' in lower_line or 'alter table' in lower_line:
                    current_type = "ddl"
                    # Extract table name
                    words = line.split()
                    for i, w in enumerate(words):
                        if w.upper() in ('TABLE', 'ALTER'):
                            if i + 1 < len(words):
                                name = words[i + 1].replace('.', '_').lower()
                                current_filename = f"{name}.sql"
                                break
                    if not current_filename:
                        current_filename = "table_ddl.sql"
                elif 'procedure' in lower_line:
                    current_type = "procedures"
                    current_filename = "procedure.sql"
                elif 'task' in lower_line:
                    current_type = "tasks"
                    current_filename = "task.sql"
                elif 'stream' in lower_line:
                    current_type = "streams"
                    current_filename = "stream.sql"
                elif 'rollback' in lower_line:
                    current_type = "ddl"
                    current_filename = "rollback.sql"

            if current_filename:
                current_content.append(line)

        # Save last section
        if current_content and current_filename:
            content = '\n'.join(current_content)
            filepath = output_dir / current_type / current_filename
            filepath.parent.mkdir(exist_ok=True)
            filepath.write_text(content)
            files.append(GeneratedFile(
                filename=current_filename,
                filepath=str(filepath),
                content=content,
                file_type=current_type,
                description=f"Generated {current_type}",
                line_count=len(current_content)
            ))

        # If no structured output, save entire response as migration script
        if not files:
            migration_file = output_dir / "migration.sql"
            migration_file.write_text(response_text)
            files.append(GeneratedFile(
                filename="migration.sql",
                filepath=str(migration_file),
                content=response_text,
                file_type="migration",
                description="Complete migration script",
                line_count=len(lines)
            ))

        return files

    def modify_existing_procedure(
        self,
        procedure_name: str,
        modifications: Dict[str, Any],
        cr_id: str = ""
    ) -> SchemaDesignResult:
        """
        Modify an existing procedure with specific changes.

        Args:
            procedure_name: Name of procedure to modify
            modifications: Dict with: add_columns, modify_logic, add_validations
            cr_id: Change request ID

        Returns:
            SchemaDesignResult with modified procedure
        """
        mods_json = json.dumps(modifications, indent=2)

        query = f"""Modify the stored procedure {procedure_name}.

CHANGE REQUEST: {cr_id}

REQUESTED MODIFICATIONS:
{mods_json}

STEPS:
1. Get the current procedure DDL using get_full_procedure_ddl
2. Analyze the procedure structure
3. Apply each modification:
   - For new columns: add to variable declarations, SELECT lists, INSERT lists
   - For logic changes: find and modify the relevant sections
   - For validations: add to validation section
4. Preserve all existing functionality
5. Add comments documenting changes
6. Generate the modified procedure

Return the complete modified procedure SQL.
"""

        response = self.agent(query)
        return self._parse_agent_response(response, cr_id, "modify_procedure")

    def generate_backfill_script(
        self,
        target_table: str,
        new_columns: List[Dict],
        source_logic: str,
        cr_id: str = ""
    ) -> SchemaDesignResult:
        """
        Generate a backfill script for new columns.

        Args:
            target_table: Table to backfill
            new_columns: New columns to populate
            source_logic: SQL logic to derive values
            cr_id: Change request ID

        Returns:
            SchemaDesignResult with backfill script
        """
        columns_json = json.dumps(new_columns, indent=2)

        query = f"""Generate a backfill script for new columns.

CHANGE REQUEST: {cr_id}

TARGET TABLE: {target_table}

NEW COLUMNS:
{columns_json}

SOURCE LOGIC:
{source_logic}

Generate an UPDATE statement or script to backfill the new columns for existing records.
Include:
1. Batching logic for large tables
2. Progress logging
3. Transaction handling
4. Rollback capability
"""

        response = self.agent(query)
        return self._parse_agent_response(response, cr_id, "backfill")
