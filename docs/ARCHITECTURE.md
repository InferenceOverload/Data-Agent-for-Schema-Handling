# DE Agent Architecture Documentation

## Overview

This document describes the architecture of the DE Agent system, a multi-agent AI solution that automates schema change management in Snowflake data pipelines. It also covers the Hartford Insurance Claims Processing Pipeline used as a demonstration.

---

## System Architecture

### High-Level Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              WEB UI (Streamlit)                             │
│                              http://localhost:8501                          │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐          │
│  │ Upload  │→ │ Analyze │→ │Validate │→ │Generate │→ │Complete │          │
│  └─────────┘  └─────────┘  └─────────┘  └─────────┘  └─────────┘          │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │ REST API
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           API SERVER (FastAPI)                              │
│                           http://localhost:8000                             │
│                                                                             │
│  Endpoints:                                                                 │
│    POST /workflow/start    - Start new workflow                            │
│    GET  /workflow/{id}/status - Get workflow status                        │
│    POST /workflow/{id}/approve/{phase} - Approve phase                     │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           ORCHESTRATOR AGENT                                │
│                    (src/agents/orchestrator_agent.py)                       │
│                                                                             │
│  Coordinates workflow phases with human approval checkpoints:               │
│    alignment → validation → code_generation → pr_creation                  │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
         ┌──────────────────────────┼──────────────────────────┐
         │                          │                          │
         ▼                          ▼                          ▼
┌─────────────────┐      ┌─────────────────┐      ┌─────────────────┐
│   ALIGNMENT     │      │   VALIDATION    │      │ CODE GENERATOR  │
│     AGENT       │      │     AGENT       │      │     AGENT       │
│                 │      │                 │      │                 │
│ Parses mapping  │─────▶│ Validates       │─────▶│ Generates SQL   │
│ documents       │      │ against SF      │      │ DDL & procedures│
└─────────────────┘      └─────────────────┘      └─────────────────┘
         │                        │                        │
         │                        │                        │
         ▼                        ▼                        ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                              SNOWFLAKE                                      │
│                                                                             │
│  DE_AGENT_DEMO database with STAGE, DOMAIN, PRODUCT, REF schemas           │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Component Details

| Component | File | Port | Purpose |
|-----------|------|------|---------|
| **Web UI** | `ui/app.py` | 8501 | Streamlit wizard interface |
| **API Server** | `api/server.py` | 8000 | FastAPI REST backend |
| **Orchestrator** | `src/agents/orchestrator_agent.py` | - | Workflow coordination |
| **Alignment Agent** | `src/agents/alignment_agent.py` | - | Mapping document parsing |
| **Validation Agent** | `src/agents/validation_agent.py` | - | Snowflake validation |
| **Code Generator** | `src/agents/code_generator_agent.py` | - | SQL code generation |

---

## Agent Architecture

The DE Agent system uses a multi-agent architecture powered by AWS Strands Agents SDK and Amazon Bedrock (Claude).

### Agent Workflow

```
                    ┌─────────────────────────────────────────┐
                    │              ORCHESTRATOR               │
                    │  Coordinates agents with approval gates │
                    └─────────────────────────────────────────┘
                                      │
         ┌────────────────────────────┼────────────────────────────┐
         │                            │                            │
         ▼                            ▼                            ▼
┌─────────────────┐        ┌─────────────────┐        ┌─────────────────┐
│ ALIGNMENT AGENT │        │ VALIDATION      │        │ CODE GENERATOR  │
│                 │        │ AGENT           │        │                 │
│ Parses mapping  │───────▶│ Verifies tables │───────▶│ Generates       │
│ documents       │        │ exist in SF     │        │ ALTER TABLE &   │
│                 │        │                 │        │ procedure mods  │
└─────────────────┘        └─────────────────┘        └─────────────────┘
```

### Agent Details

| Agent | File | Purpose | Key Methods |
|-------|------|---------|-------------|
| **Alignment Agent** | `src/agents/alignment_agent.py` | Parses mapping documents and extracts requirements | `analyze_mapping_document()`, `_fast_analyze()` |
| **Validation Agent** | `src/agents/validation_agent.py` | Validates tables/procedures exist in Snowflake | `pre_validate()`, `batch_validate_tables()` |
| **Code Generator** | `src/agents/code_generator_agent.py` | Generates ALTER TABLE and procedure modifications | `generate_all_code()` |

### Tools (Strands SDK @tool decorators)

| Tool File | Tools Provided |
|-----------|----------------|
| `src/tools/snowflake_tools.py` | `fetch_ddl`, `execute_query`, `get_table_columns` |
| `src/tools/validation_tools.py` | `validate_table_exists`, `batch_validate_tables`, `validate_procedure_exists` |
| `src/tools/code_generation_tools.py` | `generate_alter_statements`, `modify_procedure_section` |

### Human-in-the-Loop Approval

The system uses Strands hooks for approval workflows:

```python
# src/hooks/approval_hooks.py
class PhaseApprovalHook(HookProvider):
    """Hook for phase-based approval in multi-agent workflows."""

    phases_requiring_approval = [
        "alignment",
        "validation",
        "code_generation",
        "pr_creation"
    ]
```

In Web UI mode (`auto_approve=True`), the wizard handles approvals through the UI flow.

---

## Web UI Workflow

### 5-Step Wizard

```
Step 1: Upload          Step 2: Analyze         Step 3: Validate
┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐
│ 📄 Upload JSON   │ → │ 🔍 Alignment     │ → │ ✅ Validate SF   │
│ mapping document │    │ Agent parses     │    │ tables exist     │
│ or use sample    │    │ columns, rules   │    │ Show issues      │
└──────────────────┘    └──────────────────┘    └──────────────────┘
                                                         │
                                                         ▼
                        Step 5: Complete        Step 4: Generate
                        ┌──────────────────┐    ┌──────────────────┐
                        │ 🎉 Download SQL  │ ← │ ⚙️ Generate DDL  │
                        │ files, summary   │    │ and procedures   │
                        └──────────────────┘    └──────────────────┘
```

### UI Features

- **Progress bar**: Visual indicator across all 5 steps
- **Real-time updates**: Status messages every 10-15 seconds
- **Validation blocking**: Issues require acknowledgment before proceeding
- **File downloads**: Generated SQL files downloadable from UI

---

## Context Management Strategy

For large stored procedures (500+ lines like SP_PROCESS_CLAIMS), the system uses intelligent strategies:

```
┌──────────────────────────────────────────────────────────────────┐
│                  CONTEXT MANAGER DECISION TREE                   │
│                (src/utils/context_manager.py)                    │
└──────────────────────────────────────────────────────────────────┘
                              │
                              ▼
                    ┌─────────────────┐
                    │ Is complexity   │
                    │ == "complex"?   │
                    └────────┬────────┘
                       Yes   │   No
                             ▼
              ┌──────────────────────────────┐
              │ test_driven_sectional        │
              │ (validate each section)      │
              └──────────────────────────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │ line_count < 300│
                    │ && simple?      │
                    └────────┬────────┘
                       Yes   │   No
                             ▼
              ┌──────────────────────────────┐
              │ single_pass                  │
              │ (full procedure at once)     │
              └──────────────────────────────┘
                             │
                             ▼
                    ┌─────────────────┐
                    │ line_count < 600│
                    └────────┬────────┘
                       Yes   │   No
                             ▼
              ┌──────────────────────────────┐
              │ sectional                    │
              │ (modify by sections)         │
              └──────────────────────────────┘
```

| Strategy | When Used | Description |
|----------|-----------|-------------|
| **Single Pass** | <300 lines, simple changes | Full procedure modification |
| **Sectional** | <600 lines, medium complexity | Modify by logical sections |
| **Test-Driven Sectional** | 600+ lines or complex | Validate each section incrementally |

---

## Data Pipeline Architecture (Demo)

### Hartford Insurance Claims Pipeline

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              CLAIMS PROCESSING PIPELINE                     │
└─────────────────────────────────────────────────────────────────────────────┘

    ┌─────────────────┐
    │  SOURCE SYSTEMS │
    │  (External)     │
    └────────┬────────┘
             │
             │  Raw claims data
             ▼
┌───────────────────────────────────────────────────────────────────────────┐
│  STAGE LAYER                                                   Schema: STAGE
│    ┌─────────────────────────────────────────────────────────────┐
│    │  STAGE.CLAIMS (35 columns, 500 rows)                        │
│    │  Raw data as received - no transformations                  │
│    └─────────────────────────────────────────────────────────────┘
└───────────────────────────────────────────────────────────────────────────┘
             │
             │  SP_PROCESS_CLAIMS (Stored Procedure)
             ▼
┌───────────────────────────────────────────────────────────────────────────┐
│  DOMAIN LAYER                                                 Schema: DOMAIN
│    ┌─────────────────────────────────────────────────────────────┐
│    │  DOMAIN.CLAIMS (49 columns) - SCD Type 2                    │
│    │  DOMAIN.CLAIMS_ENRICHED (70 columns) - Joined with REF      │
│    └─────────────────────────────────────────────────────────────┘
│                            │
│                            │ STREAM: STREAM_CLAIMS_CHANGES (CDC)
│                            ▼
│    ┌─────────────────────────────────────────────────────────────┐
│    │  TASK_ENRICH_CLAIMS → TASK_LOAD_PRODUCT → TASK_AGGREGATE    │
│    └─────────────────────────────────────────────────────────────┘
└───────────────────────────────────────────────────────────────────────────┘
             │
             ▼
┌───────────────────────────────────────────────────────────────────────────┐
│  PRODUCT LAYER                                               Schema: PRODUCT
│    ┌─────────────────────────────────────────────────────────────┐
│    │  PRODUCT.CLAIMS_CURRENT_STATE (48 columns) - Latest only    │
│    │  PRODUCT.CLAIMS_ANALYTICS (28 columns) - Pre-aggregated     │
│    └─────────────────────────────────────────────────────────────┘
└───────────────────────────────────────────────────────────────────────────┘
             │
             ▼
    ┌─────────────────┐
    │  CONSUMERS      │
    │  - BI Dashboards│
    │  - Reports      │
    └─────────────────┘


┌───────────────────────────────────────────────────────────────────────────┐
│  REFERENCE DATA                                                  Schema: REF
│    REF.CUSTOMERS (300 rows) | REF.POLICIES (500 rows)                      │
│    REF.ADJUSTERS (50 rows)  | REF.CLAIM_TYPES (29 rows)                    │
│    REF.INVESTIGATORS (20 rows)                                             │
└───────────────────────────────────────────────────────────────────────────┘
```

### Layer Responsibilities

| Layer | Purpose | Key Characteristics |
|-------|---------|---------------------|
| **STAGE** | Raw data landing | No transformations, audit columns only |
| **DOMAIN** | Business logic | SCD Type 2, validation, enrichment |
| **PRODUCT** | Consumer-ready | Denormalized, aggregated, current state |
| **REF** | Reference data | Master data for lookups |

---

## File Structure

```
Data-Agent-for-Schema-Handling/
├── start.py                      # Main entry point
├── requirements.txt              # Python dependencies
├── sample_mapping_test.json      # Sample mapping for testing
│
├── api/
│   └── server.py                 # FastAPI REST backend
│
├── ui/
│   └── app.py                    # Streamlit wizard UI
│
├── src/
│   ├── agents/
│   │   ├── orchestrator_agent.py # Workflow coordinator
│   │   ├── alignment_agent.py    # Mapping document parser
│   │   ├── validation_agent.py   # Snowflake validation
│   │   └── code_generator_agent.py # SQL generation
│   │
│   ├── tools/
│   │   ├── snowflake_tools.py    # SF query tools
│   │   ├── validation_tools.py   # Validation tools
│   │   └── code_generation_tools.py # Code gen tools
│   │
│   ├── hooks/
│   │   └── approval_hooks.py     # HITL approval hooks
│   │
│   └── utils/
│       ├── snowflake_client.py   # SF connection wrapper
│       └── context_manager.py    # Strategy selection
│
├── config/
│   └── snowflake_config.json     # SF credentials
│
├── docs/
│   ├── ARCHITECTURE.md           # This file
│   └── AWS_SETUP.md              # AWS/Bedrock setup
│
├── setup/
│   └── *.sql                     # SF setup scripts
│
└── generated_code/               # Output directory
    ├── ddl/                      # ALTER statements
    └── procedures/               # Modified procedures
```

---

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Health check |
| `/workflow/start` | POST | Start new workflow with mapping document |
| `/workflow/{session_id}/status` | GET | Get workflow status and phase details |
| `/workflow/{session_id}/approve/{phase}` | POST | Approve a workflow phase |
| `/workflow/upload` | POST | Upload mapping document file |

### Start Workflow Request

```json
POST /workflow/start
{
  "mapping_content": { ... },
  "change_request_id": "CR-2024-001",
  "auto_approve": true
}
```

### Status Response

```json
GET /workflow/{session_id}/status
{
  "session_id": "abc123",
  "status": "running",
  "current_phase": "validation",
  "phases": {
    "alignment": { "status": "completed", "details": {...} },
    "validation": { "status": "running" },
    "code_generation": { "status": "pending" }
  },
  "generated_files": []
}
```

---

## Configuration

### Snowflake Connection

Location: `config/snowflake_config.json`

```json
{
  "account": "YOUR_ACCOUNT",
  "user": "YOUR_USER",
  "private_key_path": "~/.snowflake/rsa_key.p8",
  "role": "ACCOUNTADMIN",
  "warehouse": "DE_AGENT_WH",
  "database": "DE_AGENT_DEMO",
  "schema": "STAGE"
}
```

### Environment Variables

Location: `.env`

```bash
AWS_REGION=us-east-1
AWS_PROFILE=default
BEDROCK_MODEL_ID=us.anthropic.claude-sonnet-4-20250514-v1:0
```

---

## Running the Application

### Start Everything

```bash
python start.py
```

This starts:
- FastAPI backend on port 8000
- Streamlit UI on port 8501
- Opens browser automatically

### API Only

```bash
uvicorn api.server:app --host 0.0.0.0 --port 8000
```

### Console Mode

```bash
python start.py console
```

---

## Related Documentation

- [README](../README.md) - Getting started and usage
- [AWS Setup Guide](./AWS_SETUP.md) - Bedrock and credentials configuration
- [Strands Agents SDK](https://strandsagents.com/) - Agent framework documentation
