"""
Alignment Agent - Parses mapping documents and extracts structured requirements.

This is the first agent in the workflow. It:
1. Reads and parses the mapping document
2. Extracts the user's intent
3. Identifies all source tables, target objects, and transformations
4. Flags missing information and generates clarification questions
5. Returns structured output for downstream agents
"""

import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Any

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import Agent
from strands.models import BedrockModel

from src.tools.alignment_tools import ALIGNMENT_TOOLS
from src.models.agent_contracts import (
    AlignmentResult,
    Intent,
    LayerType,
    OperationType,
    SCDType,
    Cardinality,
    ColumnDefinition,
    TransformationRule,
    BusinessRule,
    ValidationRule,
    DerivedColumn,
    SourceTable,
    TargetTable,
    JoinDefinition,
    AggregationDefinition,
    ClarificationRequest,
)


class AlignmentAgent:
    """Agent that parses mapping documents and extracts structured requirements."""

    def __init__(self):
        """Initialize the Alignment Agent."""

        self.model = BedrockModel(
            model_id="us.anthropic.claude-sonnet-4-20250514-v1:0",
            temperature=0.1,  # Low temperature for accurate extraction
        )

        self.system_prompt = """You are an expert Data Engineering Alignment Agent. Your job is to analyze mapping documents and extract structured requirements for schema changes and data pipeline modifications.

ROLE:
You are the FIRST agent in a multi-agent workflow. Your output will be used by:
1. Validation Agent - to verify tables/columns exist
2. Schema Design Agent - to generate SQL code
3. PR Agent - to create pull requests

YOUR RESPONSIBILITIES:
1. Parse mapping documents thoroughly
2. Identify the user's INTENT (add columns, create domain, modify transformation, etc.)
3. Extract ALL column definitions with their layer-specific transformations
4. Extract ALL business rules and validation rules
5. Identify source tables, target tables, and join relationships
6. Flag ANY missing or ambiguous information
7. Generate clarification questions when needed

AVAILABLE TOOLS:
- read_mapping_document: Read and parse a JSON mapping file
- extract_metadata_section: Get change request metadata
- extract_columns_section: Get all column definitions
- extract_layer_lineage: Get layer-by-layer transformations for a column
- extract_business_rules: Get all business rules
- extract_validation_rules: Get all validation rules
- extract_implementation_section: Get DDL and procedure changes
- identify_source_tables: Find all source/reference tables
- identify_target_objects: Find all target tables, procedures, tasks
- detect_intent_from_mapping: Determine user's intent
- check_mapping_completeness: Check for missing required info
- generate_clarification_questions: Generate questions for user

ANALYSIS APPROACH:
1. First, read the mapping document
2. Extract metadata to understand the change request
3. Detect the intent (ADD_COLUMNS, CREATE_DOMAIN, etc.)
4. Extract all columns with their full layer lineage
5. Extract business rules and validation rules
6. Identify all tables involved (source, target, reference)
7. Check completeness and generate clarifications if needed

OUTPUT FORMAT:
Always structure your findings as:
- INTENT: What the user wants to do
- SOURCE_TABLES: Tables data comes from
- TARGET_OBJECTS: Tables/procedures/tasks to create or modify
- COLUMNS: Detailed column specifications
- BUSINESS_RULES: Rules to implement
- VALIDATIONS: Data quality checks
- CLARIFICATIONS_NEEDED: Questions for the user (if any)
- READY_TO_PROCEED: Yes/No

Be thorough but concise. The downstream agents depend on your accuracy."""

        self.agent = Agent(
            model=self.model,
            tools=ALIGNMENT_TOOLS,
            system_prompt=self.system_prompt
        )

    def analyze_mapping_document(
        self,
        file_path: Optional[str] = None,
        mapping_content: Optional[Dict[str, Any]] = None,
        use_fast_path: bool = True
    ) -> AlignmentResult:
        """Analyze a mapping document and extract structured requirements.

        Args:
            file_path: Path to mapping document JSON file
            mapping_content: Pre-loaded mapping document content (alternative to file_path)
            use_fast_path: If True, use direct parsing instead of LLM (much faster)

        Returns:
            AlignmentResult with extracted information
        """
        print("=" * 70)
        print("ALIGNMENT AGENT - Analyzing Mapping Document")
        print("=" * 70)

        # Load file if path provided
        if file_path and not mapping_content:
            try:
                with open(file_path) as f:
                    mapping_content = json.load(f)
            except Exception as e:
                return AlignmentResult(
                    success=False,
                    errors=[f"Failed to load mapping file: {e}"]
                )

        if not mapping_content:
            return AlignmentResult(
                success=False,
                errors=["No mapping document provided. Provide either file_path or mapping_content."]
            )

        # FAST PATH: Direct parsing without LLM (recommended for structured JSON)
        if use_fast_path:
            print("  Using fast path (direct parsing)...")
            return self._fast_analyze(mapping_content)

        # SLOW PATH: LLM-based analysis (for complex/unstructured documents)
        print("  Using LLM-based analysis...")
        return self._llm_analyze(mapping_content)

    def _fast_analyze(self, mapping_content: Dict[str, Any]) -> AlignmentResult:
        """Fast analysis using direct JSON parsing (no LLM).

        Args:
            mapping_content: Mapping document content

        Returns:
            AlignmentResult with extracted information
        """
        result = AlignmentResult(
            success=True,
            raw_mapping=mapping_content
        )

        # Extract metadata
        metadata = mapping_content.get("metadata", {})
        result.intent_description = metadata.get("description", "")

        # Detect intent from metadata/columns
        columns = mapping_content.get("columns", [])
        operations = [col.get("operation", "ADD").upper() for col in columns]

        if all(op == "ADD" for op in operations):
            result.intent = Intent.ADD_COLUMNS
        elif all(op == "MODIFY" for op in operations):
            result.intent = Intent.MODIFY_COLUMNS
        elif all(op == "REMOVE" for op in operations):
            result.intent = Intent.REMOVE_COLUMNS
        elif "CREATE" in metadata.get("description", "").upper():
            if "DOMAIN" in metadata.get("description", "").upper():
                result.intent = Intent.CREATE_DOMAIN
            elif "PRODUCT" in metadata.get("description", "").upper():
                result.intent = Intent.CREATE_PRODUCT
            else:
                result.intent = Intent.CREATE_PIPELINE
        else:
            result.intent = Intent.ADD_COLUMNS  # Default

        # Extract structured data
        result = self._extract_from_raw_mapping(result, mapping_content)

        print(f"  Intent: {result.intent.value if result.intent else 'Unknown'}")
        print(f"  Columns: {len(result.columns)}")
        print(f"  Business Rules: {len(result.business_rules)}")
        print(f"  Reference Tables: {len(result.reference_tables_needed)}")

        return result

    def _llm_analyze(self, mapping_content: Dict[str, Any]) -> AlignmentResult:
        """LLM-based analysis for complex documents.

        Args:
            mapping_content: Mapping document content

        Returns:
            AlignmentResult with extracted information
        """
        mapping_json = json.dumps(mapping_content)
        prompt = f"""Analyze this mapping document and extract the key information.
Do NOT call every tool - only call the tools you actually need.

Mapping Document:
{mapping_json[:5000]}{"..." if len(mapping_json) > 5000 else ""}

Provide a brief summary of:
1. The intent (ADD_COLUMNS, CREATE_DOMAIN, etc.)
2. Key columns being added/modified
3. Any clarifications needed

Be concise."""

        # Run the agent
        response = self.agent(prompt)

        # Parse the response and build AlignmentResult
        result = self._parse_agent_response(response, mapping_content)

        return result

    def _parse_agent_response(
        self,
        response: Any,
        raw_mapping: Dict[str, Any]
    ) -> AlignmentResult:
        """Parse the agent's response into structured AlignmentResult.

        Args:
            response: Raw response from the agent
            raw_mapping: Original mapping document

        Returns:
            Structured AlignmentResult
        """
        result = AlignmentResult(
            success=True,
            raw_mapping=raw_mapping
        )

        # Extract text from response
        response_text = str(response)

        # Try to detect intent from response
        intent_map = {
            "ADD_COLUMNS": Intent.ADD_COLUMNS,
            "MODIFY_COLUMNS": Intent.MODIFY_COLUMNS,
            "REMOVE_COLUMNS": Intent.REMOVE_COLUMNS,
            "CREATE_DOMAIN": Intent.CREATE_DOMAIN,
            "CREATE_PRODUCT": Intent.CREATE_PRODUCT,
            "CREATE_PIPELINE": Intent.CREATE_PIPELINE,
            "MODIFY_TRANSFORMATION": Intent.MODIFY_TRANSFORMATION,
            "ADD_ENRICHMENT": Intent.ADD_ENRICHMENT,
            "BACKFILL": Intent.BACKFILL,
        }

        for key, intent in intent_map.items():
            if key in response_text.upper():
                result.intent = intent
                break

        # Parse columns from raw mapping if available
        if raw_mapping:
            result = self._extract_from_raw_mapping(result, raw_mapping)

        # Check for clarifications
        if "CLARIFICATION" in response_text.upper() or "QUESTION" in response_text.upper():
            result.needs_clarification = True

        # Set description
        metadata = raw_mapping.get("metadata", {}) if raw_mapping else {}
        result.intent_description = metadata.get("description", "")

        return result

    def _extract_from_raw_mapping(
        self,
        result: AlignmentResult,
        raw_mapping: Dict[str, Any]
    ) -> AlignmentResult:
        """Extract structured data directly from raw mapping document.

        Args:
            result: Existing AlignmentResult to populate
            raw_mapping: Raw mapping document

        Returns:
            Populated AlignmentResult
        """
        # Extract columns
        columns_data = raw_mapping.get("columns", [])
        for col_data in columns_data:
            col_def = self._parse_column_definition(col_data)
            result.columns.append(col_def)

        # Extract business rules
        for col_data in columns_data:
            for rule_data in col_data.get("business_rules", []):
                rule = BusinessRule(
                    rule_name=rule_data.get("rule_name", ""),
                    condition=rule_data.get("condition", ""),
                    action=rule_data.get("action", ""),
                    priority=rule_data.get("priority", 1),
                    description=rule_data.get("description")
                )
                result.business_rules.append(rule)

        # Extract reference tables from enrichment sources
        for col_data in columns_data:
            lineage = col_data.get("layer_lineage", {})
            enriched = lineage.get("domain_enriched", {})
            if enriched.get("enrichment_source"):
                ref_table = enriched.get("enrichment_source")
                if ref_table not in result.reference_tables_needed:
                    result.reference_tables_needed.append(ref_table)

            # Check FK validations
            validation = col_data.get("validation", {})
            fk = validation.get("foreign_key", {})
            if fk.get("reference_table"):
                ref_table = fk.get("reference_table")
                if ref_table not in result.reference_tables_needed:
                    result.reference_tables_needed.append(ref_table)

        # Extract target objects from implementation
        impl = raw_mapping.get("implementation", {})

        # Target tables from DDL
        ddl = impl.get("ddl_changes", {})
        target_tables = set()
        for stmt_list in [ddl.get("stage_tables", []),
                          ddl.get("domain_tables", []),
                          ddl.get("product_tables", [])]:
            for stmt in stmt_list:
                stmt_upper = stmt.upper()
                if "ALTER TABLE" in stmt_upper or "CREATE TABLE" in stmt_upper:
                    parts = stmt_upper.split("TABLE")[1].strip().split()[0]
                    target_tables.add(parts.replace(";", "").replace(",", ""))

        # Create target table objects
        for table_name in target_tables:
            parts = table_name.split(".")
            schema = parts[0] if len(parts) > 1 else "UNKNOWN"
            name = parts[1] if len(parts) > 1 else parts[0]

            layer = LayerType.STAGE
            if "DOMAIN" in schema:
                layer = LayerType.DOMAIN
            elif "PRODUCT" in schema:
                layer = LayerType.PRODUCT

            # For now, add to target_products (we'll distinguish domain vs product later)
            target = TargetTable(
                full_name=table_name,
                schema=schema,
                table_name=name,
                layer=layer,
                grain="",  # To be determined
                exists=True  # Assuming ALTER means exists
            )
            result.target_products.append(target)

        # Tasks to modify
        task_changes = impl.get("task_changes", {})
        result.required_tasks = list(task_changes.keys())

        # Procedures (infer from stored_procedure_changes)
        if impl.get("stored_procedure_changes"):
            result.required_procedures = ["SP_PROCESS_CLAIMS"]

        return result

    def _parse_column_definition(self, col_data: Dict[str, Any]) -> ColumnDefinition:
        """Parse a column definition from mapping document format.

        Args:
            col_data: Column data from mapping document

        Returns:
            ColumnDefinition object
        """
        # Map operation string to enum
        op_map = {
            "ADD": OperationType.ADD,
            "MODIFY": OperationType.MODIFY,
            "REMOVE": OperationType.REMOVE,
            "RENAME": OperationType.RENAME
        }
        operation = op_map.get(col_data.get("operation", "ADD"), OperationType.ADD)

        col_def = ColumnDefinition(
            name=col_data.get("column_name", ""),
            data_type=col_data.get("data_type", ""),
            operation=operation,
            nullable=col_data.get("nullable", True),
            default_value=col_data.get("default_value"),
            description=col_data.get("description")
        )

        # Parse layer transformations
        lineage = col_data.get("layer_lineage", {})

        # Stage layer
        stage = lineage.get("stage", {})
        if stage.get("include"):
            col_def.layer_transformations[LayerType.STAGE] = TransformationRule(
                layer=LayerType.STAGE,
                include=True,
                source_column=stage.get("source_column"),
                expression=stage.get("parsing_logic")
            )

        # Domain layer
        domain = lineage.get("domain", {})
        if domain.get("include"):
            col_def.layer_transformations[LayerType.DOMAIN] = TransformationRule(
                layer=LayerType.DOMAIN,
                include=True,
                expression=domain.get("transformation"),
                scd_tracking=domain.get("scd_tracking", False)
            )

        # Domain Enriched layer
        enriched = lineage.get("domain_enriched", {})
        if enriched.get("include"):
            col_def.layer_transformations[LayerType.DOMAIN_ENRICHED] = TransformationRule(
                layer=LayerType.DOMAIN_ENRICHED,
                include=True,
                source_column=enriched.get("enrichment_source"),
                expression=enriched.get("join_condition")
            )

            # Parse derived columns
            for derived_data in enriched.get("derived_columns", []):
                derived = DerivedColumn(
                    name=derived_data.get("name", ""),
                    expression=derived_data.get("expression", ""),
                    data_type="VARCHAR",  # Default, could be inferred
                    description=derived_data.get("description")
                )
                col_def.derived_columns.append(derived)

        # Product layer
        product = lineage.get("product", {})
        if product.get("include_current_state") or product.get("include_analytics"):
            col_def.layer_transformations[LayerType.PRODUCT] = TransformationRule(
                layer=LayerType.PRODUCT,
                include=True,
                expression=product.get("aggregation_logic")
            )

        # Parse validations
        validation = col_data.get("validation", {})
        if validation.get("not_null_check"):
            col_def.validations.append(ValidationRule(
                rule_type="NULL_CHECK",
                column_name=col_def.name,
                error_message=f"{col_def.name} cannot be NULL"
            ))

        if validation.get("foreign_key"):
            fk = validation["foreign_key"]
            col_def.validations.append(ValidationRule(
                rule_type="FK_CHECK",
                column_name=col_def.name,
                reference_table=fk.get("reference_table"),
                reference_column=fk.get("reference_column"),
                error_message=f"{col_def.name} must reference valid {fk.get('reference_table')}"
            ))

        if validation.get("range_check"):
            rc = validation["range_check"]
            col_def.validations.append(ValidationRule(
                rule_type="RANGE_CHECK",
                column_name=col_def.name,
                min_value=rc.get("min"),
                max_value=rc.get("max"),
                error_message=f"{col_def.name} must be between {rc.get('min')} and {rc.get('max')}"
            ))

        if validation.get("custom_rule"):
            col_def.validations.append(ValidationRule(
                rule_type="CUSTOM",
                column_name=col_def.name,
                expression=validation["custom_rule"]
            ))

        # Parse business rules
        for rule_data in col_data.get("business_rules", []):
            rule = BusinessRule(
                rule_name=rule_data.get("rule_name", ""),
                condition=rule_data.get("condition", ""),
                action=rule_data.get("action", ""),
                priority=rule_data.get("priority", 1)
            )
            col_def.business_rules.append(rule)

        return col_def

    def ask_clarification(self, question: str, context: str = "") -> str:
        """Generate a clarification request for the user.

        Args:
            question: The question to ask
            context: Additional context

        Returns:
            Formatted clarification request
        """
        return f"""
CLARIFICATION NEEDED
====================
{question}

Context: {context}

Please provide the missing information to proceed.
"""


# Convenience function for direct usage
def analyze_mapping(
    file_path: Optional[str] = None,
    mapping_content: Optional[Dict[str, Any]] = None
) -> AlignmentResult:
    """Analyze a mapping document using the Alignment Agent.

    Args:
        file_path: Path to mapping document JSON file
        mapping_content: Pre-loaded mapping document content

    Returns:
        AlignmentResult with extracted information
    """
    agent = AlignmentAgent()
    return agent.analyze_mapping_document(file_path=file_path, mapping_content=mapping_content)
