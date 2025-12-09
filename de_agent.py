#!/usr/bin/env python3
"""
DE Agent - Python API

Simple API for running the DE Agent programmatically.

Usage:
    from de_agent import DEAgent

    # Quick run with mapping file
    agent = DEAgent()
    result = agent.run("path/to/mapping.json")

    # Or with mapping dict
    result = agent.run(mapping={...})

    # With options
    result = agent.run(
        mapping="mapping.json",
        change_request_id="CR-2024-001",
        auto_approve=True
    )
"""

import json
import sys
from pathlib import Path
from typing import Union, Dict, Any, Optional, List
from dataclasses import dataclass

# Add project root to path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))


@dataclass
class DEAgentResult:
    """Result from DE Agent run."""
    success: bool
    status: str
    change_request_id: str
    files_generated: List[str]
    pr_url: Optional[str]
    error: Optional[str]

    def __repr__(self):
        return f"DEAgentResult(success={self.success}, status='{self.status}', files={len(self.files_generated)})"


class DEAgent:
    """
    Simple interface to run the DE Agent.

    Example:
        agent = DEAgent()
        result = agent.run("mapping.json", auto_approve=True)
        print(result.files_generated)
    """

    def __init__(self, output_dir: str = "generated_code"):
        """Initialize DE Agent.

        Args:
            output_dir: Directory for generated files
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def run(
        self,
        mapping: Union[str, Path, Dict[str, Any]],
        change_request_id: Optional[str] = None,
        auto_approve: bool = False,
        approval_callback: Optional[callable] = None
    ) -> DEAgentResult:
        """
        Run the DE Agent workflow.

        Args:
            mapping: Path to mapping JSON file, or mapping dict directly
            change_request_id: Optional CR ID (auto-generated if not provided)
            auto_approve: If True, skip all approval prompts
            approval_callback: Custom function for approvals (phase, summary, details) -> bool

        Returns:
            DEAgentResult with status and generated files

        Example:
            # From file
            result = agent.run("mapping.json")

            # From dict
            result = agent.run(mapping={
                "metadata": {"description": "Add columns"},
                "columns": [{"column_name": "new_col", "data_type": "VARCHAR"}]
            })
        """
        # Load mapping content
        if isinstance(mapping, (str, Path)):
            mapping_path = Path(mapping)
            if not mapping_path.exists():
                return DEAgentResult(
                    success=False,
                    status="failed",
                    change_request_id=change_request_id or "N/A",
                    files_generated=[],
                    pr_url=None,
                    error=f"Mapping file not found: {mapping_path}"
                )
            with open(mapping_path) as f:
                mapping_content = json.load(f)
        else:
            mapping_content = mapping

        # Import and run orchestrator
        from src.agents.orchestrator_agent import OrchestratorAgent

        orchestrator = OrchestratorAgent(
            change_request_id=change_request_id,
            auto_approve=auto_approve,
            approval_callback=approval_callback
        )

        try:
            state = orchestrator.process_mapping_document(
                mapping_content=mapping_content,
                auto_approve=auto_approve
            )

            # Extract results
            files_generated = []
            if state.schema_design_result:
                files_generated = [f.filepath for f in state.schema_design_result.files]

            pr_url = None
            if state.pr_result:
                pr_url = state.pr_result.pr_url

            return DEAgentResult(
                success=state.status == "completed",
                status=state.status,
                change_request_id=state.change_request_id,
                files_generated=files_generated,
                pr_url=pr_url,
                error=state.error_message
            )

        except Exception as e:
            return DEAgentResult(
                success=False,
                status="failed",
                change_request_id=change_request_id or "N/A",
                files_generated=[],
                pr_url=None,
                error=str(e)
            )

    def run_alignment_only(
        self,
        mapping: Union[str, Path, Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Run only the alignment phase to parse a mapping document.

        Useful for validating mapping documents before full run.

        Args:
            mapping: Path to mapping JSON file, or mapping dict

        Returns:
            Dict with alignment results (intent, columns, etc.)
        """
        # Load mapping content
        if isinstance(mapping, (str, Path)):
            with open(mapping) as f:
                mapping_content = json.load(f)
        else:
            mapping_content = mapping

        from src.agents.alignment_agent import AlignmentAgent

        agent = AlignmentAgent()
        result = agent.analyze_mapping_document(mapping_content=mapping_content)

        return {
            "success": result.success,
            "intent": result.intent.value if result.intent else None,
            "columns": [c.name for c in result.columns],
            "business_rules": len(result.business_rules),
            "needs_clarification": result.needs_clarification,
            "clarifications": [
                {"question": c.question, "context": c.context}
                for c in result.clarifications
            ] if result.clarifications else []
        }

    def validate_mapping(
        self,
        mapping: Union[str, Path, Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Validate a mapping document against Snowflake.

        Checks that all referenced tables and columns exist.

        Args:
            mapping: Path to mapping JSON file, or mapping dict

        Returns:
            Dict with validation results
        """
        # First run alignment
        alignment = self.run_alignment_only(mapping)
        if not alignment["success"]:
            return {
                "valid": False,
                "alignment_error": "Failed to parse mapping document",
                "details": alignment
            }

        # Load mapping content
        if isinstance(mapping, (str, Path)):
            with open(mapping) as f:
                mapping_content = json.load(f)
        else:
            mapping_content = mapping

        from src.agents.alignment_agent import AlignmentAgent
        from src.agents.validator_agent import ValidatorAgent

        alignment_agent = AlignmentAgent()
        alignment_result = alignment_agent.analyze_mapping_document(mapping_content=mapping_content)

        validator = ValidatorAgent()
        validation_result = validator.pre_validate(alignment_result)

        return {
            "valid": validation_result.can_proceed,
            "status": validation_result.status.value,
            "tables_validated": validation_result.tables_validated,
            "tables_missing": validation_result.tables_missing,
            "columns_validated": validation_result.columns_validated,
            "columns_missing": validation_result.columns_missing,
            "checks_passed": validation_result.passed_checks,
            "checks_total": validation_result.total_checks,
            "errors": validation_result.errors,
            "warnings": validation_result.warnings
        }


# Convenience functions
def run(mapping, **kwargs) -> DEAgentResult:
    """Quick run function."""
    return DEAgent().run(mapping, **kwargs)


def validate(mapping) -> Dict[str, Any]:
    """Quick validate function."""
    return DEAgent().validate_mapping(mapping)


# Example usage
if __name__ == "__main__":
    print("""
DE Agent - Python API

Example usage:

    from de_agent import DEAgent, run, validate

    # Quick run
    result = run("mapping.json", auto_approve=True)

    # Or use the class
    agent = DEAgent()
    result = agent.run("mapping.json")

    # Validate only
    validation = validate("mapping.json")

    # Alignment only
    alignment = agent.run_alignment_only("mapping.json")
""")

    # Interactive demo
    if len(sys.argv) > 1:
        mapping_file = sys.argv[1]
        auto = "--auto" in sys.argv

        print(f"\nRunning with: {mapping_file}")
        print(f"Auto-approve: {auto}\n")

        agent = DEAgent()
        result = agent.run(mapping_file, auto_approve=auto)

        print(f"\nResult: {result}")
        if result.files_generated:
            print("\nGenerated files:")
            for f in result.files_generated:
                print(f"  - {f}")
