"""
Alignment Tools - Tools for the Alignment Agent to parse and analyze mapping documents.

These tools help the Alignment Agent:
1. Read and parse mapping documents
2. Extract structured information
3. Identify intent and requirements
4. Flag missing information
"""

import json
import sys
from pathlib import Path
from typing import Dict, List, Any, Optional

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import tool


@tool
def read_mapping_document(file_path: str) -> dict:
    """Read and parse a mapping document JSON file.

    Args:
        file_path: Path to the mapping document JSON file

    Returns:
        Dictionary with parsed mapping document content or error
    """
    try:
        path = Path(file_path)
        if not path.exists():
            return {"success": False, "error": f"File not found: {file_path}"}

        if not path.suffix.lower() == '.json':
            return {"success": False, "error": f"Expected JSON file, got: {path.suffix}"}

        with open(path, 'r') as f:
            content = json.load(f)

        return {
            "success": True,
            "file_path": str(path),
            "content": content,
            "has_metadata": "metadata" in content,
            "has_columns": "columns" in content,
            "has_implementation": "implementation" in content,
            "has_testing": "testing" in content,
            "has_rollback": "rollback" in content
        }
    except json.JSONDecodeError as e:
        return {"success": False, "error": f"Invalid JSON: {str(e)}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def extract_metadata_section(mapping_content: str) -> dict:
    """Extract and analyze the metadata section of a mapping document.

    Args:
        mapping_content: JSON string of the full mapping document

    Returns:
        Dictionary with extracted metadata and any missing required fields
    """
    try:
        content = json.loads(mapping_content)
        metadata = content.get("metadata", {})

        required_fields = ["change_id", "requested_by", "request_date", "priority", "description"]
        missing_fields = [f for f in required_fields if not metadata.get(f)]

        return {
            "success": True,
            "metadata": metadata,
            "change_id": metadata.get("change_id"),
            "requested_by": metadata.get("requested_by"),
            "request_date": metadata.get("request_date"),
            "priority": metadata.get("priority"),
            "description": metadata.get("description"),
            "business_justification": metadata.get("business_justification"),
            "dependencies": metadata.get("dependencies", []),
            "missing_required_fields": missing_fields,
            "is_complete": len(missing_fields) == 0
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def extract_columns_section(mapping_content: str) -> dict:
    """Extract and analyze all column definitions from a mapping document.

    Args:
        mapping_content: JSON string of the full mapping document

    Returns:
        Dictionary with column definitions, operations, and layer coverage
    """
    try:
        content = json.loads(mapping_content)
        columns = content.get("columns", [])

        column_summary = []
        operations = {"ADD": 0, "MODIFY": 0, "REMOVE": 0, "RENAME": 0}
        layers_used = set()

        for col in columns:
            op = col.get("operation", "ADD")
            operations[op] = operations.get(op, 0) + 1

            lineage = col.get("layer_lineage", {})
            for layer in ["stage", "domain", "domain_enriched", "product"]:
                layer_config = lineage.get(layer, {})
                if layer_config.get("include", False):
                    layers_used.add(layer.upper())

            # Count derived columns
            derived_count = 0
            if "domain_enriched" in lineage:
                derived_count = len(lineage["domain_enriched"].get("derived_columns", []))

            column_summary.append({
                "name": col.get("column_name"),
                "operation": op,
                "data_type": col.get("data_type"),
                "nullable": col.get("nullable", True),
                "description": col.get("description"),
                "has_stage": lineage.get("stage", {}).get("include", False),
                "has_domain": lineage.get("domain", {}).get("include", False),
                "has_domain_enriched": lineage.get("domain_enriched", {}).get("include", False),
                "has_product": lineage.get("product", {}).get("include_current_state", False),
                "derived_columns_count": derived_count,
                "has_validation": "validation" in col,
                "has_business_rules": len(col.get("business_rules", [])) > 0
            })

        return {
            "success": True,
            "total_columns": len(columns),
            "operations_summary": operations,
            "layers_used": list(layers_used),
            "columns": column_summary,
            "raw_columns": columns
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def extract_layer_lineage(mapping_content: str, column_name: str) -> dict:
    """Extract detailed layer lineage for a specific column.

    Args:
        mapping_content: JSON string of the full mapping document
        column_name: Name of the column to extract lineage for

    Returns:
        Dictionary with layer-by-layer transformation details
    """
    try:
        content = json.loads(mapping_content)
        columns = content.get("columns", [])

        for col in columns:
            if col.get("column_name") == column_name:
                lineage = col.get("layer_lineage", {})

                return {
                    "success": True,
                    "column_name": column_name,
                    "stage": {
                        "include": lineage.get("stage", {}).get("include", False),
                        "source_column": lineage.get("stage", {}).get("source_column"),
                        "parsing_logic": lineage.get("stage", {}).get("parsing_logic")
                    },
                    "domain": {
                        "include": lineage.get("domain", {}).get("include", False),
                        "transformation": lineage.get("domain", {}).get("transformation"),
                        "scd_tracking": lineage.get("domain", {}).get("scd_tracking", False)
                    },
                    "domain_enriched": {
                        "include": lineage.get("domain_enriched", {}).get("include", False),
                        "enrichment_source": lineage.get("domain_enriched", {}).get("enrichment_source"),
                        "join_condition": lineage.get("domain_enriched", {}).get("join_condition"),
                        "derived_columns": lineage.get("domain_enriched", {}).get("derived_columns", [])
                    },
                    "product": {
                        "include_current_state": lineage.get("product", {}).get("include_current_state", False),
                        "include_analytics": lineage.get("product", {}).get("include_analytics", False),
                        "aggregation_logic": lineage.get("product", {}).get("aggregation_logic")
                    }
                }

        return {"success": False, "error": f"Column '{column_name}' not found"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def extract_business_rules(mapping_content: str) -> dict:
    """Extract all business rules from the mapping document.

    Args:
        mapping_content: JSON string of the full mapping document

    Returns:
        Dictionary with all business rules organized by column
    """
    try:
        content = json.loads(mapping_content)
        columns = content.get("columns", [])

        all_rules = []
        rules_by_column = {}

        for col in columns:
            col_name = col.get("column_name")
            rules = col.get("business_rules", [])

            if rules:
                rules_by_column[col_name] = rules
                for rule in rules:
                    all_rules.append({
                        "column": col_name,
                        "rule_name": rule.get("rule_name"),
                        "condition": rule.get("condition"),
                        "action": rule.get("action"),
                        "priority": rule.get("priority", 99)
                    })

        # Sort by priority
        all_rules.sort(key=lambda x: x.get("priority", 99))

        return {
            "success": True,
            "total_rules": len(all_rules),
            "columns_with_rules": list(rules_by_column.keys()),
            "rules_by_priority": all_rules,
            "rules_by_column": rules_by_column
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def extract_validation_rules(mapping_content: str) -> dict:
    """Extract all validation rules from the mapping document.

    Args:
        mapping_content: JSON string of the full mapping document

    Returns:
        Dictionary with all validation rules
    """
    try:
        content = json.loads(mapping_content)
        columns = content.get("columns", [])

        all_validations = []

        for col in columns:
            col_name = col.get("column_name")
            validation = col.get("validation", {})

            if validation:
                val_entry = {
                    "column": col_name,
                    "not_null_check": validation.get("not_null_check", False),
                    "foreign_key": validation.get("foreign_key"),
                    "range_check": validation.get("range_check"),
                    "pattern_check": validation.get("pattern_check"),
                    "custom_rule": validation.get("custom_rule")
                }
                all_validations.append(val_entry)

        # Categorize validations
        null_checks = [v for v in all_validations if v.get("not_null_check")]
        fk_checks = [v for v in all_validations if v.get("foreign_key")]
        range_checks = [v for v in all_validations if v.get("range_check")]
        custom_checks = [v for v in all_validations if v.get("custom_rule")]

        return {
            "success": True,
            "total_columns_with_validation": len(all_validations),
            "null_checks_count": len(null_checks),
            "fk_checks_count": len(fk_checks),
            "range_checks_count": len(range_checks),
            "custom_checks_count": len(custom_checks),
            "validations": all_validations
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def extract_implementation_section(mapping_content: str) -> dict:
    """Extract the implementation section with DDL and procedure changes.

    Args:
        mapping_content: JSON string of the full mapping document

    Returns:
        Dictionary with implementation details
    """
    try:
        content = json.loads(mapping_content)
        impl = content.get("implementation", {})

        ddl = impl.get("ddl_changes", {})
        sp_changes = impl.get("stored_procedure_changes", {})
        task_changes = impl.get("task_changes", {})
        migration = impl.get("migration_strategy", {})

        return {
            "success": True,
            "has_ddl_changes": bool(ddl),
            "ddl_changes": {
                "stage_tables": ddl.get("stage_tables", []),
                "domain_tables": ddl.get("domain_tables", []),
                "product_tables": ddl.get("product_tables", [])
            },
            "has_procedure_changes": bool(sp_changes),
            "procedure_changes": {
                "validation_section": sp_changes.get("validation_section", []),
                "business_rules_section": sp_changes.get("business_rules_section", []),
                "merge_columns_to_add": sp_changes.get("merge_columns_to_add", [])
            },
            "has_task_changes": bool(task_changes),
            "tasks_to_modify": list(task_changes.keys()),
            "has_migration_strategy": bool(migration),
            "migration_strategy": {
                "backfill_required": migration.get("backfill_required", False),
                "deployment_order": migration.get("deployment_order", [])
            }
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def identify_source_tables(mapping_content: str) -> dict:
    """Identify all source tables referenced in the mapping document.

    Args:
        mapping_content: JSON string of the full mapping document

    Returns:
        Dictionary with list of source tables and their roles
    """
    try:
        content = json.loads(mapping_content)

        tables = set()
        ref_tables = set()

        # Look in columns for enrichment sources
        for col in content.get("columns", []):
            lineage = col.get("layer_lineage", {})

            # Check domain_enriched for enrichment sources
            enriched = lineage.get("domain_enriched", {})
            if enriched.get("enrichment_source"):
                ref_tables.add(enriched.get("enrichment_source"))

            # Check validation for FK references
            validation = col.get("validation", {})
            fk = validation.get("foreign_key", {})
            if fk.get("reference_table"):
                ref_tables.add(fk.get("reference_table"))

        # Look in implementation section
        impl = content.get("implementation", {})
        ddl = impl.get("ddl_changes", {})

        for stmt in ddl.get("stage_tables", []):
            if "ALTER TABLE" in stmt.upper():
                parts = stmt.upper().split("ALTER TABLE")[1].strip().split()[0]
                tables.add(parts.replace(";", ""))

        for stmt in ddl.get("domain_tables", []):
            if "ALTER TABLE" in stmt.upper():
                parts = stmt.upper().split("ALTER TABLE")[1].strip().split()[0]
                tables.add(parts.replace(";", ""))

        return {
            "success": True,
            "source_tables": list(tables),
            "reference_tables": list(ref_tables),
            "total_tables": len(tables) + len(ref_tables)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def identify_target_objects(mapping_content: str) -> dict:
    """Identify all target objects (tables, procedures, tasks) that need to be created or modified.

    Args:
        mapping_content: JSON string of the full mapping document

    Returns:
        Dictionary with target objects categorized by type
    """
    try:
        content = json.loads(mapping_content)
        impl = content.get("implementation", {})

        target_tables = set()
        target_procedures = set()
        target_tasks = set()

        # From DDL changes
        ddl = impl.get("ddl_changes", {})
        for stmt_list in [ddl.get("stage_tables", []),
                          ddl.get("domain_tables", []),
                          ddl.get("product_tables", [])]:
            for stmt in stmt_list:
                if "ALTER TABLE" in stmt.upper():
                    parts = stmt.upper().split("ALTER TABLE")[1].strip().split()[0]
                    target_tables.add(parts.replace(";", ""))
                elif "CREATE TABLE" in stmt.upper():
                    parts = stmt.upper().split("CREATE TABLE")[1].strip().split()[0]
                    target_tables.add(parts.replace(";", ""))

        # From task changes
        task_changes = impl.get("task_changes", {})
        for task_name in task_changes.keys():
            target_tasks.add(task_name.upper())

        # Infer procedure from stored_procedure_changes
        if impl.get("stored_procedure_changes"):
            target_procedures.add("SP_PROCESS_CLAIMS")  # Default, could be parameterized

        return {
            "success": True,
            "target_tables": list(target_tables),
            "target_procedures": list(target_procedures),
            "target_tasks": list(target_tasks),
            "summary": {
                "tables_count": len(target_tables),
                "procedures_count": len(target_procedures),
                "tasks_count": len(target_tasks)
            }
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def detect_intent_from_mapping(mapping_content: str) -> dict:
    """Analyze the mapping document to determine the user's intent.

    Args:
        mapping_content: JSON string of the full mapping document

    Returns:
        Dictionary with detected intent and confidence
    """
    try:
        content = json.loads(mapping_content)

        columns = content.get("columns", [])
        impl = content.get("implementation", {})
        ddl = impl.get("ddl_changes", {})

        # Count operations
        operations = {"ADD": 0, "MODIFY": 0, "REMOVE": 0, "RENAME": 0}
        for col in columns:
            op = col.get("operation", "ADD")
            operations[op] = operations.get(op, 0) + 1

        # Check for CREATE vs ALTER
        has_create_table = False
        has_alter_table = False

        for stmt_list in [ddl.get("stage_tables", []),
                          ddl.get("domain_tables", []),
                          ddl.get("product_tables", [])]:
            for stmt in stmt_list:
                if "CREATE TABLE" in stmt.upper():
                    has_create_table = True
                if "ALTER TABLE" in stmt.upper():
                    has_alter_table = True

        # Determine intent
        if has_create_table and operations["ADD"] > 0:
            intent = "CREATE_DOMAIN" if "DOMAIN" in str(ddl.get("domain_tables", [])).upper() else "CREATE_PIPELINE"
            confidence = "high"
        elif operations["ADD"] > 0 and not has_create_table:
            intent = "ADD_COLUMNS"
            confidence = "high"
        elif operations["MODIFY"] > 0:
            intent = "MODIFY_TRANSFORMATION"
            confidence = "medium"
        elif operations["REMOVE"] > 0:
            intent = "REMOVE_COLUMNS"
            confidence = "high"
        else:
            intent = "UNKNOWN"
            confidence = "low"

        return {
            "success": True,
            "detected_intent": intent,
            "confidence": confidence,
            "operations": operations,
            "has_create_statements": has_create_table,
            "has_alter_statements": has_alter_table,
            "reasoning": f"Found {sum(operations.values())} column operations with "
                        f"{'CREATE' if has_create_table else 'ALTER'} statements"
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def check_mapping_completeness(mapping_content: str) -> dict:
    """Check if the mapping document has all required information to proceed.

    Args:
        mapping_content: JSON string of the full mapping document

    Returns:
        Dictionary with completeness assessment and missing items
    """
    try:
        content = json.loads(mapping_content)

        missing_items = []
        warnings = []

        # Check metadata
        metadata = content.get("metadata", {})
        if not metadata:
            missing_items.append("metadata section is missing")
        else:
            if not metadata.get("change_id"):
                missing_items.append("metadata.change_id")
            if not metadata.get("description"):
                missing_items.append("metadata.description")

        # Check columns
        columns = content.get("columns", [])
        if not columns:
            missing_items.append("columns section is empty")
        else:
            for i, col in enumerate(columns):
                col_name = col.get("column_name", f"column_{i}")
                if not col.get("column_name"):
                    missing_items.append(f"columns[{i}].column_name")
                if not col.get("data_type"):
                    missing_items.append(f"{col_name}: data_type is missing")
                if not col.get("layer_lineage"):
                    warnings.append(f"{col_name}: no layer_lineage defined")

                # Check layer lineage completeness
                lineage = col.get("layer_lineage", {})
                domain = lineage.get("domain", {})
                if domain.get("include") and not domain.get("transformation"):
                    warnings.append(f"{col_name}: domain.include=true but no transformation specified")

        # Check implementation (optional but recommended)
        impl = content.get("implementation", {})
        if not impl:
            warnings.append("implementation section is missing - agent will need to generate all code")

        is_complete = len(missing_items) == 0
        can_proceed = is_complete or (len(missing_items) == 0 and len(warnings) <= 3)

        return {
            "success": True,
            "is_complete": is_complete,
            "can_proceed": can_proceed,
            "missing_required": missing_items,
            "warnings": warnings,
            "completeness_score": max(0, 100 - (len(missing_items) * 20) - (len(warnings) * 5))
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@tool
def generate_clarification_questions(mapping_content: str) -> dict:
    """Generate clarification questions based on gaps in the mapping document.

    Args:
        mapping_content: JSON string of the full mapping document

    Returns:
        Dictionary with list of questions to ask the user
    """
    try:
        content = json.loads(mapping_content)

        questions = []

        # Check for ambiguous intent
        columns = content.get("columns", [])

        for col in columns:
            col_name = col.get("column_name")
            lineage = col.get("layer_lineage", {})

            # No source specified for stage
            stage = lineage.get("stage", {})
            if stage.get("include") and not stage.get("source_column") and not stage.get("parsing_logic"):
                questions.append({
                    "field": f"{col_name}.stage.source_column",
                    "question": f"For column '{col_name}' in STAGE: What is the source column name, or how should it be derived?",
                    "context": "Need to know how to populate this column from source data"
                })

            # Domain transformation missing
            domain = lineage.get("domain", {})
            if domain.get("include") and not domain.get("transformation"):
                questions.append({
                    "field": f"{col_name}.domain.transformation",
                    "question": f"For column '{col_name}' in DOMAIN: What transformation should be applied?",
                    "context": "Need SQL expression for transformation from STAGE to DOMAIN"
                })

            # Check enrichment join
            enriched = lineage.get("domain_enriched", {})
            if enriched.get("enrichment_source") and not enriched.get("join_condition"):
                questions.append({
                    "field": f"{col_name}.domain_enriched.join_condition",
                    "question": f"For column '{col_name}': How should we join to {enriched.get('enrichment_source')}?",
                    "context": "Need JOIN condition for enrichment"
                })

        # Check if no columns defined but description suggests changes
        metadata = content.get("metadata", {})
        if not columns and metadata.get("description"):
            questions.append({
                "field": "columns",
                "question": "The mapping document describes changes but has no column definitions. Can you provide the column specifications?",
                "context": f"Description says: {metadata.get('description')}"
            })

        return {
            "success": True,
            "questions_count": len(questions),
            "questions": questions,
            "needs_clarification": len(questions) > 0
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# Export all alignment tools
ALIGNMENT_TOOLS = [
    read_mapping_document,
    extract_metadata_section,
    extract_columns_section,
    extract_layer_lineage,
    extract_business_rules,
    extract_validation_rules,
    extract_implementation_section,
    identify_source_tables,
    identify_target_objects,
    detect_intent_from_mapping,
    check_mapping_completeness,
    generate_clarification_questions,
]
