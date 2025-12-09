"""
Agent Communication Contracts - Structured formats for agent-to-agent communication.

This module defines the data models that agents use to pass information to each other.
All agents agree on these formats for consistent communication.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Dict, Optional, Any
from datetime import datetime


# =============================================================================
# ENUMS
# =============================================================================

class Intent(Enum):
    """What the user intends to do."""
    ADD_COLUMNS = "add_columns"                    # Add new columns to existing pipeline
    MODIFY_COLUMNS = "modify_columns"              # Modify existing column transformations
    REMOVE_COLUMNS = "remove_columns"              # Remove/deprecate columns
    CREATE_DOMAIN = "create_domain"                # Create new domain from stage tables
    CREATE_PRODUCT = "create_product"              # Create new product table
    CREATE_PIPELINE = "create_pipeline"            # Create full pipeline (domain + product)
    MODIFY_TRANSFORMATION = "modify_transformation" # Change business logic
    ADD_ENRICHMENT = "add_enrichment"              # Add new reference table join
    BACKFILL = "backfill"                          # Generate backfill scripts
    CREATE_TASK = "create_task"                    # Create new task
    MODIFY_TASK = "modify_task"                    # Modify existing task


class LayerType(Enum):
    """Data pipeline layers."""
    STAGE = "STAGE"
    DOMAIN = "DOMAIN"
    DOMAIN_ENRICHED = "DOMAIN_ENRICHED"
    PRODUCT = "PRODUCT"
    REF = "REF"


class OperationType(Enum):
    """Column operation types."""
    ADD = "ADD"
    MODIFY = "MODIFY"
    REMOVE = "REMOVE"
    RENAME = "RENAME"


class SCDType(Enum):
    """Slowly Changing Dimension types."""
    NONE = "none"
    TYPE_1 = "type_1"  # Overwrite
    TYPE_2 = "type_2"  # History tracking


class Cardinality(Enum):
    """Join cardinality."""
    ONE_TO_ONE = "1:1"
    ONE_TO_MANY = "1:N"
    MANY_TO_ONE = "N:1"
    MANY_TO_MANY = "N:N"


class ValidationStatus(Enum):
    """Validation result status."""
    PASSED = "passed"
    FAILED = "failed"
    WARNING = "warning"
    NEEDS_CLARIFICATION = "needs_clarification"


# =============================================================================
# CORE DATA MODELS
# =============================================================================

@dataclass
class TransformationRule:
    """Defines how a column is transformed at each layer."""
    layer: LayerType
    include: bool = True
    source_column: Optional[str] = None
    expression: Optional[str] = None  # SQL expression
    description: Optional[str] = None
    scd_tracking: bool = False


@dataclass
class BusinessRule:
    """Business rule that applies to a column or pipeline."""
    rule_name: str
    condition: str  # SQL WHERE condition
    action: str     # What happens when condition is true
    priority: int = 1
    description: Optional[str] = None


@dataclass
class ValidationRule:
    """Data validation rule."""
    rule_type: str  # NULL_CHECK, RANGE_CHECK, FK_CHECK, PATTERN_CHECK, CUSTOM
    column_name: str
    expression: Optional[str] = None  # SQL expression for custom
    reference_table: Optional[str] = None  # For FK checks
    reference_column: Optional[str] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    pattern: Optional[str] = None  # Regex for pattern check
    error_severity: str = "WARNING"  # WARNING, ERROR
    error_message: Optional[str] = None


@dataclass
class DerivedColumn:
    """A column derived/calculated from other columns."""
    name: str
    expression: str  # SQL expression
    data_type: str
    description: Optional[str] = None


@dataclass
class ColumnDefinition:
    """Complete definition of a column across the pipeline."""
    name: str
    data_type: str
    operation: OperationType = OperationType.ADD
    nullable: bool = True
    default_value: Optional[str] = None
    description: Optional[str] = None

    # Layer-specific transformations
    layer_transformations: Dict[LayerType, TransformationRule] = field(default_factory=dict)

    # Derived columns created from this column
    derived_columns: List[DerivedColumn] = field(default_factory=list)

    # Validation rules
    validations: List[ValidationRule] = field(default_factory=list)

    # Business rules
    business_rules: List[BusinessRule] = field(default_factory=list)


# =============================================================================
# SOURCE/TARGET MODELS
# =============================================================================

@dataclass
class JoinDefinition:
    """Defines how to join two tables."""
    left_table: str
    right_table: str
    join_type: str = "LEFT"  # LEFT, INNER, FULL
    left_key: str = ""
    right_key: str = ""
    additional_conditions: Optional[str] = None  # Extra WHERE conditions


@dataclass
class SourceTable:
    """A source table in the pipeline."""
    full_name: str  # SCHEMA.TABLE_NAME
    schema: str
    table_name: str
    role: str = "primary"  # primary, detail, reference, lookup
    grain: Optional[str] = None  # Primary key / grain column
    join_key: Optional[str] = None  # Key to join to primary table
    cardinality: Cardinality = Cardinality.ONE_TO_ONE
    columns_to_include: List[str] = field(default_factory=list)  # Empty = all columns
    filter_condition: Optional[str] = None  # WHERE clause filter


@dataclass
class TargetTable:
    """A target table to create or modify."""
    full_name: str  # SCHEMA.TABLE_NAME
    schema: str
    table_name: str
    layer: LayerType
    grain: str  # Primary key / grain column
    scd_type: SCDType = SCDType.NONE
    columns: List[ColumnDefinition] = field(default_factory=list)
    exists: bool = False  # Whether table already exists
    estimated_columns: int = 0


@dataclass
class AggregationDefinition:
    """Defines an aggregation for product layer."""
    target_column: str
    source_column: str
    function: str  # SUM, COUNT, AVG, MAX, MIN, COUNT_DISTINCT
    filter_condition: Optional[str] = None  # Optional WHERE within aggregation
    description: Optional[str] = None


# =============================================================================
# AGENT COMMUNICATION MODELS
# =============================================================================

@dataclass
class ClarificationRequest:
    """When an agent needs clarification from the user."""
    question: str
    context: str  # Why we're asking
    options: List[str] = field(default_factory=list)  # Suggested answers if any
    required: bool = True  # Must answer to proceed?
    field_name: Optional[str] = None  # Which field this relates to


@dataclass
class AlignmentResult:
    """Output from Alignment Agent to Orchestrator."""
    # Status
    success: bool
    needs_clarification: bool = False
    clarifications: List[ClarificationRequest] = field(default_factory=list)

    # Extracted intent
    intent: Optional[Intent] = None
    intent_description: str = ""

    # Source analysis
    source_tables: List[SourceTable] = field(default_factory=list)
    join_definitions: List[JoinDefinition] = field(default_factory=list)

    # Target analysis
    target_domain: Optional[TargetTable] = None
    target_products: List[TargetTable] = field(default_factory=list)

    # Column definitions (the meat of the mapping)
    columns: List[ColumnDefinition] = field(default_factory=list)

    # Aggregations for product layer
    aggregations: List[AggregationDefinition] = field(default_factory=list)

    # Business rules extracted
    business_rules: List[BusinessRule] = field(default_factory=list)

    # Required objects
    required_procedures: List[str] = field(default_factory=list)
    required_tasks: List[str] = field(default_factory=list)
    required_streams: List[str] = field(default_factory=list)
    reference_tables_needed: List[str] = field(default_factory=list)

    # Raw mapping document for reference
    raw_mapping: Optional[Dict[str, Any]] = None

    # Errors/warnings
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class ValidationCheckResult:
    """Result of a single validation check."""
    check_name: str
    status: ValidationStatus
    message: str
    details: Optional[Dict[str, Any]] = None


@dataclass
class ValidationResult:
    """Output from Validation Agent to Orchestrator."""
    # Overall status
    success: bool
    status: ValidationStatus
    can_proceed: bool = False

    # Individual checks
    checks: List[ValidationCheckResult] = field(default_factory=list)

    # Tables validated
    tables_validated: List[str] = field(default_factory=list)
    tables_missing: List[str] = field(default_factory=list)

    # Columns validated
    columns_validated: List[str] = field(default_factory=list)
    columns_missing: List[str] = field(default_factory=list)

    # Reference tables
    ref_tables_validated: List[str] = field(default_factory=list)
    ref_tables_missing: List[str] = field(default_factory=list)

    # Summary
    total_checks: int = 0
    passed_checks: int = 0
    failed_checks: int = 0
    warning_checks: int = 0

    # Messages
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class GeneratedFile:
    """A file generated by Schema Design Agent."""
    filename: str
    filepath: str
    content: str
    file_type: str  # ddl, procedure, task, stream, migration, rollback
    description: str
    line_count: int = 0


@dataclass
class SchemaDesignResult:
    """Output from Schema Design Agent to Orchestrator."""
    # Status
    success: bool

    # Generated files
    files: List[GeneratedFile] = field(default_factory=list)

    # Summary of what was created
    tables_created: List[str] = field(default_factory=list)
    tables_modified: List[str] = field(default_factory=list)
    procedures_created: List[str] = field(default_factory=list)
    procedures_modified: List[str] = field(default_factory=list)
    tasks_created: List[str] = field(default_factory=list)
    tasks_modified: List[str] = field(default_factory=list)
    streams_created: List[str] = field(default_factory=list)

    # Statistics
    total_ddl_statements: int = 0
    total_lines_of_code: int = 0

    # Deployment info
    deployment_order: List[str] = field(default_factory=list)
    rollback_available: bool = False

    # Errors/warnings
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class PRResult:
    """Output from PR Agent to Orchestrator."""
    success: bool

    # Git info
    branch_name: str = ""
    commit_sha: str = ""
    commit_message: str = ""

    # PR info
    pr_number: Optional[int] = None
    pr_url: Optional[str] = None
    pr_title: str = ""

    # Files committed
    files_committed: List[str] = field(default_factory=list)

    # Errors
    errors: List[str] = field(default_factory=list)


# =============================================================================
# WORKFLOW STATE
# =============================================================================

@dataclass
class MappingRequest:
    """Initial request from user with mapping document."""
    mapping_file_path: Optional[str] = None
    mapping_content: Optional[Dict[str, Any]] = None
    user_message: Optional[str] = None
    change_request_id: Optional[str] = None


@dataclass
class WorkflowState:
    """Complete state of the workflow, passed between agents."""
    # Request
    request: MappingRequest = field(default_factory=MappingRequest)
    change_request_id: str = ""

    # Current phase
    current_phase: str = "init"  # init, alignment, validation, design, pr, complete

    # Agent results
    alignment_result: Optional[AlignmentResult] = None
    validation_result: Optional[ValidationResult] = None
    schema_design_result: Optional[SchemaDesignResult] = None
    pr_result: Optional[PRResult] = None

    # Timestamps
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    # Overall status
    status: str = "pending"  # pending, in_progress, needs_clarification, completed, failed
    error_message: Optional[str] = None

    # User interactions
    clarification_responses: Dict[str, str] = field(default_factory=dict)
