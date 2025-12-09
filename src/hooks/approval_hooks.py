"""
Approval Hooks - Strands hooks for human-in-the-loop approval workflows.

These hooks implement the Strands pattern for pausing agent execution
to get user approval before proceeding with critical operations.

Usage:
    from src.hooks import ApprovalHook, PhaseApprovalHook

    # Create an agent with approval hook
    approval_hook = PhaseApprovalHook(phases_requiring_approval=["code_generation", "pr_creation"])

    agent = Agent(
        model=model,
        tools=tools,
        hooks=[approval_hook]
    )

    # Handle interrupts in your code
    try:
        result = agent("Generate SQL for the mapping document")
    except ApprovalInterrupt as e:
        # Get user approval
        if get_user_approval(e.phase, e.summary):
            # Resume agent
            result = agent()  # Empty call resumes from where it left off
        else:
            print("User cancelled")
"""

import sys
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Callable
from enum import Enum

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands.hooks import (
    HookProvider,
    HookRegistry,
    BeforeToolCallEvent,
    AfterToolCallEvent,
    BeforeModelCallEvent,
    AfterModelCallEvent,
    BeforeInvocationEvent,
    AfterInvocationEvent,
)
from strands.interrupt import Interrupt, InterruptException


class ApprovalPhase(Enum):
    """Phases that may require approval."""
    ALIGNMENT = "alignment"
    VALIDATION = "validation"
    CODE_GENERATION = "code_generation"
    PR_CREATION = "pr_creation"


@dataclass
class ApprovalInterrupt(Interrupt):
    """Interrupt raised when user approval is needed.

    This interrupt pauses the agent execution and provides
    context about what needs approval.
    """
    # All fields must have defaults because parent Interrupt has fields with defaults
    phase: str = ""
    summary: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    requires_approval: bool = True

    def __str__(self) -> str:
        return f"ApprovalInterrupt(phase={self.phase}, summary={self.summary})"


class ApprovalHook(HookProvider):
    """Base hook for implementing approval workflows.

    This hook can be attached to an agent to intercept tool calls
    and request approval before executing sensitive operations.
    """

    def __init__(
        self,
        tools_requiring_approval: Optional[List[str]] = None,
        auto_approve: bool = False,
        approval_callback: Optional[Callable[[str, Dict], bool]] = None
    ):
        """Initialize the approval hook.

        Args:
            tools_requiring_approval: List of tool names that require approval
            auto_approve: If True, automatically approve all requests
            approval_callback: Optional callback function for getting approval
                              Should return True to approve, False to deny
        """
        self.tools_requiring_approval = tools_requiring_approval or []
        self.auto_approve = auto_approve
        self.approval_callback = approval_callback

    def register_hooks(self, registry: HookRegistry) -> None:
        """Register hook callbacks with the registry.

        Args:
            registry: The Strands hook registry
        """
        registry.add_callback(BeforeToolCallEvent, self._before_tool_call)
        registry.add_callback(AfterToolCallEvent, self._after_tool_call)

    def _before_tool_call(self, event: BeforeToolCallEvent) -> None:
        """Called before a tool is executed.

        Args:
            event: The BeforeToolCallEvent with tool details
        """
        if event.selected_tool is None:
            return

        tool_name = event.selected_tool.tool_name

        # Check if this tool requires approval
        if tool_name in self.tools_requiring_approval:
            if self.auto_approve:
                print(f"  [AUTO-APPROVED] Tool: {tool_name}")
                return

            # Get tool input for context
            tool_input = event.tool_use.input if event.tool_use else {}

            # If we have a callback, use it
            if self.approval_callback:
                approved = self.approval_callback(tool_name, tool_input)
                if not approved:
                    event.cancel_tool = f"User denied approval for tool: {tool_name}"
                return

            # Otherwise, raise an interrupt for manual handling
            event.interrupt(
                name="tool_approval",
                reason=f"Tool '{tool_name}' requires approval",
                response=ApprovalInterrupt(
                    phase="tool_execution",
                    summary=f"Approve execution of '{tool_name}'?",
                    details={"tool_name": tool_name, "input": tool_input}
                )
            )

    def _after_tool_call(self, event: AfterToolCallEvent) -> None:
        """Called after a tool is executed.

        Args:
            event: The AfterToolCallEvent with results
        """
        # Can be used for logging or audit
        pass


class PhaseApprovalHook(HookProvider):
    """Hook for phase-based approval in multi-agent workflows.

    This hook tracks workflow phases and requests approval
    at designated checkpoints.
    """

    def __init__(
        self,
        phases_requiring_approval: Optional[List[str]] = None,
        auto_approve: bool = False,
        approval_callback: Optional[Callable[[str, str, Dict], bool]] = None,
        on_phase_complete: Optional[Callable[[str, Dict], None]] = None
    ):
        """Initialize the phase approval hook.

        Args:
            phases_requiring_approval: List of phase names requiring approval
            auto_approve: If True, automatically approve all phases
            approval_callback: Callback(phase, summary, details) -> bool
            on_phase_complete: Callback when a phase completes
        """
        self.phases_requiring_approval = phases_requiring_approval or [
            "alignment",
            "validation",
            "code_generation",
            "pr_creation"
        ]
        self.auto_approve = auto_approve
        self.approval_callback = approval_callback
        self.on_phase_complete = on_phase_complete

        # State tracking
        self.current_phase: Optional[str] = None
        self.phase_results: Dict[str, Any] = {}
        self.approvals: Dict[str, bool] = {}

    def register_hooks(self, registry: HookRegistry) -> None:
        """Register hook callbacks.

        Args:
            registry: The Strands hook registry
        """
        registry.add_callback(BeforeInvocationEvent, self._before_invocation)
        registry.add_callback(AfterInvocationEvent, self._after_invocation)
        registry.add_callback(BeforeToolCallEvent, self._before_tool_call)
        registry.add_callback(AfterToolCallEvent, self._after_tool_call)

    def set_phase(self, phase: str) -> None:
        """Set the current workflow phase.

        Args:
            phase: Phase name (e.g., "alignment", "validation")
        """
        self.current_phase = phase
        print(f"\n{'='*60}")
        print(f"PHASE: {phase.upper()}")
        print(f"{'='*60}")

    def request_approval(
        self,
        phase: str,
        summary: str,
        details: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Request approval for a phase.

        Args:
            phase: Phase name
            summary: Human-readable summary
            details: Additional details

        Returns:
            True if approved, False otherwise
        """
        if self.auto_approve:
            print(f"\n  [AUTO-APPROVED] Phase: {phase}")
            self.approvals[phase] = True
            return True

        if self.approval_callback:
            approved = self.approval_callback(phase, summary, details or {})
            self.approvals[phase] = approved
            return approved

        # Interactive approval
        print(f"\n{'='*50}")
        print(f"APPROVAL REQUIRED: {phase.upper()}")
        print(f"{'='*50}")
        print(f"\n{summary}")

        if details:
            print("\nDetails:")
            for key, value in details.items():
                if isinstance(value, list):
                    print(f"  {key}:")
                    for item in value[:5]:
                        print(f"    - {item}")
                    if len(value) > 5:
                        print(f"    ... and {len(value) - 5} more")
                else:
                    print(f"  {key}: {value}")

        while True:
            response = input("\nApprove and continue? [y]es / [n]o / [d]etails: ").strip().lower()

            if response in ['y', 'yes']:
                self.approvals[phase] = True
                return True
            elif response in ['n', 'no']:
                self.approvals[phase] = False
                return False
            elif response in ['d', 'details']:
                print("\nFull details:")
                import json
                print(json.dumps(details or {}, indent=2, default=str))
            else:
                print("Please enter 'y', 'n', or 'd'")

    def _before_invocation(self, event: BeforeInvocationEvent) -> None:
        """Called before agent invocation.

        Args:
            event: The event object
        """
        pass

    def _after_invocation(self, event: AfterInvocationEvent) -> None:
        """Called after agent invocation.

        Args:
            event: The event object
        """
        if self.current_phase and self.on_phase_complete:
            self.on_phase_complete(self.current_phase, self.phase_results.get(self.current_phase, {}))

    def _before_tool_call(self, event: BeforeToolCallEvent) -> None:
        """Called before a tool executes.

        Args:
            event: The tool call event
        """
        # Track which tools are called in each phase
        if event.selected_tool and self.current_phase:
            tool_name = event.selected_tool.tool_name
            if self.current_phase not in self.phase_results:
                self.phase_results[self.current_phase] = {"tools_called": []}
            self.phase_results[self.current_phase]["tools_called"].append(tool_name)

    def _after_tool_call(self, event: AfterToolCallEvent) -> None:
        """Called after a tool executes.

        Args:
            event: The tool call event
        """
        pass


def create_approval_hook(
    auto_approve: bool = False,
    phases: Optional[List[str]] = None,
    callback: Optional[Callable] = None
) -> PhaseApprovalHook:
    """Factory function to create an approval hook.

    Args:
        auto_approve: Skip all approval prompts
        phases: Phases requiring approval (default: all major phases)
        callback: Custom approval callback

    Returns:
        Configured PhaseApprovalHook instance
    """
    return PhaseApprovalHook(
        phases_requiring_approval=phases,
        auto_approve=auto_approve,
        approval_callback=callback
    )


# Pre-built approval configurations
DEFAULT_APPROVAL_PHASES = [
    "alignment",
    "validation",
    "code_generation",
    "pr_creation"
]

MINIMAL_APPROVAL_PHASES = [
    "code_generation",
    "pr_creation"
]

# Tool names that typically require approval
SENSITIVE_TOOLS = [
    "execute_snowflake_ddl",
    "create_git_branch",
    "create_pull_request",
    "push_to_remote",
    "delete_files",
    "modify_procedure",
]
