"""Main Orchestrator - Coordinates all agents with human approval checkpoints."""

import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.agents import DiscoveryAgent, AnalysisAgent, CodeGeneratorAgent, ValidatorAgent
from src.utils.context_manager import ContextManager, create_modification_outline
from src.utils.procedure_modifier import modify_procedure_from_ddl
from src.utils.snowflake_client import SnowflakeClient


class Orchestrator:
    """Coordinates the multi-agent workflow for schema changes."""

    def __init__(self, change_request_id: str = None):
        """Initialize the orchestrator.

        Args:
            change_request_id: Optional CR/ticket ID for tracking
        """
        self.change_request_id = change_request_id or f"CR-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        self.context_manager = ContextManager()

        # State tracking
        self.state = {
            "phase": "init",
            "discovery_results": None,
            "analysis_results": None,
            "generated_code": None,
            "validation_results": None,
            "approvals": {}
        }

        # Output directory
        self.output_dir = project_root / "generated_code"
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def run_full_workflow(
        self,
        new_columns: List[Dict],
        target_procedure: str = "SP_PROCESS_CLAIMS",
        target_tables: List[str] = None,
        auto_approve: bool = False
    ) -> Dict[str, Any]:
        """Run the complete workflow with human checkpoints.

        Args:
            new_columns: List of new column definitions
            target_procedure: Procedure to modify
            target_tables: Tables needing ALTER statements
            auto_approve: Skip approval prompts (for testing)

        Returns:
            Complete workflow results
        """
        if target_tables is None:
            target_tables = ["STAGE.CLAIMS", "DOMAIN.CLAIMS"]

        print("\n" + "=" * 70)
        print(f"DE AGENT ORCHESTRATOR - {self.change_request_id}")
        print("=" * 70)
        print(f"\nTarget: {target_procedure}")
        print(f"Tables: {', '.join(target_tables)}")
        print(f"New columns: {len(new_columns)}")
        for col in new_columns:
            print(f"  - {col['name']} ({col['type']})")

        results = {
            "change_request_id": self.change_request_id,
            "status": "in_progress",
            "phases": {}
        }

        try:
            # Phase 1: Discovery
            print("\n" + "-" * 70)
            print("PHASE 1: DISCOVERY")
            print("-" * 70)
            self.state["phase"] = "discovery"

            discovery_results = self._run_discovery()
            results["phases"]["discovery"] = discovery_results

            if not auto_approve:
                if not self._get_approval("discovery", discovery_results):
                    results["status"] = "cancelled"
                    results["cancelled_at"] = "discovery"
                    return results

            # Phase 2: Analysis
            print("\n" + "-" * 70)
            print("PHASE 2: ANALYSIS")
            print("-" * 70)
            self.state["phase"] = "analysis"

            analysis_results = self._run_analysis(target_procedure, new_columns)
            results["phases"]["analysis"] = analysis_results
            self.state["analysis_results"] = analysis_results

            # Show modification outline
            outline = create_modification_outline(analysis_results, new_columns)
            print(outline)

            if not auto_approve:
                if not self._get_approval("analysis", analysis_results):
                    results["status"] = "cancelled"
                    results["cancelled_at"] = "analysis"
                    return results

            # Phase 3: Code Generation
            print("\n" + "-" * 70)
            print("PHASE 3: CODE GENERATION")
            print("-" * 70)
            self.state["phase"] = "code_generation"

            generated_code = self._run_code_generation(
                target_procedure,
                target_tables,
                new_columns,
                analysis_results
            )
            results["phases"]["code_generation"] = generated_code
            self.state["generated_code"] = generated_code

            if not auto_approve:
                if not self._get_approval("code_generation", generated_code):
                    results["status"] = "cancelled"
                    results["cancelled_at"] = "code_generation"
                    return results

            # Phase 4: Validation
            print("\n" + "-" * 70)
            print("PHASE 4: VALIDATION")
            print("-" * 70)
            self.state["phase"] = "validation"

            validation_results = self._run_validation(generated_code)
            results["phases"]["validation"] = validation_results
            self.state["validation_results"] = validation_results

            if not auto_approve:
                if not self._get_approval("validation", validation_results):
                    results["status"] = "cancelled"
                    results["cancelled_at"] = "validation"
                    return results

            # Phase 5: Output
            print("\n" + "-" * 70)
            print("PHASE 5: OUTPUT")
            print("-" * 70)
            self.state["phase"] = "output"

            output_paths = self._save_outputs(generated_code)
            results["phases"]["output"] = output_paths

            results["status"] = "completed"
            self._print_summary(results)

        except Exception as e:
            results["status"] = "error"
            results["error"] = str(e)
            print(f"\nERROR: {e}")
            import traceback
            traceback.print_exc()

        return results

    def _run_discovery(self) -> Dict:
        """Run the discovery phase."""
        print("\nInitializing Discovery Agent...")

        try:
            agent = DiscoveryAgent()

            # Use the default query which discovers the full pipeline
            result = agent.discover_pipeline()

            # Extract summary info from the result
            discovery_text = result.get("discovery_result", "")

            print(f"\nDiscovery completed:")
            print(f"  Result length: {len(discovery_text)} characters")

            self.state["discovery_results"] = result
            return result

        except Exception as e:
            print(f"Discovery error: {e}")
            return {"error": str(e)}

    def _run_analysis(self, procedure_name: str, new_columns: List[Dict]) -> Dict:
        """Run the analysis phase."""
        print(f"\nAnalyzing {procedure_name}...")

        try:
            agent = AnalysisAgent()
            result = agent.analyze_procedure_impact(procedure_name, new_columns)

            # Parse complexity if available
            complexity = "unknown"
            if "result" in result:
                result_text = result["result"]
                if "HIGH" in result_text.upper():
                    complexity = "complex"
                elif "MEDIUM" in result_text.upper():
                    complexity = "medium"
                else:
                    complexity = "simple"

            result["complexity_assessment"] = complexity
            result["procedure"] = procedure_name
            result["new_columns"] = new_columns

            print(f"\nAnalysis completed:")
            print(f"  Complexity: {complexity.upper()}")

            return result

        except Exception as e:
            print(f"Analysis error: {e}")
            return {"error": str(e)}

    def _run_code_generation(
        self,
        procedure_name: str,
        tables: List[str],
        new_columns: List[Dict],
        analysis_results: Dict
    ) -> Dict:
        """Run the code generation phase."""
        generated = {
            "alter_statements": None,
            "modified_procedure": None,
            "files": {}
        }

        try:
            # Step 1: Generate ALTER TABLE statements
            print("\nGenerating ALTER TABLE statements...")
            agent = CodeGeneratorAgent()
            alter_result = agent.generate_alter_statements(tables, new_columns)
            generated["alter_statements"] = alter_result

            if "sql" in alter_result:
                generated["files"]["alter_tables.sql"] = alter_result["sql"]
                print(f"  Generated ALTER statements: {len(alter_result['sql'])} chars")

            # Step 2: Modify the stored procedure using sectional approach
            print(f"\nModifying {procedure_name} using sectional approach...")

            # Get the original DDL
            with SnowflakeClient() as client:
                original_ddl = client.fetch_ddl(
                    object_type="PROCEDURE",
                    object_name=f"{procedure_name}(VARCHAR)",
                    schema="DOMAIN",
                    database="DE_AGENT_DEMO"
                )

            if original_ddl and not original_ddl.startswith("-- Error"):
                line_count = len(original_ddl.split('\n'))
                complexity = analysis_results.get("complexity_assessment", "medium")

                # Select strategy
                strategy = self.context_manager.select_modification_strategy(line_count, complexity)
                print(f"  Original: {line_count} lines")
                print(f"  Complexity: {complexity}")
                print(f"  Strategy: {strategy}")

                # Apply modifications using procedure_modifier
                mod_result = modify_procedure_from_ddl(
                    original_ddl=original_ddl,
                    new_columns=new_columns,
                    change_request_id=self.change_request_id
                )

                generated["modified_procedure"] = mod_result
                generated["files"]["sp_process_claims_v2.sql"] = mod_result["modified_ddl"]

                print(f"  Modified: {mod_result['new_lines']} lines")
                print(f"  Lines added: {mod_result['lines_added']}")
                print(f"  Modifications: {mod_result['modifications_count']}")
            else:
                print(f"  ERROR: Could not fetch procedure DDL")
                generated["error"] = "Could not fetch procedure DDL"

            return generated

        except Exception as e:
            print(f"Code generation error: {e}")
            import traceback
            traceback.print_exc()
            return {"error": str(e)}

    def _run_validation(self, generated_code: Dict) -> Dict:
        """Run the validation phase."""
        print("\nValidating generated code...")

        try:
            agent = ValidatorAgent()

            # Get files to validate
            files = generated_code.get("files", {})
            if not files:
                return {"status": "skip", "reason": "No files to validate"}

            # Quick validation
            results = {"files": {}, "overall_status": "PASS"}

            for filename, content in files.items():
                print(f"\n  Validating {filename}...")

                # Basic syntax check
                validation = agent.quick_validate(content[:5000])  # First 5K chars
                results["files"][filename] = {
                    "chars": len(content),
                    "lines": len(content.split('\n')),
                    "validation": validation
                }

                if "error" in str(validation).lower():
                    results["overall_status"] = "WARN"

            print(f"\nValidation status: {results['overall_status']}")
            return results

        except Exception as e:
            print(f"Validation error: {e}")
            return {"error": str(e), "overall_status": "ERROR"}

    def _save_outputs(self, generated_code: Dict) -> Dict:
        """Save generated files to disk."""
        output_paths = {}

        files = generated_code.get("files", {})

        for filename, content in files.items():
            # Determine subdirectory
            if "alter" in filename.lower():
                subdir = self.output_dir / "ddl"
            elif "procedure" in filename.lower() or filename.endswith("_v2.sql"):
                subdir = self.output_dir / "procedures"
            else:
                subdir = self.output_dir / "other"

            subdir.mkdir(parents=True, exist_ok=True)
            filepath = subdir / filename

            with open(filepath, 'w') as f:
                f.write(content)

            output_paths[filename] = str(filepath)
            print(f"  Saved: {filepath}")

        # Save workflow summary
        summary_file = self.output_dir / f"workflow_summary_{self.change_request_id}.json"
        summary = {
            "change_request_id": self.change_request_id,
            "timestamp": datetime.now().isoformat(),
            "files_generated": list(output_paths.keys()),
            "state": self.state
        }

        with open(summary_file, 'w') as f:
            json.dump(summary, f, indent=2, default=str)

        output_paths["summary"] = str(summary_file)
        print(f"  Saved: {summary_file}")

        return output_paths

    def _get_approval(self, phase: str, results: Dict) -> bool:
        """Get human approval to continue."""
        print(f"\n{'=' * 50}")
        print(f"APPROVAL CHECKPOINT: {phase.upper()}")
        print(f"{'=' * 50}")

        while True:
            response = input("\nProceed to next phase? [y]es / [n]o / [d]etails: ").strip().lower()

            if response in ['y', 'yes']:
                self.state["approvals"][phase] = {
                    "approved": True,
                    "timestamp": datetime.now().isoformat()
                }
                return True
            elif response in ['n', 'no']:
                self.state["approvals"][phase] = {
                    "approved": False,
                    "timestamp": datetime.now().isoformat()
                }
                print("\nWorkflow cancelled by user.")
                return False
            elif response in ['d', 'details']:
                print("\nPhase Results:")
                print("-" * 40)
                print(json.dumps(results, indent=2, default=str)[:3000])
                if len(str(results)) > 3000:
                    print("\n... [truncated]")
            else:
                print("Please enter 'y', 'n', or 'd'")

    def _print_summary(self, results: Dict):
        """Print final workflow summary."""
        print("\n" + "=" * 70)
        print("WORKFLOW COMPLETE")
        print("=" * 70)

        print(f"\nChange Request: {self.change_request_id}")
        print(f"Status: {results['status'].upper()}")

        if "output" in results.get("phases", {}):
            print("\nGenerated Files:")
            for filename, path in results["phases"]["output"].items():
                print(f"  - {filename}: {path}")

        print("\n" + "=" * 70)


def run_demo():
    """Run a demo of the full workflow."""

    # Define the new columns to add
    new_columns = [
        {
            "name": "telematics_data",
            "type": "VARIANT",
            "description": "JSON data from vehicle telematics",
            "transformation": "Parse JSON to extract safety_score and harsh_braking_count"
        },
        {
            "name": "prior_claims_count",
            "type": "NUMBER(10,0)",
            "description": "Count of customer's previous claims",
            "transformation": "Pass through with validation >= 0"
        },
        {
            "name": "assigned_investigator_id",
            "type": "VARCHAR(50)",
            "description": "FK to investigators table",
            "transformation": "Auto-assign if fraud_flag=TRUE and amount > $100K"
        }
    ]

    # Create orchestrator
    orchestrator = Orchestrator(change_request_id="CR-2024-001")

    # Run the workflow
    results = orchestrator.run_full_workflow(
        new_columns=new_columns,
        target_procedure="SP_PROCESS_CLAIMS",
        target_tables=["STAGE.CLAIMS", "DOMAIN.CLAIMS"],
        auto_approve=False  # Set to True to skip approval prompts
    )

    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="DE Agent Orchestrator")
    parser.add_argument("--auto", action="store_true", help="Auto-approve all phases")
    parser.add_argument("--cr", type=str, help="Change request ID")
    args = parser.parse_args()

    new_columns = [
        {
            "name": "telematics_data",
            "type": "VARIANT",
            "description": "JSON data from vehicle telematics",
            "transformation": "Parse JSON to extract safety_score and harsh_braking_count"
        },
        {
            "name": "prior_claims_count",
            "type": "NUMBER(10,0)",
            "description": "Count of customer's previous claims",
            "transformation": "Pass through with validation >= 0"
        },
        {
            "name": "assigned_investigator_id",
            "type": "VARCHAR(50)",
            "description": "FK to investigators table",
            "transformation": "Auto-assign if fraud_flag=TRUE and amount > $100K"
        }
    ]

    orchestrator = Orchestrator(change_request_id=args.cr)
    results = orchestrator.run_full_workflow(
        new_columns=new_columns,
        auto_approve=args.auto
    )
