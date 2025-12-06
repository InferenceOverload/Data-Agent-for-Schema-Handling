-- ============================================================================
-- DE_AGENT_DEMO Domain Layer Tables
-- Cleansed, conformed business entities
-- ============================================================================

USE ROLE ACCOUNTADMIN;
USE DATABASE DE_AGENT_DEMO;
USE WAREHOUSE DE_AGENT_WH;
USE SCHEMA DOMAIN;

-- ============================================================================
-- DOMAIN.CLAIMS (45 columns)
-- Cleansed claims with derived attributes
-- ============================================================================
CREATE OR REPLACE TABLE DOMAIN.CLAIMS (
    -- Core identifiers (4 columns) - from STAGE
    claim_id                    INTEGER         NOT NULL PRIMARY KEY,
    claim_number                VARCHAR(20)     NOT NULL UNIQUE,
    policy_id                   INTEGER         NOT NULL,
    customer_id                 INTEGER         NOT NULL,

    -- Dates (5 columns) - from STAGE
    claim_date                  DATE            NOT NULL,
    loss_date                   DATE            NOT NULL,
    reported_date               DATE            NOT NULL,
    first_contact_date          DATE,
    inspection_date             DATE,

    -- Amounts (5 columns) - from STAGE
    initial_reserve             DECIMAL(12,2),
    paid_amount                 DECIMAL(12,2)   DEFAULT 0,
    outstanding_reserve         DECIMAL(12,2),
    total_incurred              DECIMAL(12,2),
    deductible_amount           DECIMAL(10,2),

    -- Claim details (5 columns) - from STAGE
    claim_type                  VARCHAR(10)     NOT NULL,
    claim_status                VARCHAR(30)     NOT NULL,
    loss_location               VARCHAR(200),
    loss_description            VARCHAR(1000),
    cause_of_loss               VARCHAR(100),

    -- Reporter information (4 columns) - from STAGE
    reporter_name               VARCHAR(100),
    reporter_phone              VARCHAR(20),
    reporter_email              VARCHAR(100),
    reporter_relationship       VARCHAR(50),

    -- Assignment (3 columns) - from STAGE
    adjuster_id                 INTEGER,
    examiner_id                 INTEGER,
    assigned_date               DATE,

    -- Flags (4 columns) - from STAGE
    fraud_flag                  BOOLEAN         DEFAULT FALSE,
    subrogation_flag            BOOLEAN         DEFAULT FALSE,
    litigation_flag             BOOLEAN         DEFAULT FALSE,
    catastrophe_flag            BOOLEAN         DEFAULT FALSE,

    -- Audit columns from STAGE (5 columns)
    created_timestamp           TIMESTAMP_NTZ   NOT NULL,
    modified_timestamp          TIMESTAMP_NTZ   NOT NULL,
    source_system               VARCHAR(50)     NOT NULL,
    batch_id                    VARCHAR(50),
    record_version              INTEGER,

    -- =========================================================================
    -- DERIVED COLUMNS (10 columns) - Added in Domain layer
    -- =========================================================================

    -- Time-based derived (3 columns)
    days_to_report              INTEGER,        -- Days between loss_date and reported_date
    age_of_claim                INTEGER,        -- Days since claim_date
    days_since_last_update      INTEGER,        -- Days since modified_timestamp

    -- Complexity and scoring (2 columns)
    complexity_score            INTEGER,        -- 1-10 based on flags, amounts, type
    data_quality_score          INTEGER,        -- 0-100 based on completeness

    -- Normalized values (2 columns)
    normalized_status           VARCHAR(20),    -- Simplified status: Open/Pending/Closed
    normalized_type             VARCHAR(20),    -- Category: Auto/Property/Life

    -- Customer history (2 columns)
    previous_claim_count        INTEGER,        -- Customer's prior claims
    customer_claim_frequency    VARCHAR(20),    -- Low/Medium/High based on history

    -- Processing metadata (1 column)
    domain_processed_timestamp  TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP()
);

COMMENT ON TABLE DOMAIN.CLAIMS IS 'Cleansed claims with derived attributes - 45 columns';

-- ============================================================================
-- DOMAIN.CLAIMS_ENRICHED (60 columns)
-- Fully enriched claims with joined reference data
-- ============================================================================
CREATE OR REPLACE TABLE DOMAIN.CLAIMS_ENRICHED (
    -- =========================================================================
    -- All 45 columns from DOMAIN.CLAIMS
    -- =========================================================================

    -- Core identifiers (4 columns)
    claim_id                    INTEGER         NOT NULL PRIMARY KEY,
    claim_number                VARCHAR(20)     NOT NULL UNIQUE,
    policy_id                   INTEGER         NOT NULL,
    customer_id                 INTEGER         NOT NULL,

    -- Dates (5 columns)
    claim_date                  DATE            NOT NULL,
    loss_date                   DATE            NOT NULL,
    reported_date               DATE            NOT NULL,
    first_contact_date          DATE,
    inspection_date             DATE,

    -- Amounts (5 columns)
    initial_reserve             DECIMAL(12,2),
    paid_amount                 DECIMAL(12,2),
    outstanding_reserve         DECIMAL(12,2),
    total_incurred              DECIMAL(12,2),
    deductible_amount           DECIMAL(10,2),

    -- Claim details (5 columns)
    claim_type                  VARCHAR(10)     NOT NULL,
    claim_status                VARCHAR(30)     NOT NULL,
    loss_location               VARCHAR(200),
    loss_description            VARCHAR(1000),
    cause_of_loss               VARCHAR(100),

    -- Reporter information (4 columns)
    reporter_name               VARCHAR(100),
    reporter_phone              VARCHAR(20),
    reporter_email              VARCHAR(100),
    reporter_relationship       VARCHAR(50),

    -- Assignment (3 columns)
    adjuster_id                 INTEGER,
    examiner_id                 INTEGER,
    assigned_date               DATE,

    -- Flags (4 columns)
    fraud_flag                  BOOLEAN,
    subrogation_flag            BOOLEAN,
    litigation_flag             BOOLEAN,
    catastrophe_flag            BOOLEAN,

    -- Audit (4 columns)
    created_timestamp           TIMESTAMP_NTZ,
    modified_timestamp          TIMESTAMP_NTZ,
    source_system               VARCHAR(50),
    batch_id                    VARCHAR(50),

    -- Derived (10 columns)
    days_to_report              INTEGER,
    age_of_claim                INTEGER,
    days_since_last_update      INTEGER,
    complexity_score            INTEGER,
    data_quality_score          INTEGER,
    normalized_status           VARCHAR(20),
    normalized_type             VARCHAR(20),
    previous_claim_count        INTEGER,
    customer_claim_frequency    VARCHAR(20),
    domain_processed_timestamp  TIMESTAMP_NTZ,

    -- =========================================================================
    -- ENRICHED COLUMNS FROM REFERENCE TABLES (15 columns)
    -- =========================================================================

    -- From REF.POLICIES (5 columns)
    policy_number               VARCHAR(20),
    policy_type_name            VARCHAR(20),
    policy_coverage_limit       DECIMAL(12,2),
    policy_premium_amount       DECIMAL(10,2),
    policy_status               VARCHAR(20),

    -- From REF.CUSTOMERS (8 columns)
    customer_full_name          VARCHAR(100),
    customer_email              VARCHAR(100),
    customer_state              VARCHAR(2),
    customer_segment            VARCHAR(20),
    customer_lifetime_value     DECIMAL(12,2),
    customer_risk_tier          VARCHAR(20),
    customer_account_status     VARCHAR(20),
    customer_tenure_years       INTEGER,

    -- From REF.ADJUSTERS (3 columns)
    adjuster_full_name          VARCHAR(100),
    adjuster_specialization     VARCHAR(30),
    adjuster_experience_years   INTEGER,

    -- From REF.CLAIM_TYPES (4 columns)
    claim_category              VARCHAR(30),
    claim_subcategory           VARCHAR(50),
    expected_avg_cost           DECIMAL(10,2),
    sla_days                    INTEGER,

    -- =========================================================================
    -- CALCULATED ENRICHED COLUMNS (5 columns)
    -- =========================================================================
    severity_level              VARCHAR(20),    -- Low/Medium/High/Critical based on amount
    priority_score              INTEGER,        -- 1-100 composite priority
    estimated_closure_date      DATE,           -- Based on SLA and complexity
    sla_breach_flag             BOOLEAN,        -- True if past SLA
    risk_score                  INTEGER,        -- Combined risk assessment

    -- Enrichment metadata
    enriched_timestamp          TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP()
);

COMMENT ON TABLE DOMAIN.CLAIMS_ENRICHED IS 'Fully enriched claims with reference data - 60 columns';

-- ============================================================================
-- VERIFICATION
-- ============================================================================
SELECT 'DOMAIN tables created (empty - to be populated by pipeline)' AS STATUS;
