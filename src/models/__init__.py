# Data models for agent communication
from .agent_contracts import (
    # Enums
    Intent,
    LayerType,
    OperationType,
    SCDType,
    Cardinality,
    ValidationStatus,

    # Core Models
    ColumnDefinition,
    TransformationRule,
    BusinessRule,
    ValidationRule,

    # Source/Target Models
    SourceTable,
    TargetTable,
    JoinDefinition,

    # Agent Communication Models
    AlignmentResult,
    ValidationResult,
    SchemaDesignResult,
    PRResult,

    # Clarification
    ClarificationRequest,

    # Main Request/Response
    MappingRequest,
    WorkflowState,
)

__all__ = [
    "Intent",
    "LayerType",
    "OperationType",
    "SCDType",
    "Cardinality",
    "ValidationStatus",
    "ColumnDefinition",
    "TransformationRule",
    "BusinessRule",
    "ValidationRule",
    "SourceTable",
    "TargetTable",
    "JoinDefinition",
    "AlignmentResult",
    "ValidationResult",
    "SchemaDesignResult",
    "PRResult",
    "ClarificationRequest",
    "MappingRequest",
    "WorkflowState",
]
