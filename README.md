# DE Agent - Data Engineering Schema Change Automation

An AI-powered multi-agent system that automates schema change management in Snowflake data pipelines. Built with AWS Strands Agents SDK and Amazon Bedrock (Claude), this system discovers pipeline dependencies, analyzes impact, generates SQL modifications, and validates changes with human approval checkpoints.

## Overview

When adding new columns to a data pipeline, a data engineer typically needs to:
1. Understand the pipeline structure (tables, procedures, streams, tasks)
2. Analyze which objects need modification
3. Generate ALTER TABLE and modified stored procedure code
4. Validate the generated code
5. Deploy changes safely

**DE Agent automates steps 1-4**, reducing hours of manual work to minutes while maintaining human oversight through approval checkpoints.

### Demo Use Case: Hartford Insurance Claims Pipeline

This demo uses a realistic insurance claims processing pipeline with:
- 14 tables across 4 schemas (STAGE, DOMAIN, PRODUCT, REF)
- 3 automated tasks with CDC streams
- 1 stored procedure (556 lines) with SCD Type 2 logic
- 500 sample claims with reference data

The demo adds 3 new columns:
- `telematics_data` (VARIANT) - JSON from vehicle telematics
- `prior_claims_count` (NUMBER) - Customer's previous claims count
- `assigned_investigator_id` (VARCHAR) - Auto-assigned for fraud cases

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
│ DISCOVERY AGENT │        │ ANALYSIS AGENT  │        │ CODE GENERATOR  │
│                 │        │                 │        │                 │
│ Explores SF     │───────▶│ Determines      │───────▶│ Generates       │
│ metadata to map │        │ impact of       │        │ ALTER TABLE &   │
│ pipeline        │        │ schema changes  │        │ procedure mods  │
└─────────────────┘        └─────────────────┘        └─────────────────┘
                                                               │
                                                               ▼
                                                    ┌─────────────────┐
                                                    │ VALIDATOR AGENT │
                                                    │                 │
                                                    │ Checks SQL      │
                                                    │ syntax & logic  │
                                                    └─────────────────┘
```

### Agents

| Agent | Purpose | Tools |
|-------|---------|-------|
| **Discovery Agent** | Explores Snowflake metadata to map pipeline structure | `fetch_ddl`, `execute_query` |
| **Analysis Agent** | Determines modification locations and complexity | `analyze_procedure_structure`, `find_modification_points` |
| **Code Generator Agent** | Generates ALTER TABLE and modified procedure code | `generate_alter_statements`, `modify_procedure` |
| **Validator Agent** | Validates SQL syntax and business logic | `validate_syntax`, `quick_validate` |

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

Or use the Python task creator:
```bash
python setup/create_all_tasks.py
```

## Usage

### Run Full Workflow (Interactive)

```bash
python main.py
```

This runs the 5-phase workflow with approval prompts between each phase:
1. **Discovery** - Maps the pipeline structure
2. **Analysis** - Identifies modification points
3. **Code Generation** - Creates SQL changes
4. **Validation** - Checks generated code
5. **Output** - Saves files to `generated_code/`

### Run with Auto-Approve

```bash
python main.py --auto
```

Skip approval prompts (for testing/demos).

### Specify Change Request ID

```bash
python main.py --cr CR-2024-001
```

Track changes with a ticket/CR number.

### Command Line Options

```
python main.py --help

Options:
  --auto           Auto-approve all phases (no prompts)
  --cr CR-ID       Change request ID (e.g., CR-2024-001)
  --procedure NAME Target procedure to modify (default: SP_PROCESS_CLAIMS)
```

## Example Output

```
=====================================================
DE Agent - Data Engineering Schema Change Automation
=====================================================

New Columns to Add:
  - telematics_data (VARIANT): JSON data from vehicle telematics
  - prior_claims_count (NUMBER(10,0)): Count of customer's previous claims
  - assigned_investigator_id (VARCHAR(50)): FK to investigators table

----------------------------------------------------------------------
PHASE 1: DISCOVERY
----------------------------------------------------------------------
Initializing Discovery Agent...
Discovery completed:
  Result length: 15234 characters

==================================================
APPROVAL CHECKPOINT: DISCOVERY
==================================================
Proceed to next phase? [y]es / [n]o / [d]etails: y

----------------------------------------------------------------------
PHASE 2: ANALYSIS
----------------------------------------------------------------------
Analyzing SP_PROCESS_CLAIMS...
Analysis completed:
  Complexity: COMPLEX

----------------------------------------------------------------------
PHASE 3: CODE GENERATION
----------------------------------------------------------------------
Generating ALTER TABLE statements...
  Generated ALTER statements: 892 chars
Modifying SP_PROCESS_CLAIMS using sectional approach...
  Original: 556 lines
  Strategy: sectional
  Modified: 663 lines
  Lines added: 107

----------------------------------------------------------------------
PHASE 5: OUTPUT
----------------------------------------------------------------------
  Saved: generated_code/ddl/alter_tables.sql
  Saved: generated_code/procedures/sp_process_claims_v2.sql
  Saved: generated_code/workflow_summary_CR-2024-001.json

======================================================================
WORKFLOW COMPLETE
======================================================================
Change Request: CR-2024-001
Status: COMPLETED

Generated Files:
  - alter_tables.sql: generated_code/ddl/alter_tables.sql
  - sp_process_claims_v2.sql: generated_code/procedures/sp_process_claims_v2.sql
```

## Project Structure

```
Data-Agent-for-Schema-Handling/
├── main.py                    # CLI entry point
├── requirements.txt           # Python dependencies
├── src/
│   ├── orchestrator.py       # Main workflow coordinator
│   ├── agents/
│   │   ├── discovery_agent.py    # Pipeline exploration
│   │   ├── analysis_agent.py     # Impact analysis
│   │   ├── code_generator_agent.py  # SQL generation
│   │   └── validator_agent.py    # Code validation
│   ├── tools/
│   │   ├── snowflake_tools.py    # @tool decorators for SF queries
│   │   ├── analysis_tools.py     # Analysis helper tools
│   │   ├── code_generation_tools.py  # Code gen tools
│   │   └── validation_tools.py   # Validation tools
│   └── utils/
│       ├── snowflake_client.py   # Snowflake connection wrapper
│       ├── context_manager.py    # Smart chunking & strategy
│       ├── procedure_modifier.py # Sectional procedure editing
│       └── sql_parser.py         # SQL parsing utilities
├── config/
│   └── snowflake_config.json # Snowflake credentials
├── docs/
│   ├── ARCHITECTURE.md       # Pipeline architecture
│   └── AWS_SETUP.md          # AWS/Bedrock setup guide
├── setup/
│   ├── 01_create_infrastructure.sql  # Setup scripts
│   └── ...
├── tests/
│   ├── test_discovery_agent.py
│   ├── test_analysis_agent.py
│   ├── test_code_generator.py
│   ├── test_validator.py
│   ├── test_context_manager.py
│   └── test_procedure_modifier.py
└── generated_code/           # Output directory
    ├── ddl/                  # ALTER TABLE statements
    └── procedures/           # Modified procedures
```

## Configuration

### Environment Variables

Create a `.env` file (copy from `.env.example`):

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

### Adding New Columns

Modify `main.py` or pass programmatically:

```python
new_columns = [
    {
        "name": "my_new_column",
        "type": "VARCHAR(100)",
        "description": "Description for analysis",
        "transformation": "Business logic description"
    }
]

orchestrator = Orchestrator(change_request_id="CR-2024-002")
results = orchestrator.run_full_workflow(
    new_columns=new_columns,
    target_procedure="SP_PROCESS_CLAIMS",
    target_tables=["STAGE.CLAIMS", "DOMAIN.CLAIMS"]
)
```

## Testing

Run individual test files:

```bash
# Test Snowflake connection
python tests/test_snowflake_connection.py

# Test Bedrock/AWS connection
python tests/test_bedrock_connection.py

# Test individual agents
python tests/test_discovery_agent.py
python tests/test_analysis_agent.py
python tests/test_code_generator.py
python tests/test_validator.py

# Test utilities
python tests/test_context_manager.py
python tests/test_procedure_modifier.py
```

## Extending the System

### Adding New Agents

1. Create agent in `src/agents/`:
```python
from strands import Agent
from src.agents.config import AgentConfig

class MyAgent:
    def __init__(self):
        config = AgentConfig()
        self.agent = Agent(
            model=config.get_model(),
            tools=[my_tool],
            system_prompt="Your agent's purpose..."
        )

    def my_method(self, input):
        response = self.agent("Your prompt here")
        return {"result": response}
```

2. Create tools in `src/tools/`:
```python
from strands import tool

@tool
def my_tool(param: str) -> str:
    """Tool description for the LLM."""
    # Implementation
    return result
```

3. Register in orchestrator as needed.

### Adding New Modification Strategies

Edit `src/utils/context_manager.py`:

```python
def select_modification_strategy(self, line_count: int, complexity: str) -> str:
    # Add your custom strategy logic
    if your_condition:
        return "your_strategy"
    ...
```

## Troubleshooting

### "Could not connect to Snowflake"

- Verify `config/snowflake_config.json` exists with correct values
- Check private key path and permissions
- Test connection: `python tests/test_snowflake_connection.py`

### "Bedrock AccessDeniedException"

- Ensure model access is enabled in AWS Bedrock console
- Verify AWS credentials: `aws sts get-caller-identity`
- Check region is `us-east-1`

### "Discovery Agent method signature error"

- The discovery agent's `discover_pipeline()` method takes no parameters
- Uses a default query to explore the full pipeline

### Generated procedure has syntax errors

- The validator flags potential issues but doesn't auto-fix
- Review the validation output and manually correct if needed
- Consider adjusting the transformation logic in `procedure_modifier.py`

## Technology Stack

- **AI/LLM**: Amazon Bedrock with Claude Sonnet 4
- **Agent Framework**: AWS Strands Agents SDK
- **Data Warehouse**: Snowflake
- **Language**: Python 3.10+
- **Authentication**: Snowflake key-pair, AWS IAM

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes with tests
4. Submit a pull request

## License

MIT License - see LICENSE file for details.

## Related Documentation

- [Pipeline Architecture](docs/ARCHITECTURE.md) - Detailed Snowflake pipeline structure
- [AWS Setup Guide](docs/AWS_SETUP.md) - Bedrock and credentials configuration
- [Strands Agents SDK](https://strandsagents.com/) - Agent framework documentation
- [Snowflake Docs](https://docs.snowflake.com/) - Snowflake reference
