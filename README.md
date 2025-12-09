# DE Agent - Data Engineering Schema Change Automation

An AI-powered multi-agent system that automates schema change management in Snowflake data pipelines. Built with AWS Strands Agents SDK and Amazon Bedrock (Claude), this system discovers pipeline dependencies, analyzes impact, generates SQL modifications, and validates changes with human approval checkpoints.

## Quick Start

```bash
# 1. Clone and setup
git clone <repo-url>
cd Data-Agent-for-Schema-Handling

# 2. Create virtual environment
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the application
python start.py
```

This opens the Web UI at **http://localhost:8501**

## Running the Application

### Web UI (Recommended)

```bash
python start.py
# or
python start.py ui
```

This starts both the API server (port 8000) and the Streamlit UI (port 8501). Your browser will automatically open to the UI.

**Features:**
- 5-step wizard: Upload → Analyze → Validate → Generate → Complete
- Real-time progress updates every 10-15 seconds
- Validation issue blocking with acknowledgment
- Download generated SQL files directly

### Console Mode

```bash
python start.py console
```

Interactive command-line interface for running workflows.

### API Only

```bash
# Start just the API server
uvicorn api.server:app --host 0.0.0.0 --port 8000

# API documentation available at:
# http://localhost:8000/docs
```

## Web UI Workflow

### Step 1: Upload Mapping Document

Upload a JSON mapping document that describes the schema changes:

```json
{
  "metadata": {
    "change_id": "CR-2024-001",
    "description": "Add fraud detection columns",
    "requested_by": "John Smith",
    "priority": "high"
  },
  "columns": [
    {
      "column_name": "fraud_reason",
      "data_type": "VARCHAR(500)",
      "description": "Reason for fraud flag",
      "operation": "ADD"
    },
    {
      "column_name": "risk_score",
      "data_type": "NUMBER(5,2)",
      "description": "Risk score 0-100",
      "operation": "ADD"
    }
  ],
  "target_tables": [
    "STAGE.CLAIMS",
    "DOMAIN.CLAIMS"
  ]
}
```

Or click "Use Sample Mapping" to load the included test file.

### Step 2: Analysis

The Alignment Agent parses your mapping document and extracts:
- Intent (ADD_COLUMNS, MODIFY_COLUMNS, etc.)
- Column definitions
- Business rules
- Layer transformations

### Step 3: Validation

The Validation Agent checks against Snowflake:
- Table existence
- Column compatibility
- Procedure references

**If issues are found:**
- Detailed error messages are displayed
- You must acknowledge issues before proceeding
- Option to go back and fix the mapping document

### Step 4: Code Generation

The Code Generator Agent creates:
- ALTER TABLE statements for each target table
- Modified stored procedures with new columns
- Task and stream updates if applicable

### Step 5: Complete

Download your generated SQL files:
- `alter_tables.sql` - DDL statements
- `sp_*_modified.sql` - Modified procedures

## Overview

When adding new columns to a data pipeline, a data engineer typically needs to:
1. Understand the pipeline structure (tables, procedures, streams, tasks)
2. Analyze which objects need modification
3. Generate ALTER TABLE and modified stored procedure code
4. Validate the generated code
5. Deploy changes safely

**DE Agent automates steps 1-4**, reducing hours of manual work to minutes while maintaining human oversight through approval checkpoints.

## Architecture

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
└─────────────────┘        └─────────────────┘        │ procedure mods  │
                                                      └─────────────────┘
```

### Agents

| Agent | Purpose | Tools |
|-------|---------|-------|
| **Alignment Agent** | Parses mapping documents and extracts structured requirements | `extract_columns`, `identify_intent` |
| **Validation Agent** | Verifies tables and procedures exist in Snowflake | `validate_table_exists`, `batch_validate_tables` |
| **Code Generator Agent** | Generates ALTER TABLE and modified procedure code | `generate_alter_statements`, `modify_procedure` |

### Smart Context Management

For large procedures (500+ lines), the system uses intelligent strategies:

| Strategy | When Used | Description |
|----------|-----------|-------------|
| **Single Pass** | <300 lines, simple changes | Full procedure modification |
| **Sectional** | <600 lines, medium complexity | Modify by logical sections |
| **Test-Driven Sectional** | 600+ lines or complex | Validate each section incrementally |

## Prerequisites

- Python 3.10+
- AWS Account with Bedrock access (Claude models)
- Snowflake account with sample pipeline deployed

## Installation

### 1. Clone and Setup Environment

```bash
git clone <repo-url>
cd Data-Agent-for-Schema-Handling

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure AWS Credentials

See [docs/AWS_SETUP.md](docs/AWS_SETUP.md) for detailed instructions.

```bash
aws configure
# Enter your AWS Access Key, Secret, and region (us-east-1)
```

Enable Bedrock model access in AWS Console for Claude models.

### 3. Configure Snowflake

Create `config/snowflake_config.json`:

```json
{
  "account": "your-account",
  "user": "your-user",
  "private_key_path": "~/.snowflake/rsa_key.p8",
  "role": "ACCOUNTADMIN",
  "warehouse": "DE_AGENT_WH",
  "database": "DE_AGENT_DEMO",
  "schema": "STAGE"
}
```

### 4. Deploy Sample Pipeline (Optional)

Run the setup scripts in order:

```bash
cd setup
# Run each SQL script in Snowflake:
# 01_create_infrastructure.sql
# 02_create_reference_tables.sql
# ... through 10_create_tasks.sql
```

## Usage

### Start the Web UI (Recommended)

```bash
python start.py
```

This command:
1. Starts the FastAPI backend on port 8000
2. Starts the Streamlit UI on port 8501
3. Opens your browser automatically

**Available commands:**

| Command | Description |
|---------|-------------|
| `python start.py` | Start Web UI (default) |
| `python start.py ui` | Start Web UI |
| `python start.py console` | Interactive console mode |
| `python start.py help` | Show help |

### API Endpoints

When running, the API is available at `http://localhost:8000`:

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Health check |
| `/workflow/start` | POST | Start a new workflow |
| `/workflow/{id}/status` | GET | Get workflow status |
| `/workflow/{id}/approve/{phase}` | POST | Approve a phase |

API docs: http://localhost:8000/docs

### Mapping Document Format

```json
{
  "metadata": {
    "change_id": "CR-2024-001",
    "description": "Human-readable description",
    "requested_by": "Your Name",
    "priority": "high|medium|low"
  },
  "columns": [
    {
      "column_name": "new_column_name",
      "data_type": "VARCHAR(100)",
      "description": "What this column stores",
      "operation": "ADD",
      "default_value": null,
      "nullable": true
    }
  ],
  "target_tables": [
    "SCHEMA.TABLE_NAME"
  ],
  "procedures": [
    "SP_PROCEDURE_NAME"
  ],
  "business_rules": [
    {
      "rule_id": "BR-001",
      "description": "Business rule description",
      "sql_logic": "CASE WHEN condition THEN value END"
    }
  ]
}
```

## Project Structure

```
Data-Agent-for-Schema-Handling/
├── start.py                   # Main entry point - start here!
├── requirements.txt           # Python dependencies
├── sample_mapping_test.json   # Sample mapping document for testing
├── api/
│   └── server.py             # FastAPI backend
├── ui/
│   └── app.py                # Streamlit Web UI
├── src/
│   ├── agents/
│   │   ├── orchestrator_agent.py  # Main workflow coordinator
│   │   ├── alignment_agent.py     # Mapping document parser
│   │   ├── validation_agent.py    # Snowflake validation
│   │   └── code_generator_agent.py  # SQL generation
│   ├── tools/
│   │   ├── snowflake_tools.py     # Snowflake query tools
│   │   ├── validation_tools.py    # Validation tools
│   │   └── code_generation_tools.py  # Code gen tools
│   ├── hooks/
│   │   └── approval_hooks.py      # Human-in-the-loop hooks
│   └── utils/
│       ├── snowflake_client.py    # Snowflake connection
│       └── context_manager.py     # Smart chunking
├── config/
│   └── snowflake_config.json      # Snowflake credentials
├── docs/
│   ├── ARCHITECTURE.md            # Pipeline architecture
│   └── AWS_SETUP.md               # AWS/Bedrock setup
├── setup/
│   └── *.sql                      # Snowflake setup scripts
└── generated_code/                # Output directory
    ├── ddl/                       # ALTER TABLE statements
    └── procedures/                # Modified procedures
```

## Configuration

### Environment Variables

Create a `.env` file:

```bash
# AWS Configuration
AWS_REGION=us-east-1
AWS_PROFILE=default

# Bedrock Model
BEDROCK_MODEL_ID=us.anthropic.claude-sonnet-4-20250514-v1:0

# Optional: Override Snowflake config
SNOWFLAKE_ACCOUNT=your-account
SNOWFLAKE_USER=your-user
SNOWFLAKE_WAREHOUSE=DE_AGENT_WH
SNOWFLAKE_DATABASE=DE_AGENT_DEMO
```

## Troubleshooting

### Port Already in Use

```bash
# The start script will prompt to kill existing processes
# Or manually kill them:
lsof -ti :8000 | xargs kill -9
lsof -ti :8501 | xargs kill -9
```

### API Not Responding

Check the terminal output for errors. Common issues:
- Missing dependencies: `pip install -r requirements.txt`
- AWS credentials not configured: `aws configure`
- Snowflake config missing: Create `config/snowflake_config.json`

### Validation Errors

If validation finds missing tables:
1. Review the error messages in the UI
2. Either:
   - Fix your mapping document and restart
   - Check the "acknowledge" box to proceed anyway

### "Could not connect to Snowflake"

- Verify `config/snowflake_config.json` exists with correct values
- Check private key path and permissions
- Test connection: `python tests/test_snowflake_connection.py`

### "Bedrock AccessDeniedException"

- Ensure model access is enabled in AWS Bedrock console
- Verify AWS credentials: `aws sts get-caller-identity`
- Check region is `us-east-1`

## Technology Stack

- **AI/LLM**: Amazon Bedrock with Claude Sonnet 4
- **Agent Framework**: AWS Strands Agents SDK
- **Data Warehouse**: Snowflake
- **Backend**: FastAPI + Uvicorn
- **Frontend**: Streamlit
- **Language**: Python 3.10+

## Related Documentation

- [Pipeline Architecture](docs/ARCHITECTURE.md) - Detailed Snowflake pipeline structure
- [AWS Setup Guide](docs/AWS_SETUP.md) - Bedrock and credentials configuration
- [Strands Agents SDK](https://strandsagents.com/) - Agent framework documentation
- [Snowflake Docs](https://docs.snowflake.com/) - Snowflake reference

## License

MIT License - see LICENSE file for details.
