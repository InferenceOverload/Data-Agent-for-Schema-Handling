-- ============================================================================
-- DE_AGENT_DEMO Stage Layer Tables
-- Raw data landing zone for claims processing pipeline
-- ============================================================================

USE ROLE ACCOUNTADMIN;
USE DATABASE DE_AGENT_DEMO;
USE WAREHOUSE DE_AGENT_WH;
USE SCHEMA STAGE;

-- ============================================================================
-- STAGE.CLAIMS (35 columns)
-- Raw claims data as received from source systems
-- ============================================================================
CREATE OR REPLACE TABLE STAGE.CLAIMS (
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

    -- Audit columns (5 columns)
    created_timestamp           TIMESTAMP_NTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP(),
    modified_timestamp          TIMESTAMP_NTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP(),
    source_system               VARCHAR(50)     NOT NULL DEFAULT 'LEGACY_CLAIMS',
    batch_id                    VARCHAR(50),
    record_version              INTEGER         DEFAULT 1
);

-- Add comments
COMMENT ON TABLE STAGE.CLAIMS IS 'Raw claims data landing table - 35 columns';
COMMENT ON COLUMN STAGE.CLAIMS.claim_id IS 'Unique claim identifier';
COMMENT ON COLUMN STAGE.CLAIMS.claim_number IS 'Business claim number (CLM-XXXXXXX format)';
COMMENT ON COLUMN STAGE.CLAIMS.claim_type IS 'Reference to REF.CLAIM_TYPES.claim_type_code';
COMMENT ON COLUMN STAGE.CLAIMS.claim_status IS 'Current claim status: Open, In Review, Pending, Closed, Denied, Reopened';

-- ============================================================================
-- Generate ~500 sample claims
-- ============================================================================
INSERT INTO STAGE.CLAIMS
WITH
seq AS (
    SELECT SEQ4() + 1 AS n FROM TABLE(GENERATOR(ROWCOUNT => 500))
),
-- Claim type codes (matching REF.CLAIM_TYPES)
claim_types AS (
    SELECT column1 AS code, column2 AS weight FROM VALUES
    ('AUT-COL', 20), ('AUT-CMP', 15), ('AUT-LIA', 10), ('AUT-PIP', 8), ('AUT-GLW', 12),
    ('HOM-WTR', 15), ('HOM-WND', 12), ('HOM-THF', 8), ('HOM-FIR', 5), ('HOM-ROF', 10),
    ('HOM-LIA', 6), ('LIF-DTH', 3), ('LIF-ADD', 2)
),
-- Statuses with weights
statuses AS (
    SELECT column1 AS status, column2 AS weight FROM VALUES
    ('Open', 25), ('In Review', 20), ('Pending Documentation', 15),
    ('Under Investigation', 10), ('Approved', 8), ('Closed - Paid', 15),
    ('Closed - Denied', 5), ('Reopened', 2)
),
-- Causes of loss
causes AS (
    SELECT column1 AS cause FROM VALUES
    ('Collision with vehicle'), ('Collision with object'), ('Weather damage'),
    ('Theft'), ('Vandalism'), ('Fire'), ('Water leak'), ('Burst pipe'),
    ('Wind damage'), ('Hail damage'), ('Tree fall'), ('Lightning strike'),
    ('Slip and fall'), ('Medical emergency'), ('Natural causes'),
    ('Hit and run'), ('Rear-end collision'), ('Side impact')
),
-- Relationships
relationships AS (
    SELECT column1 AS rel FROM VALUES
    ('Policyholder'), ('Spouse'), ('Family Member'), ('Witness'),
    ('Third Party'), ('Agent'), ('Other')
),
-- Source systems
sources AS (
    SELECT column1 AS src FROM VALUES
    ('LEGACY_CLAIMS'), ('WEB_PORTAL'), ('MOBILE_APP'), ('CALL_CENTER'), ('AGENT_PORTAL')
),
-- Number causes and relationships
numbered_causes AS (SELECT cause, ROW_NUMBER() OVER (ORDER BY cause) AS rn FROM causes),
numbered_rels AS (SELECT rel, ROW_NUMBER() OVER (ORDER BY rel) AS rn FROM relationships),
numbered_sources AS (SELECT src, ROW_NUMBER() OVER (ORDER BY src) AS rn FROM sources)
SELECT
    s.n AS claim_id,
    'CLM-' || LPAD(s.n, 7, '0') AS claim_number,
    -- Link to existing policies (1-500)
    MOD(s.n - 1, 500) + 1 AS policy_id,
    -- Link to existing customers (1-300)
    MOD(s.n - 1, 300) + 1 AS customer_id,

    -- Dates: claim_date within last 2 years
    DATEADD(DAY, -ABS(MOD(HASH(s.n), 730)), CURRENT_DATE()) AS claim_date,
    -- loss_date is 0-30 days before claim_date
    DATEADD(DAY, -ABS(MOD(HASH(s.n), 730)) - ABS(MOD(HASH(s.n * 2), 30)), CURRENT_DATE()) AS loss_date,
    -- reported_date is 0-7 days after loss_date
    DATEADD(DAY, -ABS(MOD(HASH(s.n), 730)) - ABS(MOD(HASH(s.n * 2), 30)) + ABS(MOD(HASH(s.n * 3), 7)), CURRENT_DATE()) AS reported_date,
    -- first_contact_date is 0-3 days after reported_date (90% have it)
    CASE WHEN MOD(s.n, 10) < 9
        THEN DATEADD(DAY, -ABS(MOD(HASH(s.n), 730)) - ABS(MOD(HASH(s.n * 2), 30)) + ABS(MOD(HASH(s.n * 3), 7)) + ABS(MOD(HASH(s.n * 4), 3)), CURRENT_DATE())
        ELSE NULL
    END AS first_contact_date,
    -- inspection_date is 3-14 days after first_contact (70% have it)
    CASE WHEN MOD(s.n, 10) < 7
        THEN DATEADD(DAY, -ABS(MOD(HASH(s.n), 730)) - ABS(MOD(HASH(s.n * 2), 30)) + ABS(MOD(HASH(s.n * 3), 7)) + ABS(MOD(HASH(s.n * 4), 3)) + 3 + ABS(MOD(HASH(s.n * 5), 11)), CURRENT_DATE())
        ELSE NULL
    END AS inspection_date,

    -- Amounts based on claim type pattern
    ROUND(1000 + ABS(MOD(HASH(s.n * 6), 49000)), 2) AS initial_reserve,
    -- paid_amount: 0 for open claims, partial or full for others
    CASE
        WHEN MOD(s.n, 8) IN (5, 6) THEN ROUND((1000 + ABS(MOD(HASH(s.n * 6), 49000))) * (0.7 + ABS(MOD(HASH(s.n * 7), 30)) / 100.0), 2)
        WHEN MOD(s.n, 8) = 7 THEN 0  -- Denied
        ELSE ROUND((1000 + ABS(MOD(HASH(s.n * 6), 49000))) * ABS(MOD(HASH(s.n * 8), 50)) / 100.0, 2)
    END AS paid_amount,
    -- outstanding_reserve
    CASE
        WHEN MOD(s.n, 8) IN (5, 6, 7) THEN 0  -- Closed
        ELSE ROUND((1000 + ABS(MOD(HASH(s.n * 6), 49000))) * (0.3 + ABS(MOD(HASH(s.n * 9), 40)) / 100.0), 2)
    END AS outstanding_reserve,
    -- total_incurred = paid + outstanding
    ROUND(1000 + ABS(MOD(HASH(s.n * 6), 49000)), 2) AS total_incurred,
    -- deductible from policy type
    CASE MOD(MOD(s.n - 1, 500) + 1, 3)
        WHEN 0 THEN CASE MOD(s.n, 5) WHEN 0 THEN 500 WHEN 1 THEN 1000 WHEN 2 THEN 1500 WHEN 3 THEN 2000 ELSE 2500 END
        WHEN 1 THEN CASE MOD(s.n, 4) WHEN 0 THEN 250 WHEN 1 THEN 500 WHEN 2 THEN 1000 ELSE 1500 END
        ELSE NULL
    END AS deductible_amount,

    -- Claim type (rotating through common types)
    CASE MOD(s.n, 13)
        WHEN 0 THEN 'AUT-COL'
        WHEN 1 THEN 'AUT-CMP'
        WHEN 2 THEN 'AUT-LIA'
        WHEN 3 THEN 'AUT-PIP'
        WHEN 4 THEN 'AUT-GLW'
        WHEN 5 THEN 'HOM-WTR'
        WHEN 6 THEN 'HOM-WND'
        WHEN 7 THEN 'HOM-THF'
        WHEN 8 THEN 'HOM-FIR'
        WHEN 9 THEN 'HOM-ROF'
        WHEN 10 THEN 'HOM-LIA'
        WHEN 11 THEN 'LIF-DTH'
        ELSE 'LIF-ADD'
    END AS claim_type,

    -- Claim status
    CASE MOD(s.n, 8)
        WHEN 0 THEN 'Open'
        WHEN 1 THEN 'In Review'
        WHEN 2 THEN 'Pending Documentation'
        WHEN 3 THEN 'Under Investigation'
        WHEN 4 THEN 'Approved'
        WHEN 5 THEN 'Closed - Paid'
        WHEN 6 THEN 'Closed - Paid'
        ELSE 'Closed - Denied'
    END AS claim_status,

    -- Loss location
    (100 + ABS(MOD(HASH(s.n * 10), 9900))) || ' ' ||
    CASE MOD(s.n, 8)
        WHEN 0 THEN 'Main St'
        WHEN 1 THEN 'Oak Ave'
        WHEN 2 THEN 'Maple Dr'
        WHEN 3 THEN 'Cedar Ln'
        WHEN 4 THEN 'Pine Rd'
        WHEN 5 THEN 'Elm St'
        WHEN 6 THEN 'Park Blvd'
        ELSE 'Washington Ave'
    END || ', ' ||
    CASE MOD(s.n, 6)
        WHEN 0 THEN 'Hartford, CT'
        WHEN 1 THEN 'Boston, MA'
        WHEN 2 THEN 'New York, NY'
        WHEN 3 THEN 'Newark, NJ'
        WHEN 4 THEN 'Philadelphia, PA'
        ELSE 'Providence, RI'
    END AS loss_location,

    -- Loss description based on claim type
    CASE MOD(s.n, 13)
        WHEN 0 THEN 'Vehicle collision at intersection. Front-end damage to bumper and hood.'
        WHEN 1 THEN 'Vehicle damaged by falling tree branch during storm. Roof and windshield affected.'
        WHEN 2 THEN 'Third party injury claim from accident. Medical expenses pending.'
        WHEN 3 THEN 'Driver sustained injuries in accident. Medical treatment required.'
        WHEN 4 THEN 'Windshield cracked by road debris on highway.'
        WHEN 5 THEN 'Water damage from burst pipe in basement. Flooring and walls affected.'
        WHEN 6 THEN 'Roof shingles blown off during windstorm. Interior water damage.'
        WHEN 7 THEN 'Burglary reported. Electronics and jewelry stolen from residence.'
        WHEN 8 THEN 'Kitchen fire caused by electrical fault. Significant smoke damage.'
        WHEN 9 THEN 'Roof damage from hail storm. Multiple areas need repair.'
        WHEN 10 THEN 'Visitor fell on icy walkway. Medical bills submitted.'
        WHEN 11 THEN 'Death benefit claim filed. Documentation under review.'
        ELSE 'Accidental death claim. Investigation in progress.'
    END AS loss_description,

    -- Cause of loss
    nc.cause AS cause_of_loss,

    -- Reporter information
    CASE MOD(s.n, 5)
        WHEN 0 THEN 'John Smith'
        WHEN 1 THEN 'Jane Doe'
        WHEN 2 THEN 'Robert Johnson'
        WHEN 3 THEN 'Maria Garcia'
        ELSE 'James Wilson'
    END AS reporter_name,
    '(' || LPAD(ABS(MOD(HASH(s.n * 11), 900)) + 100, 3, '0') || ') ' ||
    LPAD(ABS(MOD(HASH(s.n * 12), 900)) + 100, 3, '0') || '-' ||
    LPAD(ABS(MOD(HASH(s.n * 13), 9000)) + 1000, 4, '0') AS reporter_phone,
    LOWER(CASE MOD(s.n, 5)
        WHEN 0 THEN 'john.smith'
        WHEN 1 THEN 'jane.doe'
        WHEN 2 THEN 'robert.johnson'
        WHEN 3 THEN 'maria.garcia'
        ELSE 'james.wilson'
    END || s.n || '@email.com') AS reporter_email,
    nr.rel AS reporter_relationship,

    -- Assignment
    MOD(s.n - 1, 50) + 1 AS adjuster_id,
    CASE WHEN MOD(s.n, 3) = 0 THEN MOD(s.n, 20) + 1 ELSE NULL END AS examiner_id,
    DATEADD(DAY, -ABS(MOD(HASH(s.n), 730)) + ABS(MOD(HASH(s.n * 14), 3)), CURRENT_DATE()) AS assigned_date,

    -- Flags
    MOD(s.n, 20) = 0 AS fraud_flag,  -- 5% fraud flags
    MOD(s.n, 10) = 0 AS subrogation_flag,  -- 10% subrogation
    MOD(s.n, 25) = 0 AS litigation_flag,  -- 4% litigation
    MOD(s.n, 50) = 0 AS catastrophe_flag,  -- 2% catastrophe

    -- Audit
    DATEADD(DAY, -ABS(MOD(HASH(s.n), 730)), CURRENT_TIMESTAMP()) AS created_timestamp,
    DATEADD(DAY, -ABS(MOD(HASH(s.n * 15), 30)), CURRENT_TIMESTAMP()) AS modified_timestamp,
    ns.src AS source_system,
    'BATCH-' || TO_CHAR(DATEADD(DAY, -ABS(MOD(HASH(s.n), 730)), CURRENT_DATE()), 'YYYYMMDD') || '-001' AS batch_id,
    1 AS record_version

FROM seq s
JOIN numbered_causes nc ON MOD(s.n, 18) + 1 = nc.rn
JOIN numbered_rels nr ON MOD(s.n, 7) + 1 = nr.rn
JOIN numbered_sources ns ON MOD(s.n, 5) + 1 = ns.rn;

-- ============================================================================
-- VERIFICATION
-- ============================================================================
SELECT 'STAGE.CLAIMS created with ' || COUNT(*) || ' rows' AS STATUS FROM STAGE.CLAIMS;
