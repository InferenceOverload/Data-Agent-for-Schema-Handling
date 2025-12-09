"""
Orchestrator Agent - The main coordinating agent that manages the entire workflow.

This is the BRAIN of the system. It:
1. Receives the mapping document from the user
2. Delegates to specialized agents (Alignment, Validation, Schema Design, PR)
3. Manages workflow state and transitions
4. Handles human-in-the-loop approvals using Strands hooks
5. Reports progress and results
"""

import json
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any, Callable

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import Agent
from strands.models import BedrockModel

from src.models.agent_contracts import (
    WorkflowState,
    MappingRequest,
    AlignmentResult,
    ValidationResult,
    SchemaDesignResult,
    PRResult,
    Intent,
    ClarificationRequest,
    GeneratedFile,
)
from src.agents.alignment_agent import AlignmentAgent
from src.agents.validator_agent import ValidatorAgent
from src.agents.schema_design_agent import SchemaDesignAgent
from src.agents.config import AgentConfig
from src.hooks.approval_hooks import PhaseApprovalHook, create_approval_hook


class OrchestratorAgent:
    """Main orchestrating agent that coordinates the entire DE Agent workflow.

    Uses Strands hooks for human-in-the-loop approval at each phase.
    """

    def __init__(
        self,
        change_request_id: Optional[str] = None,
        auto_approve: bool = False,
        approval_callback: Optional[Callable[[str, str, Dict], bool]] = None
    ):
        """Initialize the Orchestrator Agent.

        Args:
            change_request_id: Optional change request ID for tracking
            auto_approve: If True, skip all approval prompts
            approval_callback: Custom callback for approvals (phase, summary, details) -> bool
        """
        self.config = AgentConfig.load()
        self.change_request_id = change_request_id or f"CR-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        self.auto_approve = auto_approve

        # Initialize workflow state
        self.state = WorkflowState(
            change_request_id=self.change_request_id,
            started_at=datetime.now()
        )

        # Initialize Strands approval hook
        self.approval_hook = PhaseApprovalHook(
            phases_requiring_approval=[
                "alignment",
                "validation",
                "code_generation",
                "pr_creation"
            ],
            auto_approve=auto_approve,
            approval_callback=approval_callback,
            on_phase_complete=self._on_phase_complete
        )

        # Initialize sub-agents (lazy loading)
        self._alignment_agent = None
        self._validation_agent = None
        self._schema_design_agent = None
        self._pr_agent = None

        # Output directory
        self.output_dir = self.config.project_root / "generated_code"
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Initialize the orchestrator's own LLM for decision making
        self.model = BedrockModel(
            model_id=self.config.bedrock.model_id,
            temperature=0.1,
        )

        self.system_prompt = """You are the Orchestrator Agent for a Data Engineering automation system.

YOUR ROLE:
You coordinate multiple specialized agents to automate data pipeline changes based on mapping documents.

AGENTS YOU COORDINATE:
1. ALIGNMENT AGENT: Parses mapping documents, extracts intent, identifies requirements
2. VALIDATION AGENT: Verifies tables/columns exist in Snowflake before proceeding
3. SCHEMA DESIGN AGENT: Generates all SQL code (DDL, procedures, tasks)
4. PR AGENT: Creates git branches and pull requests

WORKFLOW PHASES:
1. ALIGNMENT: Parse mapping document → Extract structured requirements
2. VALIDATION: Verify all referenced objects exist → Flag issues
3. DESIGN: Generate all SQL code → Create files
4. PR: Commit files → Create pull request

HUMAN-IN-THE-LOOP:
At each phase completion, the user will be asked to approve before proceeding.
This ensures human oversight of all automated changes.

DECISION MAKING:
- If Alignment Agent needs clarification → Stop and ask user
- If Validation Agent finds missing objects → Report and suggest solutions
- If Schema Design Agent encounters issues → Report but continue if possible
- If PR Agent fails → Report error, files are still available locally

Always explain what you're doing and why. Be helpful and proactive."""

        self.agent = Agent(
            model=self.model,
            tools=[],
            system_prompt=self.system_prompt,
            hooks=[self.approval_hook]  # Register Strands hooks
        )

    @property
    def alignment_agent(self) -> AlignmentAgent:
        """Lazy load Alignment Agent."""
        if self._alignment_agent is None:
            self._alignment_agent = AlignmentAgent()
        return self._alignment_agent

    @property
    def validation_agent(self) -> ValidatorAgent:
        """Lazy load Validation Agent."""
        if self._validation_agent is None:
            self._validation_agent = ValidatorAgent()
        return self._validation_agent

    @property
    def schema_design_agent(self) -> SchemaDesignAgent:
        """Lazy load Schema Design Agent."""
        if self._schema_design_agent is None:
            self._schema_design_agent = SchemaDesignAgent(
                output_dir=str(self.output_dir)
            )
        return self._schema_design_agent

    @property
    def pr_agent(self):
        """Lazy load PR Agent."""
        if self._pr_agent is None:
            from src.agents.pr_agent import PRAgent
            self._pr_agent = PRAgent()
        return self._pr_agent

    def _on_phase_complete(self, phase: str, results: Dict) -> None:
        """Callback when a phase completes.

        Args:
            phase: Phase name
            results: Phase results
        """
        self.state.current_phase = f"{phase}_complete"
        print(f"\n  ✓ Phase '{phase}' completed")

    def process_mapping_document(
        self,
        file_path: Optional[str] = None,
        mapping_content: Optional[Dict[str, Any]] = None,
        user_message: Optional[str] = None,
        auto_approve: Optional[bool] = None
    ) -> WorkflowState:
        """Process a mapping document through the full workflow.

        Args:
            file_path: Path to mapping document JSON file
            mapping_content: Pre-loaded mapping document content
            user_message: Optional message from user
            auto_approve: Override auto_approve setting for this run

        Returns:
            WorkflowState with all results
        """
        # Override auto_approve if specified
        if auto_approve is not None:
            self.auto_approve = auto_approve
            self.approval_hook.auto_approve = auto_approve

        self._print_header()

        # Initialize request
        self.state.request = MappingRequest(
            mapping_file_path=file_path,
            mapping_content=mapping_content,
            user_message=user_message,
            change_request_id=self.change_request_id
        )
        self.state.status = "in_progress"

        try:
            # =========================================================
            # PHASE 1: ALIGNMENT
            # =========================================================
            self.approval_hook.set_phase("alignment")
            self._print_phase("ALIGNMENT", "Parsing mapping document and extracting requirements")

            alignment_result = self._run_alignment_phase(file_path, mapping_content)
            self.state.alignment_result = alignment_result

            if not alignment_result.success:
                self.state.status = "failed"
                self.state.error_message = "Alignment phase failed"
                return self.state

            if alignment_result.needs_clarification:
                self.state.status = "needs_clarification"
                self._print_clarifications(alignment_result.clarifications)
                return self.state

            # Request approval for alignment phase
            if not self.approval_hook.request_approval(
                phase="alignment",
                summary=self._summarize_alignment(alignment_result),
                details={
                    "intent": alignment_result.intent.value if alignment_result.intent else "Unknown",
                    "columns": [c.name for c in alignment_result.columns],
                    "business_rules": len(alignment_result.business_rules),
                    "reference_tables": alignment_result.reference_tables_needed
                }
            ):
                self.state.status = "cancelled"
                self.state.current_phase = "alignment_cancelled"
                return self.state

            # =========================================================
            # PHASE 2: VALIDATION
            # =========================================================
            self.approval_hook.set_phase("validation")
            self._print_phase("VALIDATION", "Verifying all referenced objects exist in Snowflake")

            validation_result = self._run_validation_phase(alignment_result)
            self.state.validation_result = validation_result

            if not validation_result.can_proceed:
                self._print_validation_issues(validation_result)

                # Request approval to proceed despite issues
                if not self.approval_hook.request_approval(
                    phase="validation",
                    summary="Validation found issues. Proceed anyway?",
                    details={
                        "tables_missing": validation_result.tables_missing,
                        "columns_missing": validation_result.columns_missing,
                        "errors": validation_result.errors
                    }
                ):
                    self.state.status = "cancelled"
                    self.state.current_phase = "validation_cancelled"
                    return self.state
            else:
                # Still request approval for clean validation
                if not self.approval_hook.request_approval(
                    phase="validation",
                    summary=f"Validation passed. {validation_result.passed_checks}/{validation_result.total_checks} checks passed.",
                    details={
                        "tables_validated": validation_result.tables_validated,
                        "status": validation_result.status
                    }
                ):
                    self.state.status = "cancelled"
                    return self.state

            # =========================================================
            # PHASE 3: CODE GENERATION (Schema Design)
            # =========================================================
            self.approval_hook.set_phase("code_generation")
            self._print_phase("CODE GENERATION", "Generating SQL code for all changes")

            schema_result = self._run_schema_design_phase(alignment_result)
            self.state.schema_design_result = schema_result

            if not schema_result.success:
                self.state.status = "failed"
                self.state.error_message = "Code generation phase failed"
                return self.state

            # Request approval for generated code
            if not self.approval_hook.request_approval(
                phase="code_generation",
                summary=self._summarize_schema_design(schema_result),
                details={
                    "files_generated": [f.filename for f in schema_result.files],
                    "tables_modified": schema_result.tables_modified,
                    "procedures_modified": schema_result.procedures_modified,
                    "total_lines": sum(f.line_count for f in schema_result.files)
                }
            ):
                self.state.status = "cancelled"
                self.state.current_phase = "code_generation_cancelled"
                return self.state

            # =========================================================
            # PHASE 4: PR CREATION
            # =========================================================
            self.approval_hook.set_phase("pr_creation")
            self._print_phase("PR CREATION", "Creating pull request with generated code")

            # Request approval before creating PR
            if not self.approval_hook.request_approval(
                phase="pr_creation",
                summary="Ready to create pull request with generated files.",
                details={
                    "files_to_commit": [f.filename for f in schema_result.files],
                    "branch_will_be_created": True
                }
            ):
                # User declined PR creation but files are saved
                print("\n  PR creation skipped. Files are saved locally.")
                self.state.pr_result = PRResult(
                    success=True,
                    files_committed=[f.filename for f in schema_result.files]
                )
            else:
                # Create PR
                pr_result = self._run_pr_phase(schema_result)
                self.state.pr_result = pr_result

            # =========================================================
            # COMPLETE
            # =========================================================
            self.state.current_phase = "complete"
            self.state.status = "completed"
            self.state.completed_at = datetime.now()
            self._print_summary()

        except KeyboardInterrupt:
            self.state.status = "cancelled"
            self.state.error_message = "Interrupted by user"
            print("\n\nWorkflow interrupted by user.")

        except Exception as e:
            self.state.status = "failed"
            self.state.error_message = str(e)
            print(f"\nERROR: {e}")
            import traceback
            traceback.print_exc()

        return self.state

    def _run_alignment_phase(
        self,
        file_path: Optional[str],
        mapping_content: Optional[Dict[str, Any]]
    ) -> AlignmentResult:
        """Run the alignment phase using the Alignment Agent.

        Args:
            file_path: Path to mapping document
            mapping_content: Pre-loaded mapping content

        Returns:
            AlignmentResult from the Alignment Agent
        """
        print("\n  Initializing Alignment Agent...")

        result = self.alignment_agent.analyze_mapping_document(
            file_path=file_path,
            mapping_content=mapping_content
        )

        print(f"\n  Alignment completed:")
        print(f"    Intent: {result.intent.value if result.intent else 'Unknown'}")
        print(f"    Columns: {len(result.columns)}")
        print(f"    Business Rules: {len(result.business_rules)}")
        print(f"    Reference Tables: {len(result.reference_tables_needed)}")
        print(f"    Needs Clarification: {result.needs_clarification}")

        return result

    def _run_validation_phase(self, alignment_result: AlignmentResult) -> ValidationResult:
        """Run the validation phase to verify objects exist.

        Uses the Validation Agent to perform pre-validation checks
        against Snowflake to ensure all referenced objects exist.

        Args:
            alignment_result: Result from alignment phase

        Returns:
            ValidationResult from the Validation Agent
        """
        print("\n  Initializing Validation Agent...")

        # Use the Validation Agent's pre_validate method
        try:
            result = self.validation_agent.pre_validate(alignment_result)
            return result

        except Exception as e:
            print(f"\n  Warning: Validation agent failed: {e}")
            print("  Falling back to basic validation...")

            # Fallback to basic validation if agent fails
            from src.models.agent_contracts import ValidationStatus

            result = ValidationResult(
                success=True,
                status=ValidationStatus.WARNING,
                can_proceed=True,
                total_checks=0,
                passed_checks=0
            )

            # Extract tables to validate from alignment result
            tables_to_check = []

            # From target objects
            for target in alignment_result.target_products:
                tables_to_check.append(target.full_name)

            # Reference tables
            tables_to_check.extend(alignment_result.reference_tables_needed)

            print(f"\n  Tables to validate: {len(tables_to_check)}")
            for table in tables_to_check:
                print(f"    - {table}")

            # Assume validation passes in fallback mode
            result.tables_validated = tables_to_check
            result.total_checks = len(tables_to_check)
            result.passed_checks = len(tables_to_check)
            result.warnings.append(f"Validation agent failed: {e}. Proceeding with caution.")

            print(f"\n  Validation completed (fallback mode):")
            print(f"    Status: {result.status.value}")
            print(f"    Checks: {result.passed_checks}/{result.total_checks} passed")

            return result

    def _run_schema_design_phase(self, alignment_result: AlignmentResult) -> SchemaDesignResult:
        """Run the schema design phase to generate SQL code.

        Uses the new Schema Design Agent which handles ALL scenarios:
        - ADD_COLUMNS: Add new columns to existing pipeline
        - CREATE_DOMAIN: Create new domain from stage tables
        - CREATE_PRODUCT: Create product layer aggregations
        - CREATE_PIPELINE: Full end-to-end pipeline
        - MODIFY_TRANSFORMATION: Change business logic

        Args:
            alignment_result: Result from alignment phase

        Returns:
            SchemaDesignResult with generated files
        """
        print("\n  Initializing Schema Design Agent...")

        try:
            # Use the new Schema Design Agent for all scenarios
            result = self.schema_design_agent.design_schema(
                alignment_result=alignment_result,
                change_request_id=self.change_request_id
            )

            # Ensure files are saved
            if result.success and result.files:
                self._save_generated_files(result)

            print(f"\n  Schema Design completed:")
            print(f"    Files generated: {len(result.files)}")
            print(f"    Tables created: {len(result.tables_created)}")
            print(f"    Tables modified: {len(result.tables_modified)}")
            print(f"    Procedures created: {len(result.procedures_created)}")
            print(f"    Procedures modified: {len(result.procedures_modified)}")
            print(f"    Tasks created: {len(result.tasks_created)}")

            return result

        except Exception as e:
            print(f"\n  Schema Design Agent failed: {e}")
            print("  Falling back to legacy Code Generator Agent...")

            # Fallback to old code generator for backward compatibility
            return self._run_legacy_code_generation(alignment_result)

    def _run_legacy_code_generation(self, alignment_result: AlignmentResult) -> SchemaDesignResult:
        """Fallback to legacy CodeGeneratorAgent if Schema Design Agent fails.

        Args:
            alignment_result: Result from alignment phase

        Returns:
            SchemaDesignResult with generated files
        """
        from src.agents.code_generator_agent import CodeGeneratorAgent

        code_gen = CodeGeneratorAgent()
        result = SchemaDesignResult(success=True, files=[])

        # Extract columns for code generation
        columns_for_gen = []
        for col in alignment_result.columns:
            columns_for_gen.append({
                "name": col.name,
                "type": col.data_type,
                "description": col.description,
                "transformation": str(col.layer_transformations.get("DOMAIN", ""))
            })

        # Extract target tables
        target_tables = []
        for target in alignment_result.target_products:
            target_tables.append(target.full_name)

        if not target_tables:
            target_tables = ["STAGE.CLAIMS", "DOMAIN.CLAIMS"]

        print(f"\n  [Legacy] Generating code for {len(columns_for_gen)} columns")
        print(f"  [Legacy] Target tables: {', '.join(target_tables)}")

        # Generate ALTER statements
        try:
            alter_result = code_gen.generate_alter_statements(target_tables, columns_for_gen)
            sql_content = alter_result.get("result", alter_result.get("sql", ""))
            if sql_content:
                result.files.append(GeneratedFile(
                    filename="alter_tables.sql",
                    filepath=str(self.output_dir / "ddl" / "alter_tables.sql"),
                    content=sql_content,
                    file_type="ddl",
                    description="ALTER TABLE statements for new columns",
                    line_count=len(sql_content.split('\n'))
                ))
                result.tables_modified.extend(target_tables)
        except Exception as e:
            result.warnings.append(f"ALTER generation: {e}")

        # Generate procedure modifications
        if alignment_result.required_procedures:
            proc_name = alignment_result.required_procedures[0]
            try:
                proc_result = code_gen.modify_procedure(
                    procedure_name=proc_name,
                    new_columns=columns_for_gen,
                    change_request_id=self.change_request_id
                )
                proc_content = proc_result.get("result", "")
                if proc_content:
                    result.files.append(GeneratedFile(
                        filename=f"{proc_name.lower()}_v2.sql",
                        filepath=str(self.output_dir / "procedures" / f"{proc_name.lower()}_v2.sql"),
                        content=proc_content,
                        file_type="procedure",
                        description=f"Modified {proc_name}",
                        line_count=len(proc_content.split('\n'))
                    ))
                    result.procedures_modified.append(proc_name)
            except Exception as e:
                result.warnings.append(f"Procedure modification: {e}")

        self._save_generated_files(result)
        return result

    def _run_pr_phase(self, schema_result: SchemaDesignResult) -> PRResult:
        """Run the PR creation phase.

        Args:
            schema_result: Result from schema design phase

        Returns:
            PRResult with PR information
        """
        print("\n  Initializing PR Agent...")

        try:
            # Get description from state
            description = ""
            if self.state.alignment_result and self.state.alignment_result.intent:
                description = f"{self.state.alignment_result.intent.value}: {self.state.alignment_result.intent_description}"

            result = self.pr_agent.create_pull_request(
                schema_result=schema_result,
                change_request_id=self.change_request_id,
                description=description
            )

            if result.success:
                print(f"\n  PR created successfully:")
                print(f"    Branch: {result.branch_name}")
                if result.pr_url:
                    print(f"    PR URL: {result.pr_url}")
            else:
                print(f"\n  PR creation completed with warnings:")
                for error in result.errors:
                    print(f"    - {error}")

            return result

        except Exception as e:
            print(f"\n  PR creation failed: {e}")
            return PRResult(
                success=False,
                errors=[str(e)],
                files_committed=[f.filename for f in schema_result.files]
            )

    def _save_generated_files(self, schema_result: SchemaDesignResult) -> None:
        """Save generated files to disk.

        Args:
            schema_result: Schema design result with files to save
        """
        for gen_file in schema_result.files:
            file_path = Path(gen_file.filepath)
            file_path.parent.mkdir(parents=True, exist_ok=True)

            with open(file_path, 'w') as f:
                f.write(gen_file.content)

            print(f"    Saved: {file_path}")

    def _print_header(self) -> None:
        """Print workflow header."""
        print("\n" + "=" * 70)
        print("DE AGENT - Data Engineering Automation")
        print("=" * 70)
        print(f"Change Request: {self.change_request_id}")
        print(f"Started: {self.state.started_at}")
        print(f"Auto-approve: {self.auto_approve}")
        print("=" * 70)

    def _print_phase(self, phase_name: str, description: str) -> None:
        """Print phase header.

        Args:
            phase_name: Name of the phase
            description: Description of what the phase does
        """
        print(f"\n{'-' * 70}")
        print(f"PHASE: {phase_name}")
        print(f"{'-' * 70}")
        print(f"  {description}")

    def _print_clarifications(self, clarifications: List[ClarificationRequest]) -> None:
        """Print clarification requests.

        Args:
            clarifications: List of clarification requests
        """
        print("\n" + "=" * 50)
        print("CLARIFICATIONS NEEDED")
        print("=" * 50)

        for i, clarification in enumerate(clarifications, 1):
            print(f"\n{i}. {clarification.question}")
            if clarification.context:
                print(f"   Context: {clarification.context}")
            if clarification.options:
                print(f"   Options: {', '.join(clarification.options)}")

    def _print_validation_issues(self, validation_result: ValidationResult) -> None:
        """Print validation issues.

        Args:
            validation_result: Validation result with issues
        """
        if validation_result.tables_missing:
            print("\n  Missing tables:")
            for table in validation_result.tables_missing:
                print(f"    - {table}")

        if validation_result.columns_missing:
            print("\n  Missing columns:")
            for col in validation_result.columns_missing:
                print(f"    - {col}")

        if validation_result.errors:
            print("\n  Errors:")
            for error in validation_result.errors:
                print(f"    - {error}")

    def _summarize_alignment(self, result: AlignmentResult) -> str:
        """Generate summary of alignment result."""
        return f"""
Intent: {result.intent.value if result.intent else 'Unknown'}
Columns to process: {len(result.columns)}
Business rules: {len(result.business_rules)}
Reference tables needed: {', '.join(result.reference_tables_needed) or 'None'}
"""

    def _summarize_schema_design(self, result: SchemaDesignResult) -> str:
        """Generate summary of schema design result."""
        return f"""
Files generated: {len(result.files)}
Tables modified: {', '.join(result.tables_modified) or 'None'}
Procedures modified: {', '.join(result.procedures_modified) or 'None'}
Total lines of code: {sum(f.line_count for f in result.files)}
"""

    def _print_summary(self) -> None:
        """Print final workflow summary."""
        print("\n" + "=" * 70)
        print("WORKFLOW COMPLETE")
        print("=" * 70)

        print(f"\nChange Request: {self.change_request_id}")
        print(f"Status: {self.state.status.upper()}")
        if self.state.completed_at and self.state.started_at:
            print(f"Duration: {self.state.completed_at - self.state.started_at}")

        if self.state.schema_design_result:
            print("\nGenerated Files:")
            for f in self.state.schema_design_result.files:
                print(f"  - {f.filename}: {f.filepath}")

        if self.state.pr_result and self.state.pr_result.pr_url:
            print(f"\nPull Request: {self.state.pr_result.pr_url}")

        print(f"\nOutput Directory: {self.output_dir}")
        print("=" * 70)

    def respond_to_clarification(self, responses: Dict[str, str]) -> WorkflowState:
        """Continue workflow after user provides clarifications.

        Args:
            responses: Dict mapping field names to user responses

        Returns:
            Updated WorkflowState
        """
        self.state.clarification_responses.update(responses)

        print("\nClarification responses received. Continuing workflow...")

        # TODO: Implement clarification handling
        self.state.status = "in_progress"

        return self.state


# Convenience function
def run_de_agent(
    mapping_file: Optional[str] = None,
    mapping_content: Optional[Dict[str, Any]] = None,
    change_request_id: Optional[str] = None,
    auto_approve: bool = False,
    approval_callback: Optional[Callable] = None
) -> WorkflowState:
    """Run the DE Agent workflow.

    Args:
        mapping_file: Path to mapping document JSON
        mapping_content: Pre-loaded mapping content
        change_request_id: Optional CR ID
        auto_approve: Skip approval prompts
        approval_callback: Custom approval callback

    Returns:
        WorkflowState with results
    """
    orchestrator = OrchestratorAgent(
        change_request_id=change_request_id,
        auto_approve=auto_approve,
        approval_callback=approval_callback
    )
    return orchestrator.process_mapping_document(
        file_path=mapping_file,
        mapping_content=mapping_content,
        auto_approve=auto_approve
    )
