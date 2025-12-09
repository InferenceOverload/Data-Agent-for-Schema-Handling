"""
DE Agent - Streamlit UI (Wizard Style)

A clean, step-by-step interface for the Data Engineering Schema Change Automation Agent.
"""

import json
import time
import os
import requests
import streamlit as st
from pathlib import Path
from datetime import datetime

# =============================================================================
# Configuration
# =============================================================================

API_PORT = os.environ.get('DE_AGENT_API_PORT', '8000')
API_BASE_URL = f"http://localhost:{API_PORT}"

# Page config
st.set_page_config(
    page_title="DE Agent",
    page_icon="🔧",
    layout="wide"
)

# =============================================================================
# Styles
# =============================================================================

st.markdown("""
<style>
    .main-title {
        font-size: 2.5rem;
        font-weight: 700;
        color: #1E3A5F;
        margin-bottom: 0;
    }
    .subtitle {
        color: #6B7280;
        margin-bottom: 2rem;
    }
    .step-header {
        background: linear-gradient(90deg, #3B82F6 0%, #1E40AF 100%);
        color: white;
        padding: 1rem 1.5rem;
        border-radius: 0.5rem;
        margin-bottom: 1rem;
    }
    .status-box {
        padding: 1rem;
        border-radius: 0.5rem;
        margin: 1rem 0;
    }
    .status-running {
        background-color: #DBEAFE;
        border-left: 4px solid #3B82F6;
        color: #1E3A8A;
    }
    .status-running b {
        color: #1E40AF;
    }
    .status-done {
        background-color: #D1FAE5;
        border-left: 4px solid #10B981;
        color: #065F46;
    }
    .status-done b {
        color: #047857;
    }
    .status-waiting {
        background-color: #FEF3C7;
        border-left: 4px solid #F59E0B;
        color: #92400E;
    }
    .status-waiting b {
        color: #B45309;
    }
    .status-error {
        background-color: #FEE2E2;
        border-left: 4px solid #EF4444;
        color: #991B1B;
    }
    .status-error b {
        color: #B91C1C;
    }
    .file-card {
        background: #F9FAFB;
        border: 1px solid #E5E7EB;
        border-radius: 0.5rem;
        padding: 1rem;
        margin: 0.5rem 0;
    }
</style>
""", unsafe_allow_html=True)

# =============================================================================
# API Helpers
# =============================================================================

def call_api(endpoint: str, method: str = "GET", data: dict = None, timeout: int = 120):
    """Make API call to backend."""
    url = f"{API_BASE_URL}{endpoint}"
    try:
        if method == "GET":
            response = requests.get(url, timeout=timeout)
        elif method == "POST":
            response = requests.post(url, json=data, timeout=timeout)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.ConnectionError:
        return {"error": "Cannot connect to API. Please ensure the server is running."}
    except requests.exceptions.Timeout:
        return {"error": "Request timed out. The operation is taking longer than expected."}
    except Exception as e:
        return {"error": str(e)}


def check_api_health():
    """Check if API is running."""
    result = call_api("/", timeout=5)
    return "error" not in result

# =============================================================================
# Session State Initialization
# =============================================================================

if "step" not in st.session_state:
    st.session_state.step = 1
if "mapping_content" not in st.session_state:
    st.session_state.mapping_content = None
if "session_id" not in st.session_state:
    st.session_state.session_id = None
if "results" not in st.session_state:
    st.session_state.results = {}

# =============================================================================
# Header
# =============================================================================

col1, col2 = st.columns([3, 1])
with col1:
    st.markdown('<h1 class="main-title">🔧 DE Agent</h1>', unsafe_allow_html=True)
    st.markdown('<p class="subtitle">Data Engineering Schema Change Automation</p>', unsafe_allow_html=True)
with col2:
    if check_api_health():
        st.success("🟢 API Connected")
    else:
        st.error("🔴 API Offline")
        st.stop()

# Progress indicator
steps = ["Upload", "Analyze", "Validate", "Generate", "Complete"]
cols = st.columns(len(steps))
for i, (col, step_name) in enumerate(zip(cols, steps), 1):
    with col:
        if i < st.session_state.step:
            st.markdown(f"✅ **{step_name}**")
        elif i == st.session_state.step:
            st.markdown(f"🔵 **{step_name}**")
        else:
            st.markdown(f"⚪ {step_name}")

st.divider()

# =============================================================================
# STEP 1: Upload Mapping Document
# =============================================================================

if st.session_state.step == 1:
    st.markdown('<div class="step-header"><h3>📄 Step 1: Upload Mapping Document</h3></div>', unsafe_allow_html=True)

    col1, col2 = st.columns([2, 1])

    with col1:
        uploaded_file = st.file_uploader(
            "Choose a mapping document (JSON)",
            type=["json"],
            help="Upload your mapping document JSON file"
        )

        if uploaded_file:
            try:
                content = json.loads(uploaded_file.getvalue())
                st.session_state.mapping_content = content

                # Show preview
                st.success(f"✅ Loaded: {uploaded_file.name}")

                with st.expander("📋 Preview Mapping Document", expanded=True):
                    metadata = content.get("metadata", {})
                    columns = content.get("columns", [])

                    st.markdown(f"**Change ID:** {metadata.get('change_id', 'N/A')}")
                    st.markdown(f"**Description:** {metadata.get('description', 'N/A')}")
                    st.markdown(f"**Requested By:** {metadata.get('requested_by', 'N/A')}")
                    st.markdown(f"**Priority:** {metadata.get('priority', 'N/A')}")
                    st.markdown(f"**Columns to Add:** {len(columns)}")

                    if columns:
                        for col in columns:
                            st.markdown(f"- `{col.get('column_name')}` ({col.get('data_type')})")

            except json.JSONDecodeError:
                st.error("❌ Invalid JSON file")

    with col2:
        st.markdown("### Quick Start")

        # Sample file option
        if st.button("📥 Use Sample Mapping", use_container_width=True):
            sample_path = Path("sample_mapping_test.json")
            if sample_path.exists():
                with open(sample_path) as f:
                    st.session_state.mapping_content = json.load(f)
                st.rerun()
            else:
                st.warning("Sample file not found")

        st.divider()

        if st.session_state.mapping_content:
            if st.button("▶️ Continue to Analysis", type="primary", use_container_width=True):
                st.session_state.step = 2
                st.rerun()

# =============================================================================
# STEP 2: Alignment (Analysis)
# =============================================================================

elif st.session_state.step == 2:
    st.markdown('<div class="step-header"><h3>🔍 Step 2: Analyzing Mapping Document</h3></div>', unsafe_allow_html=True)

    # Check if alignment is already done
    if "alignment" not in st.session_state.results:
        # Check if workflow already started (prevents starting multiple workflows on rerun)
        if st.session_state.session_id is None:
            # Run alignment
            status_placeholder = st.empty()
            progress_bar = st.progress(0)

            status_placeholder.markdown("""
            <div class="status-box status-running">
                <b>⏳ Analyzing mapping document...</b><br>
                Parsing columns, business rules, and layer transformations
            </div>
            """, unsafe_allow_html=True)

            # Start workflow
            result = call_api("/workflow/start", method="POST", data={
                "mapping_content": st.session_state.mapping_content,
                "auto_approve": True  # Auto-approve for wizard mode
            })

            if "error" in result:
                st.error(f"❌ Failed to start workflow: {result['error']}")
                if st.button("⬅️ Back"):
                    st.session_state.step = 1
                    st.rerun()
                st.stop()

            st.session_state.session_id = result["session_id"]

        # Show polling UI
        status_placeholder = st.empty()
        progress_bar = st.progress(0)

        # Poll for alignment completion
        start_time = time.time()
        last_update = start_time

        while True:
            status = call_api(f"/workflow/{st.session_state.session_id}/status")

            if "error" in status:
                st.error(f"❌ Error: {status['error']}")
                break

            current_phase = status.get("current_phase", "")
            phases = status.get("phases", {})
            alignment_phase = phases.get("alignment", {})

            # Update progress
            elapsed = time.time() - start_time
            progress = min(0.9, elapsed / 30)  # Max 90% until complete
            progress_bar.progress(progress)

            # Periodic status update (every 10 seconds)
            if time.time() - last_update > 10:
                elapsed_mins = int(elapsed // 60)
                elapsed_secs = int(elapsed % 60)
                status_placeholder.markdown(f"""
                <div class="status-box status-running">
                    <b>⏳ Still analyzing... ({elapsed_mins}m {elapsed_secs}s elapsed)</b><br>
                    Parsing columns, extracting business rules, identifying transformations
                </div>
                """, unsafe_allow_html=True)
                last_update = time.time()

            # Check if alignment is done
            if alignment_phase.get("status") in ["completed", "approved", "failed"]:
                st.session_state.results["alignment"] = {
                    "status": alignment_phase.get("status"),
                    "summary": alignment_phase.get("summary", ""),
                    "details": alignment_phase.get("details", {})
                }
                progress_bar.progress(1.0)
                break

            # Check for validation phase (means alignment is done)
            validation_phase = phases.get("validation", {})
            if validation_phase.get("status") not in ["pending", None]:
                st.session_state.results["alignment"] = {
                    "status": "completed",
                    "summary": alignment_phase.get("summary", "Alignment completed"),
                    "details": alignment_phase.get("details", {})
                }
                progress_bar.progress(1.0)
                break

            time.sleep(1)

            # Timeout after 2 minutes
            if elapsed > 120:
                st.warning("⚠️ Analysis is taking longer than expected. Continuing...")
                st.session_state.results["alignment"] = {"status": "timeout"}
                break

        st.rerun()

    # Show alignment results
    alignment = st.session_state.results.get("alignment", {})

    if alignment.get("status") == "failed":
        st.error("❌ Alignment failed")
        if st.button("⬅️ Back to Upload"):
            st.session_state.step = 1
            st.session_state.results = {}
            st.rerun()
    else:
        st.markdown("""
        <div class="status-box status-done">
            <b>✅ Analysis Complete</b>
        </div>
        """, unsafe_allow_html=True)

        details = alignment.get("details", {})

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Intent", details.get("intent", "ADD_COLUMNS"))
        with col2:
            st.metric("Columns", len(details.get("columns", [])))
        with col3:
            st.metric("Business Rules", details.get("business_rules", 0))

        if details.get("columns"):
            with st.expander("📋 Columns Identified"):
                for col in details["columns"]:
                    st.markdown(f"- `{col}`")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("⬅️ Back", use_container_width=True):
                st.session_state.step = 1
                st.session_state.results = {}
                st.rerun()
        with col2:
            if st.button("▶️ Continue to Validation", type="primary", use_container_width=True):
                st.session_state.step = 3
                st.rerun()

# =============================================================================
# STEP 3: Validation
# =============================================================================

elif st.session_state.step == 3:
    st.markdown('<div class="step-header"><h3>✅ Step 3: Validating Schema</h3></div>', unsafe_allow_html=True)

    if "validation" not in st.session_state.results:
        status_placeholder = st.empty()
        progress_bar = st.progress(0)

        status_placeholder.markdown("""
        <div class="status-box status-running">
            <b>⏳ Validating schema...</b><br>
            Checking tables and columns exist in Snowflake
        </div>
        """, unsafe_allow_html=True)

        # Poll for validation completion
        start_time = time.time()
        last_update = start_time

        while True:
            status = call_api(f"/workflow/{st.session_state.session_id}/status")

            if "error" in status:
                st.error(f"❌ Error: {status['error']}")
                break

            phases = status.get("phases", {})
            validation_phase = phases.get("validation", {})

            elapsed = time.time() - start_time
            progress = min(0.9, elapsed / 20)
            progress_bar.progress(progress)

            # Periodic update
            if time.time() - last_update > 10:
                status_placeholder.markdown(f"""
                <div class="status-box status-running">
                    <b>⏳ Still validating... ({int(elapsed)}s elapsed)</b><br>
                    Verifying table structures and column compatibility
                </div>
                """, unsafe_allow_html=True)
                last_update = time.time()

            if validation_phase.get("status") in ["completed", "approved", "failed"]:
                st.session_state.results["validation"] = {
                    "status": validation_phase.get("status"),
                    "summary": validation_phase.get("summary", ""),
                    "details": validation_phase.get("details", {})
                }
                progress_bar.progress(1.0)
                break

            # Check for code_generation phase (means validation is done)
            code_phase = phases.get("code_generation", {})
            if code_phase.get("status") not in ["pending"]:
                st.session_state.results["validation"] = {
                    "status": "completed",
                    "summary": validation_phase.get("summary", "Validation completed"),
                    "details": validation_phase.get("details", {})
                }
                progress_bar.progress(1.0)
                break

            time.sleep(1)

            if elapsed > 60:
                st.session_state.results["validation"] = {"status": "timeout"}
                break

        st.rerun()

    # Show validation results
    validation = st.session_state.results.get("validation", {})
    details = validation.get("details", {})

    # Determine if there are issues
    tables_missing = details.get("tables_missing", [])
    columns_missing = details.get("columns_missing", [])
    procedures_missing = details.get("procedures_missing", [])
    validation_errors = details.get("errors", [])
    can_proceed = details.get("can_proceed", True)

    has_issues = bool(tables_missing or columns_missing or procedures_missing or validation_errors or not can_proceed)

    if has_issues:
        st.markdown("""
        <div class="status-box status-error">
            <b>⚠️ Validation Found Issues</b>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div class="status-box status-done">
            <b>✅ Validation Complete - All Checks Passed</b>
        </div>
        """, unsafe_allow_html=True)

    # Show metrics
    col1, col2, col3 = st.columns(3)
    with col1:
        tables = details.get("tables_validated", [])
        st.metric("Tables Checked", len(tables) if isinstance(tables, list) else tables)
    with col2:
        tables_found = details.get("tables_found", [])
        st.metric("Tables Found", len(tables_found) if isinstance(tables_found, list) else "N/A")
    with col3:
        st.metric("Status", "❌ Issues Found" if has_issues else "✅ Ready")

    # Show detailed issues if any
    if has_issues:
        st.markdown("### ⚠️ Issues Requiring Attention")

        if tables_missing:
            st.error(f"**Missing Tables ({len(tables_missing)}):**")
            for table in tables_missing:
                st.markdown(f"- `{table}` - Table does not exist in Snowflake")

        if columns_missing:
            st.error(f"**Missing Columns ({len(columns_missing)}):**")
            for col in columns_missing:
                st.markdown(f"- `{col}`")

        if procedures_missing:
            st.error(f"**Missing Procedures ({len(procedures_missing)}):**")
            for proc in procedures_missing:
                st.markdown(f"- `{proc}`")

        if validation_errors:
            st.error(f"**Validation Errors ({len(validation_errors)}):**")
            for err in validation_errors:
                st.markdown(f"- {err}")

        st.divider()
        st.markdown("### What would you like to do?")

        # Option to proceed anyway with acknowledgment
        acknowledge = st.checkbox(
            "I understand these issues and want to proceed anyway",
            key="acknowledge_issues",
            help="Check this to proceed with code generation despite the validation issues"
        )

        col1, col2 = st.columns(2)
        with col1:
            if st.button("⬅️ Back to Fix Issues", use_container_width=True):
                st.session_state.step = 1
                st.session_state.results = {}
                st.session_state.session_id = None
                st.rerun()
        with col2:
            if acknowledge:
                if st.button("▶️ Proceed Anyway", type="primary", use_container_width=True):
                    st.session_state.step = 4
                    st.rerun()
            else:
                st.button("▶️ Proceed Anyway", type="primary", use_container_width=True, disabled=True)
                st.caption("Check the acknowledgment box to proceed")
    else:
        # No issues - show normal navigation
        col1, col2 = st.columns(2)
        with col1:
            if st.button("⬅️ Back", use_container_width=True):
                st.session_state.step = 2
                if "validation" in st.session_state.results:
                    del st.session_state.results["validation"]
                st.rerun()
        with col2:
            if st.button("▶️ Generate SQL Code", type="primary", use_container_width=True):
                st.session_state.step = 4
                st.rerun()

# =============================================================================
# STEP 4: Code Generation
# =============================================================================

elif st.session_state.step == 4:
    st.markdown('<div class="step-header"><h3>⚙️ Step 4: Generating SQL Code</h3></div>', unsafe_allow_html=True)

    if "code_generation" not in st.session_state.results:
        status_placeholder = st.empty()
        progress_bar = st.progress(0)
        detail_placeholder = st.empty()

        status_placeholder.markdown("""
        <div class="status-box status-running">
            <b>⏳ Generating SQL code...</b><br>
            Creating DDL statements, procedures, and tasks
        </div>
        """, unsafe_allow_html=True)

        # Poll for code generation completion
        start_time = time.time()
        last_update = start_time

        while True:
            status = call_api(f"/workflow/{st.session_state.session_id}/status")

            if "error" in status:
                st.error(f"❌ Error: {status['error']}")
                break

            phases = status.get("phases", {})
            code_phase = phases.get("code_generation", {})
            current_phase = status.get("current_phase", "")

            elapsed = time.time() - start_time
            progress = min(0.9, elapsed / 60)  # Expect up to 60 seconds
            progress_bar.progress(progress)

            # Periodic update with more detail
            if time.time() - last_update > 15:
                elapsed_mins = int(elapsed // 60)
                elapsed_secs = int(elapsed % 60)
                status_placeholder.markdown(f"""
                <div class="status-box status-running">
                    <b>⏳ Still generating... ({elapsed_mins}m {elapsed_secs}s elapsed)</b><br>
                    The AI is creating ALTER TABLE statements, modifying stored procedures, and generating task definitions.
                    This may take a minute or two for complex schemas.
                </div>
                """, unsafe_allow_html=True)
                last_update = time.time()

            # Show logs if available
            logs = status.get("logs", [])
            if logs:
                recent_logs = logs[-5:]
                detail_placeholder.markdown("**Recent Activity:**\n" + "\n".join([f"- {log}" for log in recent_logs]))

            if code_phase.get("status") in ["completed", "approved"]:
                st.session_state.results["code_generation"] = {
                    "status": code_phase.get("status"),
                    "summary": code_phase.get("summary", ""),
                    "details": code_phase.get("details", {}),
                    "files": status.get("generated_files", [])
                }
                progress_bar.progress(1.0)
                break

            if code_phase.get("status") == "failed":
                st.session_state.results["code_generation"] = {
                    "status": "failed",
                    "error": code_phase.get("error", "Unknown error")
                }
                break

            # Check for completion
            if current_phase in ["completed", "pr_creation"]:
                st.session_state.results["code_generation"] = {
                    "status": "completed",
                    "summary": code_phase.get("summary", ""),
                    "details": code_phase.get("details", {}),
                    "files": status.get("generated_files", [])
                }
                progress_bar.progress(1.0)
                break

            time.sleep(2)

            if elapsed > 180:  # 3 minute timeout
                # Still get whatever files were generated
                st.session_state.results["code_generation"] = {
                    "status": "timeout",
                    "files": status.get("generated_files", [])
                }
                break

        st.rerun()

    # Show code generation results
    code_gen = st.session_state.results.get("code_generation", {})

    if code_gen.get("status") == "failed":
        st.error(f"❌ Code generation failed: {code_gen.get('error', 'Unknown error')}")
    else:
        st.markdown("""
        <div class="status-box status-done">
            <b>✅ Code Generation Complete</b>
        </div>
        """, unsafe_allow_html=True)

        files = code_gen.get("files", [])
        details = code_gen.get("details", {})

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Files Generated", len(files))
        with col2:
            st.metric("Tables Modified", len(details.get("tables_modified", [])))
        with col3:
            st.metric("Procedures Modified", len(details.get("procedures_modified", [])))

        if files:
            st.markdown("### 📁 Generated Files")

            for idx, file in enumerate(files):
                with st.expander(f"📄 {file.get('filename', 'Unknown')} ({file.get('line_count', 0)} lines)"):
                    st.caption(file.get('description', ''))
                    content = file.get('content', 'Content not available')
                    st.code(content[:2000] + ("..." if len(content) > 2000 else ""), language="sql")

                    # Download button
                    st.download_button(
                        "⬇️ Download File",
                        data=content,
                        file_name=file.get('filename', 'generated.sql'),
                        mime="text/plain",
                        key=f"download_{idx}"
                    )

    col1, col2 = st.columns(2)
    with col1:
        if st.button("⬅️ Back", use_container_width=True):
            st.session_state.step = 3
            if "code_generation" in st.session_state.results:
                del st.session_state.results["code_generation"]
            st.rerun()
    with col2:
        if st.button("✅ Finish", type="primary", use_container_width=True):
            st.session_state.step = 5
            st.rerun()

# =============================================================================
# STEP 5: Complete
# =============================================================================

elif st.session_state.step == 5:
    st.markdown('<div class="step-header"><h3>🎉 Workflow Complete!</h3></div>', unsafe_allow_html=True)

    st.balloons()

    st.success("Your schema changes have been generated successfully!")

    # Summary
    st.markdown("### Summary")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Alignment**")
        alignment = st.session_state.results.get("alignment", {})
        details = alignment.get("details", {})
        st.markdown(f"- Intent: {details.get('intent', 'N/A')}")
        st.markdown(f"- Columns: {len(details.get('columns', []))}")

    with col2:
        st.markdown("**Generated Files**")
        code_gen = st.session_state.results.get("code_generation", {})
        files = code_gen.get("files", [])
        for f in files:
            st.markdown(f"- {f.get('filename', 'Unknown')}")

    st.divider()

    st.markdown("### Next Steps")
    st.markdown("""
    1. **Review** the generated SQL files
    2. **Test** the changes in a development environment
    3. **Execute** the DDL statements in Snowflake
    4. **Verify** the data pipeline works correctly
    """)

    st.divider()

    # Download all files
    code_gen = st.session_state.results.get("code_generation", {})
    files = code_gen.get("files", [])

    if files:
        st.markdown("### Download Files")
        for idx, file in enumerate(files):
            content = file.get('content', '')
            if content:
                st.download_button(
                    f"⬇️ {file.get('filename', 'file.sql')}",
                    data=content,
                    file_name=file.get('filename', 'generated.sql'),
                    mime="text/plain",
                    key=f"final_download_{idx}"
                )

    st.divider()

    if st.button("🔄 Start New Workflow", type="primary", use_container_width=True):
        # Reset state
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()
