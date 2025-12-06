# DE_AGENT_DEMO Architecture Documentation

## Overview

This document describes the architecture of the Hartford Insurance Claims Processing Pipeline, a Snowflake-based data engineering solution that demonstrates enterprise patterns for claims data management. It also covers the AI agent system that automates schema change management.

---

## Agent Architecture

The DE Agent system uses a multi-agent architecture powered by AWS Strands Agents SDK and Amazon Bedrock (Claude).

### Agent Workflow

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           ORCHESTRATOR                                   │
│                 (src/orchestrator.py - Orchestrator class)              │
│                                                                          │
│  Coordinates 4 agents with human approval checkpoints between phases    │
│  Manages state: discovery → analysis → code_gen → validation → output  │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
    ┌───────────────────────────────┼───────────────────────────────┐
    │                               │                               │
    ▼                               ▼                               ▼
┌─────────────┐           ┌─────────────────┐           ┌─────────────────┐
│  DISCOVERY  │           │    ANALYSIS     │           │  CODE GENERATOR │
│    AGENT    │──────────▶│      AGENT      │──────────▶│      AGENT      │
│             │           │                 │           │                 │
│ Explores SF │           │ Determines      │           │ Generates       │
│ metadata    │           │ impact &        │           │ ALTER TABLE &   │
│             │           │ modification    │           │ procedure       │
│             │           │ locations       │           │ modifications   │
└─────────────┘           └─────────────────┘           └─────────────────┘
                                                                │
                                                                ▼
                                                    ┌─────────────────┐
                                                    │    VALIDATOR    │
                                                    │      AGENT      │
                                                    │                 │
                                                    │ Checks SQL      │
                                                    │ syntax & logic  │
                                                    └─────────────────┘
```

### Agent Details

| Agent | File | Purpose | Key Methods |
|-------|------|---------|-------------|
| **Discovery Agent** | `src/agents/discovery_agent.py` | Explores Snowflake to map pipeline structure | `discover_pipeline()` |
| **Analysis Agent** | `src/agents/analysis_agent.py` | Analyzes procedure for modification points | `analyze_procedure_impact()` |
| **Code Generator** | `src/agents/code_generator_agent.py` | Generates SQL code | `generate_alter_statements()` |
| **Validator Agent** | `src/agents/validator_agent.py` | Validates generated SQL | `quick_validate()` |

### Tools (Strands SDK @tool decorators)

| Tool File | Tools Provided |
|-----------|----------------|
| `src/tools/snowflake_tools.py` | `fetch_ddl`, `execute_query`, `get_table_columns` |
| `src/tools/analysis_tools.py` | `analyze_procedure_structure`, `find_modification_points` |
| `src/tools/code_generation_tools.py` | `generate_alter_statements`, `modify_procedure_section` |
| `src/tools/validation_tools.py` | `validate_syntax`, `check_balanced_parentheses` |

### Context Management Strategy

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
                             │
                             ▼
              ┌──────────────────────────────┐
              │ test_driven_sectional        │
              │ (large procedures)           │
              └──────────────────────────────┘
```

### Procedure Modification Approach

The system modifies procedures **bottom-to-top** by line number to preserve line references:

```
SP_PROCESS_CLAIMS (556 lines) → Modified (663 lines)

Modification Order:
────────────────────────────────────────────────
1. SCD Change Detection Logic   (lines 520-540)
   ↓ Add new column comparisons
────────────────────────────────────────────────
2. INSERT Statements            (lines 380-420)
   ↓ Add columns to INSERT/SELECT
────────────────────────────────────────────────
3. Transformation Logic         (lines 200-300)
   ↓ Add derived column calculations
────────────────────────────────────────────────
4. Validation Rules             (lines 120-180)
   ↓ Add new validation checks
────────────────────────────────────────────────
5. Variable Declarations        (lines 30-50)
   ↓ Add new counter variables
────────────────────────────────────────────────
```

---

## Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                              CLAIMS PROCESSING PIPELINE                                 │
└─────────────────────────────────────────────────────────────────────────────────────────┘

    ┌─────────────────┐
    │  SOURCE SYSTEMS │
    │  (External)     │
    └────────┬────────┘
             │
             │  Raw claims data (JSON, flat files, APIs)
             ▼
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│  STAGE LAYER                                                            Schema: STAGE   │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                         │
│    ┌─────────────────────────────────────────────────────────────────────────────┐     │
│    │  STAGE.CLAIMS                                                               │     │
│    │  ├─ 35 columns (raw from source)                                            │     │
│    │  ├─ No transformations                                                      │     │
│    │  ├─ Audit columns: created_timestamp, modified_timestamp, source_system     │     │
│    │  └─ Current rows: 500                                                       │     │
│    └─────────────────────────────────────────────────────────────────────────────┘     │
│                                                                                         │
└─────────────────────────────────────────────────────────────────────────────────────────┘
             │
             │  SP_PROCESS_CLAIMS (Stored Procedure)
             │  - Data validation
             │  - Business rules
             │  - SCD Type 2 logic
             ▼
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│  DOMAIN LAYER                                                          Schema: DOMAIN   │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                         │
│    ┌─────────────────────────────────────────────────────────────────────────────┐     │
│    │  DOMAIN.CLAIMS (SCD Type 2)                                                 │     │
│    │  ├─ 49 columns (cleansed + derived + SCD)                                   │     │
│    │  ├─ SCD columns: scd_effective_date, scd_end_date, is_current, scd_version  │     │
│    │  ├─ Derived: days_to_report, complexity_score, normalized_status, etc.      │     │
│    │  └─ Current rows: 500 (versions tracked)                                    │     │
│    └─────────────────────────────────────────────────────────────────────────────┘     │
│                                          │                                              │
│                                          │ STREAM: STREAM_CLAIMS_CHANGES (CDC)          │
│                                          ▼                                              │
│    ┌─────────────────────────────────────────────────────────────────────────────┐     │
│    │  DOMAIN.CLAIMS_ENRICHED                                                     │     │
│    │  ├─ 70 columns (base + enrichment)                                          │     │
│    │  ├─ Joins: POLICIES, CUSTOMERS, ADJUSTERS, CLAIM_TYPES                      │     │
│    │  ├─ Derived: severity_level, priority_score, risk_score, SLA tracking       │     │
│    │  └─ Populated by: TASK_ENRICH_CLAIMS                                        │     │
│    └─────────────────────────────────────────────────────────────────────────────┘     │
│                                          │                                              │
│                                          │ STREAM: STREAM_ENRICHED_CHANGES (CDC)        │
│                                          ▼                                              │
│    ┌─────────────────────────────────────────────────────────────────────────────┐     │
│    │  AUDIT TABLES                                                               │     │
│    │  ├─ DOMAIN.PROCESSING_LOG - Batch processing history                        │     │
│    │  ├─ DOMAIN.ERROR_LOG - Validation errors and warnings                       │     │
│    │  └─ DOMAIN.BATCH_CONTROL - Batch execution tracking                         │     │
│    └─────────────────────────────────────────────────────────────────────────────┘     │
│                                                                                         │
└─────────────────────────────────────────────────────────────────────────────────────────┘
             │
             │  TASK_LOAD_PRODUCT_CURRENT
             ▼
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│  PRODUCT LAYER                                                        Schema: PRODUCT   │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                         │
│    ┌─────────────────────────────────────────────────────────────────────────────┐     │
│    │  PRODUCT.CLAIMS_CURRENT_STATE                                               │     │
│    │  ├─ 48 columns (consumer-ready)                                             │     │
│    │  ├─ One row per claim (current state only)                                  │     │
│    │  ├─ Includes: SLA tracking, risk scores, assignment info                    │     │
│    │  └─ Populated by: TASK_LOAD_PRODUCT_CURRENT                                 │     │
│    └─────────────────────────────────────────────────────────────────────────────┘     │
│                                          │                                              │
│                                          │ TASK_AGGREGATE_ANALYTICS                     │
│                                          ▼                                              │
│    ┌─────────────────────────────────────────────────────────────────────────────┐     │
│    │  PRODUCT.CLAIMS_ANALYTICS                                                   │     │
│    │  ├─ 28 columns (pre-aggregated metrics)                                     │     │
│    │  ├─ Grouped by: status, category, segment, region                          │     │
│    │  ├─ Metrics: counts, amounts, averages, SLA breaches                        │     │
│    │  └─ Populated by: TASK_AGGREGATE_ANALYTICS                                  │     │
│    └─────────────────────────────────────────────────────────────────────────────┘     │
│                                                                                         │
│    ┌─────────────────────────────────────────────────────────────────────────────┐     │
│    │  PRODUCT.CLAIMS_DAILY_SNAPSHOT                                              │     │
│    │  ├─ 15 columns (point-in-time snapshots)                                    │     │
│    │  └─ For trend analysis and historical reporting                             │     │
│    └─────────────────────────────────────────────────────────────────────────────┘     │
│                                                                                         │
└─────────────────────────────────────────────────────────────────────────────────────────┘
             │
             ▼
    ┌─────────────────┐
    │  CONSUMERS      │
    │  - BI Dashboards│
    │  - Reports      │
    │  - APIs         │
    └─────────────────┘


┌─────────────────────────────────────────────────────────────────────────────────────────┐
│  REFERENCE DATA                                                           Schema: REF   │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                         │
│    ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐                    │
│    │ REF.CUSTOMERS    │  │ REF.POLICIES     │  │ REF.ADJUSTERS    │                    │
│    │ (300 rows)       │  │ (500 rows)       │  │ (50 rows)        │                    │
│    │ 15 columns       │  │ 12 columns       │  │ 10 columns       │                    │
│    └──────────────────┘  └──────────────────┘  └──────────────────┘                    │
│                                                                                         │
│    ┌──────────────────┐  ┌──────────────────┐                                          │
│    │ REF.CLAIM_TYPES  │  │ REF.INVESTIGATORS│                                          │
│    │ (29 rows)        │  │ (20 rows)        │                                          │
│    │ 10 columns       │  │ 10 columns       │                                          │
│    └──────────────────┘  └──────────────────┘                                          │
│                                                                                         │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## Layer Responsibilities

### STAGE Layer
**Purpose:** Raw data landing zone - data as received from source systems

| Responsibility | Description |
|----------------|-------------|
| Data Ingestion | Accept data from any source without transformation |
| Schema Preservation | Maintain source system column names and types |
| Audit Trail | Track when data arrived and from which source |
| Temporary Storage | Data may be truncated after processing |

**Key Principles:**
- Never transform data in STAGE
- Always include audit columns (created_timestamp, source_system)
- Use as-is data types from source (or VARIANT for JSON)
- No business logic or derived columns

### DOMAIN Layer
**Purpose:** Cleansed, conformed, business-ready data with full history

| Responsibility | Description |
|----------------|-------------|
| Data Validation | Enforce data quality rules and log errors |
| Business Rules | Apply Hartford-specific transformations |
| SCD Type 2 | Track all historical changes to claims |
| Enrichment | Join with reference data for context |
| Normalization | Standardize codes, statuses, and formats |

**Key Principles:**
- All transformations documented and auditable
- SCD Type 2 for historical tracking
- Streams capture all changes (CDC)
- Business logic centralized in stored procedure

### PRODUCT Layer
**Purpose:** Consumer-ready data optimized for specific use cases

| Responsibility | Description |
|----------------|-------------|
| Denormalization | Flatten data for easy consumption |
| Aggregation | Pre-compute common metrics |
| Current State | Provide latest version only |
| Performance | Optimize for query patterns |

**Key Principles:**
- One table per use case (current state, analytics, snapshots)
- No history (that's in DOMAIN)
- Pre-aggregated for common queries
- Designed for BI tools and dashboards

### REF Layer
**Purpose:** Master reference data used for lookups and enrichment

| Responsibility | Description |
|----------------|-------------|
| Master Data | Single source of truth for entities |
| Slow-Changing | Updated infrequently (manually) |
| Lookups | Enable joins for enrichment |

---

## Task Dependencies

```
                    TASK DEPENDENCY CHAIN
    ════════════════════════════════════════════════════

    STREAM: DOMAIN.STREAM_CLAIMS_CHANGES
    └─ Captures: INSERT, UPDATE, DELETE on DOMAIN.CLAIMS
    └─ Used by: TASK_ENRICH_CLAIMS (WHEN condition)
                        │
                        ▼
    ┌─────────────────────────────────────────────────────────┐
    │  TASK: DOMAIN.TASK_ENRICH_CLAIMS                        │
    │  ════════════════════════════════════════════════════   │
    │  Type: ROOT TASK                                        │
    │  Schedule: EVERY 5 MINUTES                              │
    │  Condition: SYSTEM$STREAM_HAS_DATA('STREAM_CLAIMS')     │
    │  Warehouse: DE_AGENT_WH                                 │
    │                                                         │
    │  Action:                                                │
    │    MERGE INTO DOMAIN.CLAIMS_ENRICHED                    │
    │    - Joins with REF.POLICIES, CUSTOMERS, ADJUSTERS      │
    │    - Calculates: severity, priority, risk scores        │
    │    - Derives: SLA tracking, estimated closure           │
    │                                                         │
    │  Output: Updated DOMAIN.CLAIMS_ENRICHED                 │
    └─────────────────────────────────────────────────────────┘
                        │
                        │ AFTER (predecessor)
                        ▼
    ┌─────────────────────────────────────────────────────────┐
    │  TASK: DOMAIN.TASK_LOAD_PRODUCT_CURRENT                 │
    │  ════════════════════════════════════════════════════   │
    │  Type: CHILD TASK                                       │
    │  Predecessor: TASK_ENRICH_CLAIMS                        │
    │  Warehouse: DE_AGENT_WH                                 │
    │                                                         │
    │  Action:                                                │
    │    MERGE INTO PRODUCT.CLAIMS_CURRENT_STATE              │
    │    - Reads from STREAM_ENRICHED_CHANGES                 │
    │    - Upserts based on claim_id                          │
    │    - Uses record_hash for change detection              │
    │                                                         │
    │  Output: Updated PRODUCT.CLAIMS_CURRENT_STATE           │
    └─────────────────────────────────────────────────────────┘
                        │
                        │ AFTER (predecessor)
                        ▼
    ┌─────────────────────────────────────────────────────────┐
    │  TASK: DOMAIN.TASK_AGGREGATE_ANALYTICS                  │
    │  ════════════════════════════════════════════════════   │
    │  Type: CHILD TASK                                       │
    │  Predecessor: TASK_LOAD_PRODUCT_CURRENT                 │
    │  Warehouse: DE_AGENT_WH                                 │
    │                                                         │
    │  Action:                                                │
    │    TRUNCATE + INSERT INTO PRODUCT.CLAIMS_ANALYTICS      │
    │    - Full refresh of aggregations                       │
    │    - Groups by: status, category, segment, region       │
    │    - Computes: counts, sums, averages                   │
    │                                                         │
    │  Output: Refreshed PRODUCT.CLAIMS_ANALYTICS             │
    └─────────────────────────────────────────────────────────┘


    TASK MANAGEMENT COMMANDS
    ════════════════════════

    -- Resume tasks (child first, then root)
    ALTER TASK DOMAIN.TASK_AGGREGATE_ANALYTICS RESUME;
    ALTER TASK DOMAIN.TASK_LOAD_PRODUCT_CURRENT RESUME;
    ALTER TASK DOMAIN.TASK_ENRICH_CLAIMS RESUME;

    -- Suspend tasks (root first, then children)
    ALTER TASK DOMAIN.TASK_ENRICH_CLAIMS SUSPEND;
    ALTER TASK DOMAIN.TASK_LOAD_PRODUCT_CURRENT SUSPEND;
    ALTER TASK DOMAIN.TASK_AGGREGATE_ANALYTICS SUSPEND;

    -- Manual execution (for testing)
    EXECUTE TASK DOMAIN.TASK_ENRICH_CLAIMS;

    -- Check task history
    SELECT * FROM TABLE(INFORMATION_SCHEMA.TASK_HISTORY())
    WHERE DATABASE_NAME = 'DE_AGENT_DEMO'
    ORDER BY SCHEDULED_TIME DESC LIMIT 20;
```

---

## Current Object Inventory

### Database: DE_AGENT_DEMO

#### Schemas
| Schema | Purpose | Object Count |
|--------|---------|--------------|
| STAGE | Raw data landing | 1 table |
| DOMAIN | Business logic layer | 5 tables, 1 procedure, 2 streams, 3 tasks |
| PRODUCT | Consumer layer | 3 tables |
| REF | Reference data | 5 tables |

#### Tables

| Schema | Table | Columns | Rows | Description |
|--------|-------|---------|------|-------------|
| STAGE | CLAIMS | 35 | 500 | Raw claims from source |
| DOMAIN | CLAIMS | 49 | 500 | Cleansed claims with SCD Type 2 |
| DOMAIN | CLAIMS_ENRICHED | 70 | 0* | Enriched with reference data |
| DOMAIN | PROCESSING_LOG | 8 | - | Batch processing audit |
| DOMAIN | ERROR_LOG | 9 | - | Validation errors |
| DOMAIN | BATCH_CONTROL | 6 | - | Batch execution control |
| PRODUCT | CLAIMS_CURRENT_STATE | 48 | 0* | Current state for consumers |
| PRODUCT | CLAIMS_ANALYTICS | 28 | 0* | Pre-aggregated metrics |
| PRODUCT | CLAIMS_DAILY_SNAPSHOT | 15 | 0* | Point-in-time snapshots |
| REF | CUSTOMERS | 15 | 300 | Customer master data |
| REF | POLICIES | 12 | 500 | Policy master data |
| REF | ADJUSTERS | 10 | 50 | Adjuster master data |
| REF | CLAIM_TYPES | 10 | 29 | Claim type reference |
| REF | INVESTIGATORS | 10 | 20 | Investigator master data |

*Populated by task chain when resumed

#### Streams
| Stream | Source Table | Type | Purpose |
|--------|--------------|------|---------|
| STREAM_CLAIMS_CHANGES | DOMAIN.CLAIMS | Standard | CDC for enrichment task |
| STREAM_ENRICHED_CHANGES | DOMAIN.CLAIMS_ENRICHED | Standard | CDC for product loading |

#### Tasks
| Task | Type | Schedule/Predecessor | State |
|------|------|---------------------|-------|
| TASK_ENRICH_CLAIMS | Root | Every 5 min (when stream has data) | Suspended |
| TASK_LOAD_PRODUCT_CURRENT | Child | After TASK_ENRICH_CLAIMS | Suspended |
| TASK_AGGREGATE_ANALYTICS | Child | After TASK_LOAD_PRODUCT_CURRENT | Suspended |

#### Stored Procedures
| Procedure | Schema | Purpose |
|-----------|--------|---------|
| SP_PROCESS_CLAIMS | DOMAIN | Main ETL logic with validation, business rules, SCD |

#### Warehouse
| Warehouse | Size | Auto-Suspend | Purpose |
|-----------|------|--------------|---------|
| DE_AGENT_WH | X-Small | 60 seconds | All pipeline operations |

---

## Naming Conventions

### General Rules
- Use UPPER_SNAKE_CASE for all Snowflake objects
- Use lowercase_snake_case for column names
- Prefix procedures with `SP_`
- Prefix streams with `STREAM_`
- Prefix tasks with `TASK_`

### Table Naming
```
{SCHEMA}.{ENTITY}[_{QUALIFIER}]

Examples:
  STAGE.CLAIMS           - Raw claims
  DOMAIN.CLAIMS          - Cleansed claims
  DOMAIN.CLAIMS_ENRICHED - Claims with reference data
  PRODUCT.CLAIMS_CURRENT_STATE - Latest claim state
  PRODUCT.CLAIMS_ANALYTICS     - Aggregated metrics
  REF.CUSTOMERS          - Customer master
```

### Column Naming
```
{entity}_{attribute}     - For enriched/derived columns
{attribute}              - For base columns

Examples:
  claim_id               - Base identifier
  customer_full_name     - Enriched from REF.CUSTOMERS
  policy_coverage_limit  - Enriched from REF.POLICIES
  scd_effective_date     - SCD Type 2 column
  enriched_timestamp     - Audit column
```

### SCD Type 2 Columns
All SCD-tracked tables include:
```sql
scd_effective_date   DATE           -- When version became active
scd_end_date         DATE           -- When version expired (9999-12-31 = current)
is_current           BOOLEAN        -- TRUE for latest version
scd_version          INTEGER        -- Version number (1, 2, 3...)
```

### Audit Columns
All tables should include:
```sql
created_timestamp      TIMESTAMP_NTZ  -- When record was created
modified_timestamp     TIMESTAMP_NTZ  -- When record was last modified
source_system          VARCHAR(50)    -- Origin system identifier
```

---

## Configuration

### Snowflake Connection
Location: `config/snowflake_config.json`
```json
{
  "account": "MXZJXJJ-AM75668",
  "user": "IMPERFECTO",
  "private_key_path": "~/.snowflake/rsa_key.p8",
  "role": "ACCOUNTADMIN",
  "warehouse": "DE_AGENT_WH",
  "database": "DE_AGENT_DEMO",
  "schema": "STAGE"
}
```

### Setup Scripts
Located in `setup/` directory:
```
01_create_infrastructure.sql  - Warehouse, database, schemas
02_create_reference_tables.sql - REF tables with sample data
03_create_stage_tables.sql    - STAGE.CLAIMS with sample data
04_create_domain_tables.sql   - DOMAIN tables
05_create_product_tables.sql  - PRODUCT tables
06_alter_domain_for_scd.sql   - Add SCD Type 2 columns
07_create_procedures.sql      - SP_PROCESS_CLAIMS
08_create_audit_tables.sql    - Logging tables
09_create_streams.sql         - CDC streams
10_create_tasks.sql           - Task chain (use create_all_tasks.py)
```

---

## Key Design Decisions

1. **SCD Type 2 in DOMAIN only**: History tracked at business entity level, not raw or aggregated
2. **Tasks in same schema**: Snowflake requires task graphs to be in single schema (all in DOMAIN)
3. **Streams for CDC**: Efficient change detection without full table scans
4. **MERGE for idempotency**: Tasks use MERGE to handle reruns safely
5. **Stored procedure for complex logic**: SP_PROCESS_CLAIMS handles validation and business rules
6. **Separate enriched table**: CLAIMS_ENRICHED allows different refresh cadence from SCD table
7. **Pre-aggregated analytics**: CLAIMS_ANALYTICS optimized for dashboard queries

---

## Utility Modules

### ContextManager (`src/utils/context_manager.py`)

Manages intelligent strategy selection for procedure modifications:

| Method | Purpose |
|--------|---------|
| `assess_modification_complexity()` | Evaluates changes → "simple" / "medium" / "complex" |
| `select_modification_strategy()` | Picks approach based on size & complexity |
| `chunk_by_section_markers()` | Splits DDL by comment markers |
| `create_modification_outline()` | Generates modification plan for agent |

### ProcedureModifier (`src/utils/procedure_modifier.py`)

Handles sectional modifications of stored procedures:

| Function | Purpose |
|----------|---------|
| `modify_procedure_from_ddl()` | Main entry: takes DDL + new columns → modified DDL |
| `parse_procedure_sections()` | Identifies logical sections (variables, CTEs, INSERTs) |
| `apply_modifications()` | Inserts changes at correct locations |

### SnowflakeClient (`src/utils/snowflake_client.py`)

Connection wrapper with key-pair authentication:

```python
with SnowflakeClient() as client:
    ddl = client.fetch_ddl("PROCEDURE", "SP_PROCESS_CLAIMS(VARCHAR)")
    results = client.execute_query("SELECT * FROM STAGE.CLAIMS LIMIT 10")
```

---

## File Locations Summary

```
src/
├── orchestrator.py           # Main workflow coordinator
├── agents/
│   ├── __init__.py          # Agent exports
│   ├── config.py            # AgentConfig (Bedrock model settings)
│   ├── discovery_agent.py   # Pipeline exploration agent
│   ├── analysis_agent.py    # Impact analysis agent
│   ├── code_generator_agent.py  # SQL generation agent
│   └── validator_agent.py   # Validation agent
├── tools/
│   ├── __init__.py          # Tool exports
│   ├── snowflake_tools.py   # fetch_ddl, execute_query, get_table_columns
│   ├── analysis_tools.py    # analyze_procedure_structure
│   ├── code_generation_tools.py  # generate_alter_statements
│   └── validation_tools.py  # validate_syntax, quick_validate
└── utils/
    ├── __init__.py          # Utility exports
    ├── snowflake_client.py  # Snowflake connection wrapper
    ├── context_manager.py   # Strategy selection & chunking
    ├── procedure_modifier.py # Sectional procedure editing
    ├── sql_parser.py        # SQL parsing helpers
    ├── discovery_utils.py   # Discovery helper functions
    └── code_generator_utils.py  # Code gen helper functions
```

---

## Related Documents

- [Mapping Document Schema](./mapping_document_schema.json) - JSON schema for change requests
- [Mapping Document Example](./mapping_document_example.json) - Example adding 3 new columns
- [AWS Setup Guide](./AWS_SETUP.md) - Bedrock and credentials configuration
- [README](../README.md) - Getting started and usage
