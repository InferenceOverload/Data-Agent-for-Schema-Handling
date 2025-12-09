"""
PR Agent - Creates git branches and pull requests with generated code.

This is the final agent in the workflow. It:
1. Creates a feature branch
2. Commits all generated files
3. Pushes to remote
4. Creates a pull request
"""

import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import Agent, tool
from strands.models import BedrockModel

from src.models.agent_contracts import (
    PRResult,
    SchemaDesignResult,
    GeneratedFile,
)


class PRAgent:
    """Agent that creates git branches and pull requests."""

    def __init__(self):
        """Initialize the PR Agent."""

        self.model = BedrockModel(
            model_id="us.anthropic.claude-sonnet-4-20250514-v1:0",
            temperature=0.1,
        )

        self.project_root = project_root

        self.system_prompt = """You are a PR Agent that creates git branches and pull requests.

YOUR ROLE:
You are the final agent in the DE Agent workflow. After the Schema Design Agent generates SQL files,
you commit them and create a pull request for review.

WORKFLOW:
1. Create a feature branch with a descriptive name
2. Add all generated files to git
3. Commit with a clear, conventional commit message
4. Push to remote
5. Create a pull request with detailed description

COMMIT MESSAGE FORMAT:
feat: <short description>

<longer description of changes>

- Item 1
- Item 2

CR: <change_request_id>

PR DESCRIPTION FORMAT:
## Summary
Brief description of what this PR does.

## Changes
- List of tables modified
- List of procedures modified
- List of tasks modified

## Testing
How to test these changes.

## Rollback
How to rollback if needed.

Be thorough but concise. Include all relevant information for reviewers."""

        self.agent = Agent(
            model=self.model,
            tools=[],
            system_prompt=self.system_prompt
        )

    def create_pull_request(
        self,
        schema_result: SchemaDesignResult,
        change_request_id: str,
        description: str = "",
        base_branch: str = "main"
    ) -> PRResult:
        """Create a pull request with the generated code.

        Args:
            schema_result: Result from Schema Design Agent with files
            change_request_id: Change request ID
            description: Description of the changes
            base_branch: Base branch to merge into

        Returns:
            PRResult with PR information
        """
        result = PRResult(success=False)

        try:
            # Step 1: Create branch name
            branch_name = self._create_branch_name(change_request_id, schema_result)
            result.branch_name = branch_name

            # Step 2: Check if we're in a git repo
            if not self._is_git_repo():
                result.errors.append("Not in a git repository")
                return result

            # Step 3: Create and checkout branch
            if not self._create_branch(branch_name):
                result.errors.append(f"Failed to create branch: {branch_name}")
                return result

            # Step 4: Stage files
            files_to_commit = [f.filepath for f in schema_result.files]
            if not self._stage_files(files_to_commit):
                result.errors.append("Failed to stage files")
                return result

            result.files_committed = [f.filename for f in schema_result.files]

            # Step 5: Create commit
            commit_message = self._create_commit_message(
                change_request_id,
                schema_result,
                description
            )
            result.commit_message = commit_message

            commit_sha = self._create_commit(commit_message)
            if not commit_sha:
                result.errors.append("Failed to create commit")
                return result

            result.commit_sha = commit_sha

            # Step 6: Push to remote
            if not self._push_branch(branch_name):
                result.errors.append("Failed to push branch (remote may not be configured)")
                # Don't fail completely - files are committed locally

            # Step 7: Create PR (if gh CLI is available)
            pr_title = f"feat: {description or f'Schema changes for {change_request_id}'}"
            pr_body = self._create_pr_body(change_request_id, schema_result, description)
            result.pr_title = pr_title

            pr_info = self._create_pr(pr_title, pr_body, base_branch)
            if pr_info:
                result.pr_number = pr_info.get("number")
                result.pr_url = pr_info.get("url")

            result.success = True

        except Exception as e:
            result.errors.append(str(e))

        return result

    def _create_branch_name(
        self,
        change_request_id: str,
        schema_result: SchemaDesignResult
    ) -> str:
        """Create a descriptive branch name.

        Args:
            change_request_id: Change request ID
            schema_result: Schema design result

        Returns:
            Branch name string
        """
        # Sanitize CR ID for branch name
        cr_clean = change_request_id.replace(" ", "-").lower()

        # Add timestamp to ensure uniqueness
        timestamp = datetime.now().strftime("%Y%m%d")

        # Determine type of change
        if schema_result.tables_created:
            change_type = "create"
        elif schema_result.procedures_modified:
            change_type = "modify-proc"
        else:
            change_type = "schema-change"

        return f"feature/{change_type}-{cr_clean}-{timestamp}"

    def _is_git_repo(self) -> bool:
        """Check if current directory is a git repository.

        Returns:
            True if in a git repo
        """
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--is-inside-work-tree"],
                capture_output=True,
                text=True,
                cwd=self.project_root
            )
            return result.returncode == 0
        except Exception:
            return False

    def _create_branch(self, branch_name: str) -> bool:
        """Create and checkout a new branch.

        Args:
            branch_name: Name of the branch

        Returns:
            True if successful
        """
        try:
            # First, checkout main/master to ensure clean state
            subprocess.run(
                ["git", "checkout", "main"],
                capture_output=True,
                cwd=self.project_root
            )

            # Create and checkout new branch
            result = subprocess.run(
                ["git", "checkout", "-b", branch_name],
                capture_output=True,
                text=True,
                cwd=self.project_root
            )

            if result.returncode != 0:
                # Branch might already exist, try to checkout
                result = subprocess.run(
                    ["git", "checkout", branch_name],
                    capture_output=True,
                    text=True,
                    cwd=self.project_root
                )

            return result.returncode == 0
        except Exception:
            return False

    def _stage_files(self, file_paths: List[str]) -> bool:
        """Stage files for commit.

        Args:
            file_paths: List of file paths to stage

        Returns:
            True if successful
        """
        try:
            for file_path in file_paths:
                result = subprocess.run(
                    ["git", "add", file_path],
                    capture_output=True,
                    text=True,
                    cwd=self.project_root
                )
                if result.returncode != 0:
                    print(f"Warning: Could not stage {file_path}")

            return True
        except Exception:
            return False

    def _create_commit_message(
        self,
        change_request_id: str,
        schema_result: SchemaDesignResult,
        description: str
    ) -> str:
        """Create a conventional commit message.

        Args:
            change_request_id: Change request ID
            schema_result: Schema design result
            description: Change description

        Returns:
            Commit message string
        """
        # Determine commit type
        if schema_result.tables_created:
            commit_type = "feat"
            short_desc = f"Create new tables for {change_request_id}"
        elif schema_result.procedures_modified:
            commit_type = "feat"
            short_desc = f"Modify procedures for {change_request_id}"
        else:
            commit_type = "feat"
            short_desc = f"Schema changes for {change_request_id}"

        if description:
            short_desc = description

        # Build detailed description
        details = []

        if schema_result.tables_created:
            details.append(f"Tables created: {', '.join(schema_result.tables_created)}")

        if schema_result.tables_modified:
            details.append(f"Tables modified: {', '.join(schema_result.tables_modified)}")

        if schema_result.procedures_created:
            details.append(f"Procedures created: {', '.join(schema_result.procedures_created)}")

        if schema_result.procedures_modified:
            details.append(f"Procedures modified: {', '.join(schema_result.procedures_modified)}")

        if schema_result.tasks_created:
            details.append(f"Tasks created: {', '.join(schema_result.tasks_created)}")

        if schema_result.tasks_modified:
            details.append(f"Tasks modified: {', '.join(schema_result.tasks_modified)}")

        # Build final message
        message = f"{commit_type}: {short_desc}\n\n"

        if details:
            message += "Changes:\n"
            for detail in details:
                message += f"- {detail}\n"

        message += f"\nCR: {change_request_id}"
        message += "\n\n🤖 Generated with DE Agent"

        return message

    def _create_commit(self, message: str) -> Optional[str]:
        """Create a git commit.

        Args:
            message: Commit message

        Returns:
            Commit SHA if successful, None otherwise
        """
        try:
            result = subprocess.run(
                ["git", "commit", "-m", message],
                capture_output=True,
                text=True,
                cwd=self.project_root
            )

            if result.returncode == 0:
                # Get the commit SHA
                sha_result = subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    capture_output=True,
                    text=True,
                    cwd=self.project_root
                )
                return sha_result.stdout.strip()[:8]

            return None
        except Exception:
            return None

    def _push_branch(self, branch_name: str) -> bool:
        """Push branch to remote.

        Args:
            branch_name: Branch name to push

        Returns:
            True if successful
        """
        try:
            result = subprocess.run(
                ["git", "push", "-u", "origin", branch_name],
                capture_output=True,
                text=True,
                cwd=self.project_root
            )
            return result.returncode == 0
        except Exception:
            return False

    def _create_pr_body(
        self,
        change_request_id: str,
        schema_result: SchemaDesignResult,
        description: str
    ) -> str:
        """Create PR body/description.

        Args:
            change_request_id: Change request ID
            schema_result: Schema design result
            description: Change description

        Returns:
            PR body string
        """
        body = f"""## Summary
{description or f'Schema changes for {change_request_id}'}

## Change Request
{change_request_id}

## Changes

### Tables
"""
        if schema_result.tables_created:
            body += f"**Created:** {', '.join(schema_result.tables_created)}\n"
        if schema_result.tables_modified:
            body += f"**Modified:** {', '.join(schema_result.tables_modified)}\n"
        if not schema_result.tables_created and not schema_result.tables_modified:
            body += "No table changes\n"

        body += "\n### Procedures\n"
        if schema_result.procedures_created:
            body += f"**Created:** {', '.join(schema_result.procedures_created)}\n"
        if schema_result.procedures_modified:
            body += f"**Modified:** {', '.join(schema_result.procedures_modified)}\n"
        if not schema_result.procedures_created and not schema_result.procedures_modified:
            body += "No procedure changes\n"

        body += "\n### Tasks\n"
        if schema_result.tasks_created:
            body += f"**Created:** {', '.join(schema_result.tasks_created)}\n"
        if schema_result.tasks_modified:
            body += f"**Modified:** {', '.join(schema_result.tasks_modified)}\n"
        if not schema_result.tasks_created and not schema_result.tasks_modified:
            body += "No task changes\n"

        body += """
## Files

"""
        for f in schema_result.files:
            body += f"- `{f.filename}` - {f.description}\n"

        body += """
## Testing

1. Review the generated DDL statements
2. Deploy to a test environment
3. Run validation queries
4. Test the modified procedures

## Rollback

See `rollback.sql` in generated files (if available), or:
1. Revert DDL changes with DROP COLUMN
2. Restore original procedure from backup

---
🤖 Generated with DE Agent
"""
        return body

    def _create_pr(
        self,
        title: str,
        body: str,
        base_branch: str
    ) -> Optional[Dict[str, any]]:
        """Create a pull request using gh CLI.

        Args:
            title: PR title
            body: PR body
            base_branch: Base branch

        Returns:
            Dict with PR number and URL, or None if failed
        """
        try:
            # Check if gh is available
            check_result = subprocess.run(
                ["gh", "--version"],
                capture_output=True,
                text=True
            )

            if check_result.returncode != 0:
                print("    Note: GitHub CLI (gh) not available - PR not created")
                return None

            # Create PR
            result = subprocess.run(
                [
                    "gh", "pr", "create",
                    "--title", title,
                    "--body", body,
                    "--base", base_branch
                ],
                capture_output=True,
                text=True,
                cwd=self.project_root
            )

            if result.returncode == 0:
                # Parse PR URL from output
                pr_url = result.stdout.strip()
                pr_number = pr_url.split("/")[-1] if "/" in pr_url else None

                return {
                    "url": pr_url,
                    "number": int(pr_number) if pr_number and pr_number.isdigit() else None
                }

            print(f"    Note: PR creation failed - {result.stderr}")
            return None

        except Exception as e:
            print(f"    Note: PR creation failed - {e}")
            return None


# Convenience function
def create_pr(
    schema_result: SchemaDesignResult,
    change_request_id: str,
    description: str = ""
) -> PRResult:
    """Create a pull request with generated code.

    Args:
        schema_result: Schema design result with files
        change_request_id: Change request ID
        description: Optional description

    Returns:
        PRResult
    """
    agent = PRAgent()
    return agent.create_pull_request(
        schema_result=schema_result,
        change_request_id=change_request_id,
        description=description
    )
