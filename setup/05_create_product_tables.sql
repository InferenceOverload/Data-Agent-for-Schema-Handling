-- ============================================================================
-- DE_AGENT_DEMO Product Layer Tables
-- Aggregated, consumer-ready data products
-- ============================================================================

USE ROLE ACCOUNTADMIN;
USE DATABASE DE_AGENT_DEMO;
USE WAREHOUSE DE_AGENT_WH;
USE SCHEMA PRODUCT;

-- ============================================================================
-- PRODUCT.CLAIMS_CURRENT_STATE (50 columns)
-- Current snapshot of claims for operational reporting
-- SCD Type 1 - updates in place
-- ============================================================================
CREATE OR REPLACE TABLE PRODUCT.CLAIMS_CURRENT_STATE (
    -- =========================================================================
    -- Primary identifiers (4 columns)
    -- =========================================================================
    claim_id                    INTEGER         NOT NULL PRIMARY KEY,
    claim_number                VARCHAR(20)     NOT NULL UNIQUE,
    policy_id                   INTEGER         NOT NULL,
    customer_id                 INTEGER         NOT NULL,

    -- =========================================================================
    -- Key dates (6 columns)
    -- =========================================================================
    claim_date                  DATE            NOT NULL,
    loss_date                   DATE            NOT NULL,
    reported_date               DATE            NOT NULL,
    assigned_date               DATE,
    estimated_closure_date      DATE,
    last_activity_date          DATE,

    -- =========================================================================
    -- Financial summary (8 columns)
    -- =========================================================================
    initial_reserve             DECIMAL(12,2),
    current_reserve             DECIMAL(12,2),
    paid_to_date                DECIMAL(12,2),
    outstanding_amount          DECIMAL(12,2),
    total_incurred              DECIMAL(12,2),
    deductible_amount           DECIMAL(10,2),
    expected_total_cost         DECIMAL(12,2),
    recovery_amount             DECIMAL(12,2)   DEFAULT 0,

    -- =========================================================================
    -- Claim classification (6 columns)
    -- =========================================================================
    claim_type                  VARCHAR(10)     NOT NULL,
    claim_category              VARCHAR(30),
    claim_subcategory           VARCHAR(50),
    claim_status                VARCHAR(30)     NOT NULL,
    normalized_status           VARCHAR(20),
    severity_level              VARCHAR(20),

    -- =========================================================================
    -- Policy information (4 columns)
    -- =========================================================================
    policy_number               VARCHAR(20),
    policy_type_name            VARCHAR(20),
    policy_coverage_limit       DECIMAL(12,2),
    policy_status               VARCHAR(20),

    -- =========================================================================
    -- Customer information (5 columns)
    -- =========================================================================
    customer_full_name          VARCHAR(100),
    customer_segment            VARCHAR(20),
    customer_risk_tier          VARCHAR(20),
    customer_state              VARCHAR(2),
    customer_tenure_years       INTEGER,

    -- =========================================================================
    -- Assignment information (4 columns)
    -- =========================================================================
    adjuster_id                 INTEGER,
    adjuster_full_name          VARCHAR(100),
    adjuster_specialization     VARCHAR(30),
    examiner_id                 INTEGER,

    -- =========================================================================
    -- Risk and priority (5 columns)
    -- =========================================================================
    priority_score              INTEGER,
    complexity_score            INTEGER,
    risk_score                  INTEGER,
    fraud_flag                  BOOLEAN,
    litigation_flag             BOOLEAN,

    -- =========================================================================
    -- SLA tracking (4 columns)
    -- =========================================================================
    sla_days                    INTEGER,
    days_open                   INTEGER,
    sla_breach_flag             BOOLEAN,
    days_until_sla_breach       INTEGER,

    -- =========================================================================
    -- Metadata (4 columns)
    -- =========================================================================
    source_system               VARCHAR(50),
    created_timestamp           TIMESTAMP_NTZ,
    last_updated_timestamp      TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP(),
    record_hash                 VARCHAR(64)     -- For change detection
);

COMMENT ON TABLE PRODUCT.CLAIMS_CURRENT_STATE IS 'Current state snapshot of claims - SCD Type 1 - 50 columns';

-- Note: Snowflake uses micro-partitioning and automatic clustering instead of traditional indexes
-- For frequently filtered columns, consider clustering keys if needed:
-- ALTER TABLE PRODUCT.CLAIMS_CURRENT_STATE CLUSTER BY (claim_status, customer_id);

-- ============================================================================
-- PRODUCT.CLAIMS_ANALYTICS
-- Pre-aggregated metrics for analytics and dashboards
-- ============================================================================
CREATE OR REPLACE TABLE PRODUCT.CLAIMS_ANALYTICS (
    -- =========================================================================
    -- Dimension keys (5 columns)
    -- =========================================================================
    analytics_id                INTEGER         NOT NULL PRIMARY KEY AUTOINCREMENT,
    claim_status                VARCHAR(30)     NOT NULL,
    claim_category              VARCHAR(30),
    customer_segment            VARCHAR(20),
    adjuster_region             VARCHAR(50),

    -- =========================================================================
    -- Claim counts (5 columns)
    -- =========================================================================
    total_claims                INTEGER         NOT NULL,
    open_claims                 INTEGER         DEFAULT 0,
    closed_claims               INTEGER         DEFAULT 0,
    pending_claims              INTEGER         DEFAULT 0,
    reopened_claims             INTEGER         DEFAULT 0,

    -- =========================================================================
    -- Financial metrics (6 columns)
    -- =========================================================================
    total_incurred              DECIMAL(14,2),
    total_paid                  DECIMAL(14,2),
    total_outstanding           DECIMAL(14,2),
    avg_reserve                 DECIMAL(12,2),
    max_claim_amount            DECIMAL(12,2),
    min_claim_amount            DECIMAL(12,2),

    -- =========================================================================
    -- Risk metrics (4 columns)
    -- =========================================================================
    claims_with_fraud_flag      INTEGER         DEFAULT 0,
    claims_with_litigation      INTEGER         DEFAULT 0,
    claims_with_subrogation     INTEGER         DEFAULT 0,
    high_severity_claims        INTEGER         DEFAULT 0,

    -- =========================================================================
    -- Duration metrics (4 columns)
    -- =========================================================================
    avg_days_to_close           DECIMAL(8,2),
    avg_days_to_first_contact   DECIMAL(8,2),
    claims_breaching_sla        INTEGER         DEFAULT 0,
    avg_complexity_score        DECIMAL(5,2),

    -- =========================================================================
    -- Time period (3 columns)
    -- =========================================================================
    report_month                DATE,           -- First day of month
    report_quarter              VARCHAR(7),     -- YYYY-Q#
    report_year                 INTEGER,

    -- =========================================================================
    -- Metadata (2 columns)
    -- =========================================================================
    created_timestamp           TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP(),
    last_refreshed_timestamp    TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP()
);

COMMENT ON TABLE PRODUCT.CLAIMS_ANALYTICS IS 'Pre-aggregated claims metrics for analytics';

-- ============================================================================
-- PRODUCT.CLAIMS_DAILY_SNAPSHOT
-- Daily snapshot for trend analysis
-- ============================================================================
CREATE OR REPLACE TABLE PRODUCT.CLAIMS_DAILY_SNAPSHOT (
    snapshot_date               DATE            NOT NULL,
    claim_status                VARCHAR(30)     NOT NULL,
    claim_category              VARCHAR(30),

    -- Counts
    total_claims                INTEGER         NOT NULL,
    new_claims_today            INTEGER         DEFAULT 0,
    closed_today                INTEGER         DEFAULT 0,

    -- Financials
    total_incurred              DECIMAL(14,2),
    total_paid                  DECIMAL(14,2),
    total_outstanding           DECIMAL(14,2),

    -- Averages
    avg_age_days                DECIMAL(8,2),
    avg_reserve                 DECIMAL(12,2),

    -- Metadata
    created_timestamp           TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP(),

    PRIMARY KEY (snapshot_date, claim_status, claim_category)
);

COMMENT ON TABLE PRODUCT.CLAIMS_DAILY_SNAPSHOT IS 'Daily claims snapshot for trend analysis';

-- ============================================================================
-- VERIFICATION
-- ============================================================================
SELECT 'PRODUCT tables created (empty - to be populated by pipeline)' AS STATUS;
