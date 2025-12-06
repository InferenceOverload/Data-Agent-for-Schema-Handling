-- ============================================================================
-- DE_AGENT_DEMO - Add SCD Type 2 Columns to DOMAIN.CLAIMS
-- Enables historical tracking of claim changes
-- ============================================================================

USE ROLE ACCOUNTADMIN;
USE DATABASE DE_AGENT_DEMO;
USE WAREHOUSE DE_AGENT_WH;
USE SCHEMA DOMAIN;

-- ============================================================================
-- Recreate DOMAIN.CLAIMS with SCD Type 2 columns
-- ============================================================================
CREATE OR REPLACE TABLE DOMAIN.CLAIMS (
    -- Core identifiers (4 columns)
    claim_id                    INTEGER         NOT NULL,
    claim_number                VARCHAR(20)     NOT NULL,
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
    paid_amount                 DECIMAL(12,2)   DEFAULT 0,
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
    fraud_flag                  BOOLEAN         DEFAULT FALSE,
    subrogation_flag            BOOLEAN         DEFAULT FALSE,
    litigation_flag             BOOLEAN         DEFAULT FALSE,
    catastrophe_flag            BOOLEAN         DEFAULT FALSE,

    -- Audit columns from STAGE (5 columns)
    created_timestamp           TIMESTAMP_NTZ   NOT NULL,
    modified_timestamp          TIMESTAMP_NTZ   NOT NULL,
    source_system               VARCHAR(50)     NOT NULL,
    batch_id                    VARCHAR(50),
    stage_record_version        INTEGER,

    -- Derived columns (10 columns)
    days_to_report              INTEGER,
    age_of_claim                INTEGER,
    days_since_last_update      INTEGER,
    complexity_score            INTEGER,
    data_quality_score          INTEGER,
    normalized_status           VARCHAR(20),
    normalized_type             VARCHAR(20),
    previous_claim_count        INTEGER,
    customer_claim_frequency    VARCHAR(20),
    domain_processed_timestamp  TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP(),

    -- =========================================================================
    -- SCD Type 2 Columns (4 columns)
    -- =========================================================================
    scd_effective_date          DATE            NOT NULL DEFAULT CURRENT_DATE(),
    scd_end_date                DATE            DEFAULT TO_DATE('9999-12-31'),
    is_current                  BOOLEAN         NOT NULL DEFAULT TRUE,
    scd_version                 INTEGER         NOT NULL DEFAULT 1,

    -- Composite primary key for SCD Type 2
    PRIMARY KEY (claim_id, scd_version)
);

COMMENT ON TABLE DOMAIN.CLAIMS IS 'Cleansed claims with SCD Type 2 - 49 columns';
COMMENT ON COLUMN DOMAIN.CLAIMS.scd_effective_date IS 'Date when this version became effective';
COMMENT ON COLUMN DOMAIN.CLAIMS.scd_end_date IS 'Date when this version expired (9999-12-31 for current)';
COMMENT ON COLUMN DOMAIN.CLAIMS.is_current IS 'TRUE if this is the current active version';
COMMENT ON COLUMN DOMAIN.CLAIMS.scd_version IS 'Version number for this claim record';

-- ============================================================================
-- VERIFICATION
-- ============================================================================
SELECT 'DOMAIN.CLAIMS updated with SCD Type 2 columns' AS STATUS;
