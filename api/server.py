"""
FastAPI Backend for DE Agent

Provides REST API endpoints for the Streamlit UI to interact with the DE Agent.
Supports:
- Uploading mapping documents
- Running the workflow with phase-by-phase control
- Human-in-the-loop approval via API
- Streaming progress updates via SSE
"""

import json
import asyncio
import uuid
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field, asdict
from enum import Enum
import sys

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import uvicorn


# =============================================================================
# Data Models
# =============================================================================

class WorkflowPhase(str, Enum):
    PENDING = "pending"
    ALIGNMENT = "alignment"
    VALIDATION = "validation"
    CODE_GENERATION = "code_generation"
    PR_CREATION = "pr_creation"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    AWAITING_APPROVAL = "awaiting_approval"


class PhaseStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class PhaseResult:
    phase: str
    status: PhaseStatus
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    summary: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    requires_approval: bool = False


@dataclass
class WorkflowSession:
    session_id: str
    change_request_id: str
    created_at: str
    current_phase: WorkflowPhase = WorkflowPhase.PENDING
    mapping_content: Optional[Dict] = None
    phases: Dict[str, PhaseResult] = field(default_factory=dict)
    generated_files: List[Dict] = field(default_factory=list)
    pr_url: Optional[str] = None
    error_message: Optional[str] = None
    logs: List[str] = field(default_factory=list)


# Request/Response Models
class StartWorkflowRequest(BaseModel):
    mapping_content: Dict[str, Any]
    change_request_id: Optional[str] = None
    auto_approve: bool = False


class ApprovalRequest(BaseModel):
    approved: bool
    comment: Optional[str] = None


class WorkflowStatusResponse(BaseModel):
    session_id: str
    change_request_id: str
    current_phase: str
    phases: Dict[str, Any]
    generated_files: List[Dict]
    pr_url: Optional[str]
    error_message: Optional[str]
    logs: List[str]


# =============================================================================
# Session Store
# =============================================================================

class SessionStore:
    """In-memory session store for workflow sessions."""

    def __init__(self):
        self.sessions: Dict[str, WorkflowSession] = {}
        self.approval_events: Dict[str, asyncio.Event] = {}
        self.approval_results: Dict[str, bool] = {}

    def create_session(self, mapping_content: Dict, change_request_id: Optional[str] = None) -> WorkflowSession:
        session_id = str(uuid.uuid4())[:8]
        cr_id = change_request_id or f"CR-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

        session = WorkflowSession(
            session_id=session_id,
            change_request_id=cr_id,
            created_at=datetime.now().isoformat(),
            mapping_content=mapping_content,
            phases={
                "alignment": PhaseResult(phase="alignment", status=PhaseStatus.PENDING, requires_approval=True),
                "validation": PhaseResult(phase="validation", status=PhaseStatus.PENDING, requires_approval=True),
                "code_generation": PhaseResult(phase="code_generation", status=PhaseStatus.PENDING, requires_approval=True),
                "pr_creation": PhaseResult(phase="pr_creation", status=PhaseStatus.PENDING, requires_approval=True),
            }
        )

        self.sessions[session_id] = session
        self.approval_events[session_id] = asyncio.Event()
        return session

    def get_session(self, session_id: str) -> Optional[WorkflowSession]:
        return self.sessions.get(session_id)

    def update_phase(self, session_id: str, phase: str, **kwargs):
        session = self.sessions.get(session_id)
        if session and phase in session.phases:
            phase_result = session.phases[phase]
            for key, value in kwargs.items():
                if hasattr(phase_result, key):
                    setattr(phase_result, key, value)

    def add_log(self, session_id: str, message: str):
        session = self.sessions.get(session_id)
        if session:
            timestamp = datetime.now().strftime("%H:%M:%S")
            session.logs.append(f"[{timestamp}] {message}")

    async def wait_for_approval(self, session_id: str, timeout: float = 300) -> bool:
        """Wait for user approval with timeout."""
        event = self.approval_events.get(session_id)
        if not event:
            return False

        event.clear()
        try:
            await asyncio.wait_for(event.wait(), timeout=timeout)
            return self.approval_results.get(session_id, False)
        except asyncio.TimeoutError:
            return False

    def submit_approval(self, session_id: str, approved: bool):
        """Submit approval decision."""
        self.approval_results[session_id] = approved
        event = self.approval_events.get(session_id)
        if event:
            event.set()


# Global session store
store = SessionStore()


# =============================================================================
# FastAPI App
# =============================================================================

app = FastAPI(
    title="DE Agent API",
    description="API for Data Engineering Schema Change Automation Agent",
    version="1.0.0"
)

# CORS for Streamlit
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# Workflow Runner
# =============================================================================

async def run_workflow(session_id: str, auto_approve: bool = False):
    """Run the DE Agent workflow with phase-by-phase control."""

    session = store.get_session(session_id)
    if not session:
        return

    store.add_log(session_id, f"Starting workflow for {session.change_request_id}")

    try:
        # Import orchestrator here to avoid circular imports
        from src.agents.orchestrator_agent import OrchestratorAgent
        from src.models.agent_contracts import AlignmentResult, ValidationResult, SchemaDesignResult

        # Create orchestrator with custom approval callback
        def approval_callback(phase: str, summary: str, details: Dict) -> bool:
            if auto_approve:
                store.add_log(session_id, f"Auto-approving phase: {phase}")
                return True

            # Update phase to awaiting approval
            store.update_phase(session_id, phase,
                status=PhaseStatus.AWAITING_APPROVAL,
                summary=summary,
                details=details
            )
            session.current_phase = WorkflowPhase.AWAITING_APPROVAL
            store.add_log(session_id, f"Awaiting approval for phase: {phase}")

            # Wait for approval (blocking in sync context)
            # Note: This is a simplified version - in production you'd use proper async
            import time
            timeout = 300  # 5 minutes
            start = time.time()
            while time.time() - start < timeout:
                if store.approval_results.get(session_id) is not None:
                    approved = store.approval_results.pop(session_id)
                    if approved:
                        store.update_phase(session_id, phase, status=PhaseStatus.APPROVED)
                        store.add_log(session_id, f"Phase {phase} approved")
                    else:
                        store.update_phase(session_id, phase, status=PhaseStatus.REJECTED)
                        store.add_log(session_id, f"Phase {phase} rejected")
                    return approved
                time.sleep(0.5)

            store.add_log(session_id, f"Approval timeout for phase: {phase}")
            return False

        orchestrator = OrchestratorAgent(
            change_request_id=session.change_request_id,
            auto_approve=auto_approve,
            approval_callback=approval_callback
        )

        # =====================================================================
        # PHASE 1: ALIGNMENT
        # =====================================================================
        session.current_phase = WorkflowPhase.ALIGNMENT
        store.update_phase(session_id, "alignment",
            status=PhaseStatus.RUNNING,
            started_at=datetime.now().isoformat()
        )
        store.add_log(session_id, "Starting Alignment phase...")

        alignment_result = orchestrator._run_alignment_phase(
            file_path=None,
            mapping_content=session.mapping_content
        )

        store.update_phase(session_id, "alignment",
            status=PhaseStatus.COMPLETED if alignment_result.success else PhaseStatus.FAILED,
            completed_at=datetime.now().isoformat(),
            summary=f"Intent: {alignment_result.intent.value if alignment_result.intent else 'Unknown'}, Columns: {len(alignment_result.columns)}",
            details={
                "intent": alignment_result.intent.value if alignment_result.intent else None,
                "columns": [c.name for c in alignment_result.columns],
                "business_rules": len(alignment_result.business_rules),
                "needs_clarification": alignment_result.needs_clarification
            }
        )

        if not alignment_result.success:
            session.current_phase = WorkflowPhase.FAILED
            session.error_message = "Alignment phase failed"
            return

        # Request approval for alignment
        if not auto_approve:
            store.update_phase(session_id, "alignment",
                status=PhaseStatus.AWAITING_APPROVAL,
                requires_approval=True
            )
            session.current_phase = WorkflowPhase.AWAITING_APPROVAL
            store.add_log(session_id, "Awaiting approval for Alignment phase...")

            # Wait for approval
            import time
            timeout = 300
            start = time.time()
            while time.time() - start < timeout:
                if store.approval_results.get(session_id) is not None:
                    approved = store.approval_results.pop(session_id)
                    if not approved:
                        session.current_phase = WorkflowPhase.CANCELLED
                        store.update_phase(session_id, "alignment", status=PhaseStatus.REJECTED)
                        store.add_log(session_id, "Workflow cancelled at Alignment phase")
                        return
                    store.update_phase(session_id, "alignment", status=PhaseStatus.APPROVED)
                    break
                time.sleep(0.5)

        store.add_log(session_id, "Alignment phase completed")

        # =====================================================================
        # PHASE 2: VALIDATION
        # =====================================================================
        session.current_phase = WorkflowPhase.VALIDATION
        store.update_phase(session_id, "validation",
            status=PhaseStatus.RUNNING,
            started_at=datetime.now().isoformat()
        )
        store.add_log(session_id, "Starting Validation phase...")

        validation_result = orchestrator._run_validation_phase(alignment_result)

        store.update_phase(session_id, "validation",
            status=PhaseStatus.COMPLETED if validation_result.can_proceed else PhaseStatus.FAILED,
            completed_at=datetime.now().isoformat(),
            summary=f"Checks: {validation_result.passed_checks}/{validation_result.total_checks} passed",
            details={
                "tables_validated": validation_result.tables_validated,
                "tables_missing": validation_result.tables_missing,
                "can_proceed": validation_result.can_proceed
            }
        )

        # Request approval for validation
        if not auto_approve:
            store.update_phase(session_id, "validation",
                status=PhaseStatus.AWAITING_APPROVAL,
                requires_approval=True
            )
            session.current_phase = WorkflowPhase.AWAITING_APPROVAL
            store.add_log(session_id, "Awaiting approval for Validation phase...")

            import time
            timeout = 300
            start = time.time()
            while time.time() - start < timeout:
                if store.approval_results.get(session_id) is not None:
                    approved = store.approval_results.pop(session_id)
                    if not approved:
                        session.current_phase = WorkflowPhase.CANCELLED
                        store.update_phase(session_id, "validation", status=PhaseStatus.REJECTED)
                        store.add_log(session_id, "Workflow cancelled at Validation phase")
                        return
                    store.update_phase(session_id, "validation", status=PhaseStatus.APPROVED)
                    break
                time.sleep(0.5)

        store.add_log(session_id, "Validation phase completed")

        # =====================================================================
        # PHASE 3: CODE GENERATION
        # =====================================================================
        session.current_phase = WorkflowPhase.CODE_GENERATION
        store.update_phase(session_id, "code_generation",
            status=PhaseStatus.RUNNING,
            started_at=datetime.now().isoformat()
        )
        store.add_log(session_id, "Starting Code Generation phase...")

        schema_result = orchestrator._run_schema_design_phase(alignment_result)

        # Store generated files
        for f in schema_result.files:
            session.generated_files.append({
                "filename": f.filename,
                "filepath": f.filepath,
                "file_type": f.file_type,
                "description": f.description,
                "line_count": f.line_count,
                "content": f.content[:500] + "..." if len(f.content) > 500 else f.content
            })

        store.update_phase(session_id, "code_generation",
            status=PhaseStatus.COMPLETED if schema_result.success else PhaseStatus.FAILED,
            completed_at=datetime.now().isoformat(),
            summary=f"Generated {len(schema_result.files)} files, {sum(f.line_count for f in schema_result.files)} lines",
            details={
                "files_generated": len(schema_result.files),
                "tables_created": schema_result.tables_created,
                "tables_modified": schema_result.tables_modified,
                "procedures_created": schema_result.procedures_created,
                "procedures_modified": schema_result.procedures_modified,
                "tasks_created": schema_result.tasks_created
            }
        )

        if not schema_result.success:
            session.current_phase = WorkflowPhase.FAILED
            session.error_message = "Code generation phase failed"
            return

        # Request approval for code generation
        if not auto_approve:
            store.update_phase(session_id, "code_generation",
                status=PhaseStatus.AWAITING_APPROVAL,
                requires_approval=True
            )
            session.current_phase = WorkflowPhase.AWAITING_APPROVAL
            store.add_log(session_id, "Awaiting approval for Code Generation phase...")

            import time
            timeout = 300
            start = time.time()
            while time.time() - start < timeout:
                if store.approval_results.get(session_id) is not None:
                    approved = store.approval_results.pop(session_id)
                    if not approved:
                        session.current_phase = WorkflowPhase.CANCELLED
                        store.update_phase(session_id, "code_generation", status=PhaseStatus.REJECTED)
                        store.add_log(session_id, "Workflow cancelled at Code Generation phase")
                        return
                    store.update_phase(session_id, "code_generation", status=PhaseStatus.APPROVED)
                    break
                time.sleep(0.5)

        store.add_log(session_id, "Code Generation phase completed")

        # =====================================================================
        # PHASE 4: PR CREATION
        # =====================================================================
        session.current_phase = WorkflowPhase.PR_CREATION
        store.update_phase(session_id, "pr_creation",
            status=PhaseStatus.RUNNING,
            started_at=datetime.now().isoformat()
        )
        store.add_log(session_id, "Starting PR Creation phase...")

        # Request approval before PR creation
        if not auto_approve:
            store.update_phase(session_id, "pr_creation",
                status=PhaseStatus.AWAITING_APPROVAL,
                requires_approval=True,
                summary="Ready to create pull request"
            )
            session.current_phase = WorkflowPhase.AWAITING_APPROVAL
            store.add_log(session_id, "Awaiting approval to create PR...")

            import time
            timeout = 300
            start = time.time()
            while time.time() - start < timeout:
                if store.approval_results.get(session_id) is not None:
                    approved = store.approval_results.pop(session_id)
                    if not approved:
                        # Skip PR creation but mark as completed
                        store.update_phase(session_id, "pr_creation",
                            status=PhaseStatus.SKIPPED,
                            completed_at=datetime.now().isoformat(),
                            summary="PR creation skipped by user"
                        )
                        store.add_log(session_id, "PR creation skipped - files saved locally")
                        session.current_phase = WorkflowPhase.COMPLETED
                        return
                    break
                time.sleep(0.5)

        # Create PR
        try:
            pr_result = orchestrator._run_pr_phase(schema_result)
            session.pr_url = pr_result.pr_url

            store.update_phase(session_id, "pr_creation",
                status=PhaseStatus.COMPLETED if pr_result.success else PhaseStatus.FAILED,
                completed_at=datetime.now().isoformat(),
                summary=f"PR created: {pr_result.pr_url}" if pr_result.pr_url else "Files committed locally",
                details={
                    "branch": pr_result.branch_name,
                    "pr_url": pr_result.pr_url,
                    "files_committed": pr_result.files_committed
                }
            )
        except Exception as e:
            store.update_phase(session_id, "pr_creation",
                status=PhaseStatus.FAILED,
                completed_at=datetime.now().isoformat(),
                error=str(e)
            )
            store.add_log(session_id, f"PR creation failed: {e}")

        session.current_phase = WorkflowPhase.COMPLETED
        store.add_log(session_id, "Workflow completed successfully!")

    except Exception as e:
        session.current_phase = WorkflowPhase.FAILED
        session.error_message = str(e)
        store.add_log(session_id, f"Workflow failed: {e}")
        import traceback
        store.add_log(session_id, traceback.format_exc())


# =============================================================================
# API Endpoints
# =============================================================================

@app.get("/")
async def root():
    """Health check endpoint."""
    return {"status": "ok", "service": "DE Agent API", "version": "1.0.0"}


@app.post("/workflow/start")
async def start_workflow(
    request: StartWorkflowRequest,
    background_tasks: BackgroundTasks
):
    """Start a new workflow with a mapping document."""
    import threading

    session = store.create_session(
        mapping_content=request.mapping_content,
        change_request_id=request.change_request_id
    )

    # Run workflow in a separate thread to avoid blocking the event loop
    def run_in_thread():
        import asyncio
        # Create a new event loop for this thread
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(run_workflow(session.session_id, request.auto_approve))
        finally:
            loop.close()

    thread = threading.Thread(target=run_in_thread, daemon=True)
    thread.start()

    return {
        "session_id": session.session_id,
        "change_request_id": session.change_request_id,
        "message": "Workflow started"
    }


@app.post("/workflow/upload")
async def upload_mapping(file: UploadFile = File(...)):
    """Upload a mapping document file."""

    try:
        content = await file.read()
        mapping_content = json.loads(content)

        return {
            "success": True,
            "filename": file.filename,
            "mapping_content": mapping_content
        }
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/workflow/{session_id}/status")
async def get_workflow_status(session_id: str):
    """Get the current status of a workflow."""

    session = store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    return {
        "session_id": session.session_id,
        "change_request_id": session.change_request_id,
        "current_phase": session.current_phase.value,
        "phases": {
            name: {
                "phase": result.phase,
                "status": result.status.value,
                "started_at": result.started_at,
                "completed_at": result.completed_at,
                "summary": result.summary,
                "details": result.details,
                "error": result.error,
                "requires_approval": result.requires_approval
            }
            for name, result in session.phases.items()
        },
        "generated_files": session.generated_files,
        "pr_url": session.pr_url,
        "error_message": session.error_message,
        "logs": session.logs[-50:]  # Last 50 log entries
    }


@app.post("/workflow/{session_id}/approve")
async def approve_phase(session_id: str, request: ApprovalRequest):
    """Submit approval decision for a phase."""

    session = store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    store.submit_approval(session_id, request.approved)
    store.add_log(session_id, f"User {'approved' if request.approved else 'rejected'} phase")

    if request.comment:
        store.add_log(session_id, f"Comment: {request.comment}")

    return {"success": True, "approved": request.approved}


@app.get("/workflow/{session_id}/files")
async def get_generated_files(session_id: str):
    """Get all generated files for a workflow."""

    session = store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"files": session.generated_files}


@app.get("/workflow/{session_id}/file/{filename}")
async def get_file_content(session_id: str, filename: str):
    """Get the full content of a specific generated file."""

    session = store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Find file in generated files
    for f in session.generated_files:
        if f["filename"] == filename:
            # Read full content from disk
            filepath = Path(f["filepath"])
            if filepath.exists():
                return {
                    "filename": filename,
                    "content": filepath.read_text()
                }

    raise HTTPException(status_code=404, detail="File not found")


@app.get("/workflow/{session_id}/logs")
async def get_logs(session_id: str):
    """Get workflow logs."""

    session = store.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"logs": session.logs}


@app.get("/sessions")
async def list_sessions():
    """List all active sessions."""

    return {
        "sessions": [
            {
                "session_id": s.session_id,
                "change_request_id": s.change_request_id,
                "current_phase": s.current_phase.value,
                "created_at": s.created_at
            }
            for s in store.sessions.values()
        ]
    }


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    uvicorn.run(
        "server:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
