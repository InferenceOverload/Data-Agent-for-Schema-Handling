-- ============================================================================
-- DE_AGENT_DEMO - Audit and Error Logging Tables
-- For procedure execution tracking and data quality monitoring
-- ============================================================================

USE ROLE ACCOUNTADMIN;
USE DATABASE DE_AGENT_DEMO;
USE WAREHOUSE DE_AGENT_WH;
USE SCHEMA DOMAIN;

-- ============================================================================
-- DOMAIN.PROCESSING_LOG
-- Audit trail for procedure executions
-- ============================================================================
CREATE OR REPLACE TABLE DOMAIN.PROCESSING_LOG (
    log_id                      INTEGER         NOT NULL AUTOINCREMENT PRIMARY KEY,
    batch_id                    VARCHAR(50)     NOT NULL,
    procedure_name              VARCHAR(100)    NOT NULL,
    execution_status            VARCHAR(20)     NOT NULL,  -- STARTED, COMPLETED, FAILED

    -- Timing
    start_timestamp             TIMESTAMP_NTZ   NOT NULL,
    end_timestamp               TIMESTAMP_NTZ,
    duration_seconds            INTEGER,

    -- Record counts
    records_processed           INTEGER         DEFAULT 0,
    records_inserted            INTEGER         DEFAULT 0,
    records_updated             INTEGER         DEFAULT 0,
    records_expired             INTEGER         DEFAULT 0,
    records_skipped             INTEGER         DEFAULT 0,
    records_errored             INTEGER         DEFAULT 0,

    -- Details
    step_name                   VARCHAR(100),
    step_details                VARCHAR(2000),
    error_message               VARCHAR(4000),

    -- Metadata
    executed_by                 VARCHAR(100)    DEFAULT CURRENT_USER(),
    execution_role              VARCHAR(100)    DEFAULT CURRENT_ROLE(),
    created_timestamp           TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP()
);

COMMENT ON TABLE DOMAIN.PROCESSING_LOG IS 'Audit trail for ETL procedure executions';

-- ============================================================================
-- DOMAIN.ERROR_LOG
-- Data quality and validation errors
-- ============================================================================
CREATE OR REPLACE TABLE DOMAIN.ERROR_LOG (
    error_id                    INTEGER         NOT NULL AUTOINCREMENT PRIMARY KEY,
    batch_id                    VARCHAR(50)     NOT NULL,
    source_table                VARCHAR(100)    NOT NULL,
    source_record_id            INTEGER,
    source_claim_number         VARCHAR(20),

    -- Error classification
    error_category              VARCHAR(50)     NOT NULL,  -- VALIDATION, REFERENTIAL, BUSINESS_RULE, SYSTEM
    error_code                  VARCHAR(20)     NOT NULL,
    error_severity              VARCHAR(20)     NOT NULL,  -- WARNING, ERROR, CRITICAL
    error_message               VARCHAR(2000)   NOT NULL,

    -- Context
    field_name                  VARCHAR(100),
    field_value                 VARCHAR(500),
    expected_value              VARCHAR(500),

    -- Resolution
    is_resolved                 BOOLEAN         DEFAULT FALSE,
    resolution_action           VARCHAR(500),
    resolved_by                 VARCHAR(100),
    resolved_timestamp          TIMESTAMP_NTZ,

    -- Metadata
    created_timestamp           TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP(),
    created_by                  VARCHAR(100)    DEFAULT CURRENT_USER()
);

COMMENT ON TABLE DOMAIN.ERROR_LOG IS 'Data quality and validation errors from ETL processing';

-- ============================================================================
-- DOMAIN.BATCH_CONTROL
-- Track batch processing status
-- ============================================================================
CREATE OR REPLACE TABLE DOMAIN.BATCH_CONTROL (
    batch_id                    VARCHAR(50)     NOT NULL PRIMARY KEY,
    batch_type                  VARCHAR(50)     NOT NULL,  -- FULL, INCREMENTAL, REPROCESS
    source_system               VARCHAR(50)     NOT NULL,

    -- Status
    batch_status                VARCHAR(20)     NOT NULL,  -- PENDING, RUNNING, COMPLETED, FAILED

    -- Scope
    record_count_source         INTEGER,
    record_count_processed      INTEGER,
    data_start_date             DATE,
    data_end_date               DATE,

    -- Timing
    scheduled_timestamp         TIMESTAMP_NTZ,
    started_timestamp           TIMESTAMP_NTZ,
    completed_timestamp         TIMESTAMP_NTZ,

    -- Metadata
    created_by                  VARCHAR(100)    DEFAULT CURRENT_USER(),
    created_timestamp           TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP(),
    updated_timestamp           TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP()
);

COMMENT ON TABLE DOMAIN.BATCH_CONTROL IS 'Batch processing control and status tracking';

-- ============================================================================
-- Create indexes for common query patterns (using clustering)
-- ============================================================================

-- ============================================================================
-- VERIFICATION
-- ============================================================================
SELECT 'Audit and error logging tables created' AS STATUS;
