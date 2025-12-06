-- ============================================================================
-- DE_AGENT_DEMO Reference Tables
-- Claims Processing Pipeline - Hartford Insurance Domain
-- ============================================================================

USE ROLE ACCOUNTADMIN;
USE DATABASE DE_AGENT_DEMO;
USE WAREHOUSE DE_AGENT_WH;

-- ============================================================================
-- REF.CUSTOMERS (~300 rows)
-- ============================================================================
CREATE OR REPLACE TABLE REF.CUSTOMERS (
    customer_id             INTEGER         NOT NULL PRIMARY KEY,
    first_name              VARCHAR(50)     NOT NULL,
    last_name               VARCHAR(50)     NOT NULL,
    email                   VARCHAR(100)    NOT NULL,
    phone                   VARCHAR(20),
    address_line1           VARCHAR(200),
    city                    VARCHAR(100),
    state                   VARCHAR(2),
    zip_code                VARCHAR(10),
    date_of_birth           DATE,
    customer_segment        VARCHAR(20)     NOT NULL,  -- Gold/Silver/Bronze
    lifetime_value          DECIMAL(12,2),
    risk_tier               VARCHAR(20)     NOT NULL,  -- Low/Medium/High
    account_status          VARCHAR(20)     NOT NULL,  -- Active/Inactive/Suspended
    join_date               DATE            NOT NULL
);

-- Generate 300 customers
INSERT INTO REF.CUSTOMERS
WITH
-- Base sequences
seq AS (
    SELECT SEQ4() + 1 AS n FROM TABLE(GENERATOR(ROWCOUNT => 300))
),
-- First names pool
first_names AS (
    SELECT column1 AS fname, column2 AS gender FROM VALUES
    ('James', 'M'), ('Mary', 'F'), ('John', 'M'), ('Patricia', 'F'), ('Robert', 'M'),
    ('Jennifer', 'F'), ('Michael', 'M'), ('Linda', 'F'), ('William', 'M'), ('Elizabeth', 'F'),
    ('David', 'M'), ('Barbara', 'F'), ('Richard', 'M'), ('Susan', 'F'), ('Joseph', 'M'),
    ('Jessica', 'F'), ('Thomas', 'M'), ('Sarah', 'F'), ('Charles', 'M'), ('Karen', 'F'),
    ('Christopher', 'M'), ('Nancy', 'F'), ('Daniel', 'M'), ('Lisa', 'F'), ('Matthew', 'M'),
    ('Betty', 'F'), ('Anthony', 'M'), ('Margaret', 'F'), ('Mark', 'M'), ('Sandra', 'F'),
    ('Steven', 'M'), ('Ashley', 'F'), ('Paul', 'M'), ('Kimberly', 'F'), ('Andrew', 'M'),
    ('Emily', 'F'), ('Joshua', 'M'), ('Donna', 'F'), ('Kenneth', 'M'), ('Michelle', 'F')
),
-- Last names pool
last_names AS (
    SELECT column1 AS lname FROM VALUES
    ('Smith'), ('Johnson'), ('Williams'), ('Brown'), ('Jones'), ('Garcia'), ('Miller'),
    ('Davis'), ('Rodriguez'), ('Martinez'), ('Hernandez'), ('Lopez'), ('Gonzalez'),
    ('Wilson'), ('Anderson'), ('Thomas'), ('Taylor'), ('Moore'), ('Jackson'), ('Martin'),
    ('Lee'), ('Perez'), ('Thompson'), ('White'), ('Harris'), ('Sanchez'), ('Clark'),
    ('Ramirez'), ('Lewis'), ('Robinson'), ('Walker'), ('Young'), ('Allen'), ('King'),
    ('Wright'), ('Scott'), ('Torres'), ('Nguyen'), ('Hill'), ('Flores'), ('Green'),
    ('Adams'), ('Nelson'), ('Baker'), ('Hall'), ('Rivera'), ('Campbell'), ('Mitchell'),
    ('Carter'), ('Roberts')
),
-- States pool (Northeast focus for Hartford)
states AS (
    SELECT column1 AS st, column2 AS city FROM VALUES
    ('CT', 'Hartford'), ('CT', 'New Haven'), ('CT', 'Stamford'), ('CT', 'Bridgeport'),
    ('MA', 'Boston'), ('MA', 'Worcester'), ('MA', 'Springfield'), ('MA', 'Cambridge'),
    ('NY', 'New York'), ('NY', 'Buffalo'), ('NY', 'Albany'), ('NY', 'Rochester'),
    ('NJ', 'Newark'), ('NJ', 'Jersey City'), ('NJ', 'Paterson'), ('NJ', 'Trenton'),
    ('PA', 'Philadelphia'), ('PA', 'Pittsburgh'), ('PA', 'Allentown'), ('PA', 'Erie'),
    ('RI', 'Providence'), ('RI', 'Warwick'), ('NH', 'Manchester'), ('NH', 'Nashua'),
    ('ME', 'Portland'), ('VT', 'Burlington')
),
-- Numbered versions
fn AS (SELECT fname, ROW_NUMBER() OVER (ORDER BY fname) AS rn FROM first_names),
ln AS (SELECT lname, ROW_NUMBER() OVER (ORDER BY lname) AS rn FROM last_names),
st AS (SELECT st, city, ROW_NUMBER() OVER (ORDER BY st, city) AS rn FROM states)
SELECT
    s.n AS customer_id,
    f.fname AS first_name,
    l.lname AS last_name,
    LOWER(f.fname || '.' || l.lname || s.n || '@email.com') AS email,
    '(' || LPAD(MOD(HASH(s.n), 900) + 100, 3, '0') || ') ' ||
    LPAD(MOD(HASH(s.n * 2), 900) + 100, 3, '0') || '-' ||
    LPAD(MOD(HASH(s.n * 3), 9000) + 1000, 4, '0') AS phone,
    (100 + MOD(HASH(s.n * 4), 9900)) || ' ' ||
    CASE MOD(s.n, 8)
        WHEN 0 THEN 'Main St'
        WHEN 1 THEN 'Oak Ave'
        WHEN 2 THEN 'Maple Dr'
        WHEN 3 THEN 'Cedar Ln'
        WHEN 4 THEN 'Pine Rd'
        WHEN 5 THEN 'Elm St'
        WHEN 6 THEN 'Park Blvd'
        ELSE 'Washington Ave'
    END AS address_line1,
    loc.city AS city,
    loc.st AS state,
    LPAD(MOD(HASH(s.n * 5), 90000) + 10000, 5, '0') AS zip_code,
    DATEADD(DAY, -MOD(HASH(s.n * 6), 25000) - 6570, CURRENT_DATE()) AS date_of_birth,
    CASE MOD(s.n, 10)
        WHEN 0 THEN 'Gold'
        WHEN 1 THEN 'Gold'
        WHEN 2 THEN 'Silver'
        WHEN 3 THEN 'Silver'
        WHEN 4 THEN 'Silver'
        ELSE 'Bronze'
    END AS customer_segment,
    ROUND(MOD(HASH(s.n * 7), 50000) + 1000 +
          CASE MOD(s.n, 10) WHEN 0 THEN 30000 WHEN 1 THEN 30000 WHEN 2 THEN 15000 WHEN 3 THEN 15000 WHEN 4 THEN 15000 ELSE 0 END, 2) AS lifetime_value,
    CASE MOD(s.n, 5)
        WHEN 0 THEN 'Low'
        WHEN 1 THEN 'Low'
        WHEN 2 THEN 'Medium'
        WHEN 3 THEN 'Medium'
        ELSE 'High'
    END AS risk_tier,
    CASE MOD(s.n, 20)
        WHEN 0 THEN 'Inactive'
        WHEN 19 THEN 'Suspended'
        ELSE 'Active'
    END AS account_status,
    DATEADD(DAY, -MOD(HASH(s.n * 8), 3650), CURRENT_DATE()) AS join_date
FROM seq s
JOIN fn f ON MOD(s.n, 40) + 1 = f.rn
JOIN ln l ON MOD(s.n + 7, 50) + 1 = l.rn
JOIN st loc ON MOD(s.n, 26) + 1 = loc.rn;

-- ============================================================================
-- REF.POLICIES (~500 rows)
-- ============================================================================
CREATE OR REPLACE TABLE REF.POLICIES (
    policy_id               INTEGER         NOT NULL PRIMARY KEY,
    policy_number           VARCHAR(20)     NOT NULL UNIQUE,
    policy_type             VARCHAR(20)     NOT NULL,  -- Auto/Home/Life
    coverage_a_limit        DECIMAL(12,2),
    coverage_b_limit        DECIMAL(12,2),
    premium_amount          DECIMAL(10,2)   NOT NULL,
    deductible              DECIMAL(10,2),
    effective_date          DATE            NOT NULL,
    expiration_date         DATE            NOT NULL,
    customer_id             INTEGER         NOT NULL REFERENCES REF.CUSTOMERS(customer_id),
    status                  VARCHAR(20)     NOT NULL,  -- Active/Cancelled/Expired/Pending
    created_date            TIMESTAMP_NTZ   NOT NULL DEFAULT CURRENT_TIMESTAMP()
);

-- Generate 500 policies
INSERT INTO REF.POLICIES
WITH seq AS (
    SELECT SEQ4() + 1 AS n FROM TABLE(GENERATOR(ROWCOUNT => 500))
)
SELECT
    s.n AS policy_id,
    CASE MOD(s.n, 3)
        WHEN 0 THEN 'HOM'
        WHEN 1 THEN 'AUT'
        ELSE 'LIF'
    END || '-' || LPAD(s.n, 7, '0') AS policy_number,
    CASE MOD(s.n, 3)
        WHEN 0 THEN 'Home'
        WHEN 1 THEN 'Auto'
        ELSE 'Life'
    END AS policy_type,
    -- Coverage A (dwelling/liability): varies by policy type
    CASE MOD(s.n, 3)
        WHEN 0 THEN ROUND(150000 + ABS(MOD(HASH(s.n), 350000)), -3)  -- Home: 150k-500k
        WHEN 1 THEN ROUND(25000 + ABS(MOD(HASH(s.n), 75000)), -3)    -- Auto: 25k-100k
        ELSE ROUND(100000 + ABS(MOD(HASH(s.n), 900000)), -3)         -- Life: 100k-1M
    END AS coverage_a_limit,
    -- Coverage B (other structures/medical): varies by policy type
    CASE MOD(s.n, 3)
        WHEN 0 THEN ROUND(15000 + ABS(MOD(HASH(s.n * 2), 35000)), -3)  -- Home: 15k-50k
        WHEN 1 THEN ROUND(5000 + ABS(MOD(HASH(s.n * 2), 45000)), -3)   -- Auto: 5k-50k
        ELSE NULL                                                       -- Life: N/A
    END AS coverage_b_limit,
    -- Premium amount
    CASE MOD(s.n, 3)
        WHEN 0 THEN ROUND(800 + ABS(MOD(HASH(s.n * 3), 2200)), 2)    -- Home: 800-3000
        WHEN 1 THEN ROUND(600 + ABS(MOD(HASH(s.n * 3), 1900)), 2)    -- Auto: 600-2500
        ELSE ROUND(200 + ABS(MOD(HASH(s.n * 3), 800)), 2)            -- Life: 200-1000
    END AS premium_amount,
    -- Deductible
    CASE MOD(s.n, 3)
        WHEN 0 THEN CASE MOD(s.n, 5) WHEN 0 THEN 500 WHEN 1 THEN 1000 WHEN 2 THEN 1500 WHEN 3 THEN 2000 ELSE 2500 END
        WHEN 1 THEN CASE MOD(s.n, 4) WHEN 0 THEN 250 WHEN 1 THEN 500 WHEN 2 THEN 1000 ELSE 1500 END
        ELSE NULL  -- Life policies typically don't have deductibles
    END AS deductible,
    DATEADD(DAY, -MOD(HASH(s.n * 4), 730), CURRENT_DATE()) AS effective_date,
    DATEADD(DAY, -MOD(HASH(s.n * 4), 730) + 365, CURRENT_DATE()) AS expiration_date,
    MOD(s.n - 1, 300) + 1 AS customer_id,  -- Links to customers 1-300
    CASE MOD(s.n, 15)
        WHEN 0 THEN 'Cancelled'
        WHEN 14 THEN 'Pending'
        WHEN 13 THEN 'Expired'
        ELSE 'Active'
    END AS status,
    DATEADD(DAY, -MOD(HASH(s.n * 5), 1095), CURRENT_TIMESTAMP()) AS created_date
FROM seq s;

-- ============================================================================
-- REF.ADJUSTERS (~50 rows)
-- ============================================================================
CREATE OR REPLACE TABLE REF.ADJUSTERS (
    adjuster_id             INTEGER         NOT NULL PRIMARY KEY,
    first_name              VARCHAR(50)     NOT NULL,
    last_name               VARCHAR(50)     NOT NULL,
    email                   VARCHAR(100)    NOT NULL,
    phone                   VARCHAR(20),
    specialization          VARCHAR(30)     NOT NULL,  -- Auto/Property/Casualty
    hire_date               DATE            NOT NULL,
    experience_years        INTEGER,
    current_caseload        INTEGER         DEFAULT 0,
    region                  VARCHAR(50),
    status                  VARCHAR(20)     NOT NULL DEFAULT 'Active'
);

INSERT INTO REF.ADJUSTERS
WITH seq AS (
    SELECT SEQ4() + 1 AS n FROM TABLE(GENERATOR(ROWCOUNT => 50))
),
adj_names AS (
    SELECT column1 AS fname, column2 AS lname FROM VALUES
    ('Michael', 'Thompson'), ('Sarah', 'Mitchell'), ('David', 'Anderson'), ('Jennifer', 'Martinez'),
    ('Robert', 'Wilson'), ('Emily', 'Garcia'), ('James', 'Brown'), ('Amanda', 'Taylor'),
    ('William', 'Johnson'), ('Jessica', 'Davis'), ('Christopher', 'Miller'), ('Ashley', 'Rodriguez'),
    ('Daniel', 'Hernandez'), ('Stephanie', 'Moore'), ('Matthew', 'Jackson'), ('Nicole', 'White'),
    ('Andrew', 'Harris'), ('Melissa', 'Clark'), ('Joshua', 'Lewis'), ('Brittany', 'Walker'),
    ('Kevin', 'Hall'), ('Samantha', 'Young'), ('Brian', 'Allen'), ('Lauren', 'King'),
    ('Ryan', 'Wright'), ('Heather', 'Scott'), ('Jason', 'Green'), ('Rachel', 'Adams'),
    ('Justin', 'Baker'), ('Megan', 'Nelson'), ('Brandon', 'Hill'), ('Amber', 'Campbell'),
    ('Timothy', 'Parker'), ('Danielle', 'Evans'), ('Eric', 'Edwards'), ('Christina', 'Collins'),
    ('Aaron', 'Stewart'), ('Kimberly', 'Morris'), ('Adam', 'Murphy'), ('Rebecca', 'Rivera'),
    ('Nicholas', 'Cook'), ('Michelle', 'Rogers'), ('Jonathan', 'Reed'), ('Tiffany', 'Bailey'),
    ('Tyler', 'Bell'), ('Elizabeth', 'Cooper'), ('Gregory', 'Richardson'), ('Angela', 'Cox'),
    ('Patrick', 'Howard'), ('Kayla', 'Ward')
),
named AS (SELECT fname, lname, ROW_NUMBER() OVER (ORDER BY fname, lname) AS rn FROM adj_names)
SELECT
    s.n AS adjuster_id,
    nm.fname AS first_name,
    nm.lname AS last_name,
    LOWER(nm.fname || '.' || nm.lname || '@hartford-claims.com') AS email,
    '(860) ' || LPAD(MOD(HASH(s.n), 900) + 100, 3, '0') || '-' || LPAD(MOD(HASH(s.n * 2), 9000) + 1000, 4, '0') AS phone,
    CASE MOD(s.n, 3)
        WHEN 0 THEN 'Auto'
        WHEN 1 THEN 'Property'
        ELSE 'Casualty'
    END AS specialization,
    DATEADD(DAY, -MOD(HASH(s.n * 3), 5475) - 365, CURRENT_DATE()) AS hire_date,
    FLOOR(MOD(HASH(s.n * 4), 20)) + 1 AS experience_years,
    MOD(HASH(s.n * 5), 25) + 5 AS current_caseload,
    CASE MOD(s.n, 6)
        WHEN 0 THEN 'Northeast'
        WHEN 1 THEN 'Mid-Atlantic'
        WHEN 2 THEN 'Southeast'
        WHEN 3 THEN 'Midwest'
        WHEN 4 THEN 'Southwest'
        ELSE 'West'
    END AS region,
    CASE MOD(s.n, 12)
        WHEN 0 THEN 'On Leave'
        WHEN 11 THEN 'Inactive'
        ELSE 'Active'
    END AS status
FROM seq s
JOIN named nm ON s.n = nm.rn;

-- ============================================================================
-- REF.CLAIM_TYPES (~30 rows)
-- ============================================================================
CREATE OR REPLACE TABLE REF.CLAIM_TYPES (
    claim_type_code         VARCHAR(10)     NOT NULL PRIMARY KEY,
    category                VARCHAR(30)     NOT NULL,
    subcategory             VARCHAR(50)     NOT NULL,
    description             VARCHAR(200),
    avg_cost                DECIMAL(10,2),
    typical_duration_days   INTEGER,
    sla_days                INTEGER         NOT NULL,
    complexity_level        VARCHAR(20)     NOT NULL,  -- Low/Medium/High/Critical
    requires_investigation  BOOLEAN         DEFAULT FALSE,
    status                  VARCHAR(20)     NOT NULL DEFAULT 'Active'
);

INSERT INTO REF.CLAIM_TYPES VALUES
-- Auto Claims
('AUT-COL', 'Auto', 'Collision', 'Vehicle collision with another vehicle or object', 8500.00, 14, 30, 'Medium', FALSE, 'Active'),
('AUT-CMP', 'Auto', 'Comprehensive', 'Non-collision damage (theft, vandalism, weather)', 4200.00, 10, 21, 'Low', FALSE, 'Active'),
('AUT-LIA', 'Auto', 'Liability', 'Bodily injury or property damage to third party', 15000.00, 30, 45, 'High', TRUE, 'Active'),
('AUT-PIP', 'Auto', 'Personal Injury Protection', 'Medical expenses for policyholder injuries', 6500.00, 21, 30, 'Medium', FALSE, 'Active'),
('AUT-UMI', 'Auto', 'Uninsured Motorist', 'Damage caused by uninsured driver', 12000.00, 28, 45, 'High', TRUE, 'Active'),
('AUT-TOW', 'Auto', 'Roadside/Towing', 'Emergency roadside assistance and towing', 350.00, 3, 7, 'Low', FALSE, 'Active'),
('AUT-GLW', 'Auto', 'Glass/Windshield', 'Windshield and window replacement', 650.00, 5, 14, 'Low', FALSE, 'Active'),
('AUT-THL', 'Auto', 'Total Loss', 'Vehicle declared total loss', 22000.00, 45, 60, 'Critical', TRUE, 'Active'),
('AUT-RNT', 'Auto', 'Rental Reimbursement', 'Rental car coverage during repairs', 1200.00, 14, 21, 'Low', FALSE, 'Active'),

-- Home/Property Claims
('HOM-FIR', 'Property', 'Fire Damage', 'Damage from fire or smoke', 45000.00, 60, 90, 'Critical', TRUE, 'Active'),
('HOM-WTR', 'Property', 'Water Damage', 'Water damage from plumbing, appliances', 12000.00, 21, 30, 'Medium', FALSE, 'Active'),
('HOM-WND', 'Property', 'Wind/Hail', 'Storm damage from wind or hail', 8500.00, 14, 30, 'Medium', FALSE, 'Active'),
('HOM-THF', 'Property', 'Theft/Burglary', 'Stolen property or break-in damage', 7500.00, 21, 30, 'High', TRUE, 'Active'),
('HOM-VAN', 'Property', 'Vandalism', 'Intentional property damage', 3500.00, 14, 21, 'Medium', TRUE, 'Active'),
('HOM-LIA', 'Property', 'Liability', 'Third party injury on property', 18000.00, 45, 60, 'High', TRUE, 'Active'),
('HOM-FLD', 'Property', 'Flood', 'Flood damage (if covered)', 35000.00, 45, 60, 'Critical', FALSE, 'Active'),
('HOM-EQK', 'Property', 'Earthquake', 'Earthquake damage (if covered)', 55000.00, 60, 90, 'Critical', FALSE, 'Active'),
('HOM-MOL', 'Property', 'Mold', 'Mold remediation', 8000.00, 30, 45, 'High', TRUE, 'Active'),
('HOM-ROF', 'Property', 'Roof Damage', 'Roof repair or replacement', 9500.00, 21, 30, 'Medium', FALSE, 'Active'),
('HOM-TRE', 'Property', 'Fallen Tree', 'Tree damage to structure or property', 5500.00, 14, 21, 'Medium', FALSE, 'Active'),

-- Life/Casualty Claims
('LIF-DTH', 'Life', 'Death Benefit', 'Standard death benefit claim', 250000.00, 30, 45, 'High', FALSE, 'Active'),
('LIF-ADD', 'Life', 'Accidental Death', 'Accidental death and dismemberment', 350000.00, 45, 60, 'Critical', TRUE, 'Active'),
('LIF-TRM', 'Life', 'Terminal Illness', 'Accelerated benefit for terminal illness', 150000.00, 21, 30, 'High', FALSE, 'Active'),

-- General/Other
('GEN-FRD', 'General', 'Fraud Investigation', 'Suspected fraudulent claim', 0.00, 90, 120, 'Critical', TRUE, 'Active'),
('GEN-SIU', 'General', 'Special Investigation', 'Complex or suspicious circumstances', 0.00, 60, 90, 'Critical', TRUE, 'Active'),
('GEN-APL', 'General', 'Appeal', 'Claim appeal or dispute', 0.00, 30, 45, 'High', FALSE, 'Active'),
('GEN-SUB', 'General', 'Subrogation', 'Recovery from third party', 0.00, 90, 120, 'Medium', FALSE, 'Active'),

-- Deprecated types
('AUT-OLD', 'Auto', 'Legacy Auto', 'Deprecated - use specific auto types', 5000.00, 14, 30, 'Medium', FALSE, 'Inactive'),
('HOM-OLD', 'Property', 'Legacy Property', 'Deprecated - use specific property types', 10000.00, 21, 30, 'Medium', FALSE, 'Inactive');

-- ============================================================================
-- REF.INVESTIGATORS (~20 rows)
-- ============================================================================
CREATE OR REPLACE TABLE REF.INVESTIGATORS (
    investigator_id         INTEGER         NOT NULL PRIMARY KEY,
    first_name              VARCHAR(50)     NOT NULL,
    last_name               VARCHAR(50)     NOT NULL,
    email                   VARCHAR(100)    NOT NULL,
    phone                   VARCHAR(20),
    specialization          VARCHAR(30)     NOT NULL,  -- Fraud/Liability/Property
    max_cases               INTEGER         DEFAULT 15,
    current_cases           INTEGER         DEFAULT 0,
    hire_date               DATE            NOT NULL,
    status                  VARCHAR(20)     NOT NULL DEFAULT 'Active'
);

INSERT INTO REF.INVESTIGATORS VALUES
(1, 'Marcus', 'Reynolds', 'marcus.reynolds@hartford-siu.com', '(860) 555-2001', 'Fraud', 12, 8, '2015-03-15', 'Active'),
(2, 'Victoria', 'Chen', 'victoria.chen@hartford-siu.com', '(860) 555-2002', 'Fraud', 15, 11, '2012-07-22', 'Active'),
(3, 'Derek', 'Washington', 'derek.washington@hartford-siu.com', '(860) 555-2003', 'Liability', 10, 7, '2018-01-10', 'Active'),
(4, 'Samantha', 'O''Brien', 'samantha.obrien@hartford-siu.com', '(860) 555-2004', 'Property', 12, 9, '2016-09-05', 'Active'),
(5, 'Raymond', 'Patel', 'raymond.patel@hartford-siu.com', '(860) 555-2005', 'Fraud', 15, 14, '2010-04-18', 'Active'),
(6, 'Diana', 'Morrison', 'diana.morrison@hartford-siu.com', '(860) 555-2006', 'Liability', 12, 6, '2019-06-30', 'Active'),
(7, 'Frank', 'Kowalski', 'frank.kowalski@hartford-siu.com', '(860) 555-2007', 'Property', 10, 8, '2017-11-12', 'Active'),
(8, 'Grace', 'Nakamura', 'grace.nakamura@hartford-siu.com', '(860) 555-2008', 'Fraud', 12, 10, '2014-02-28', 'Active'),
(9, 'Anthony', 'Russo', 'anthony.russo@hartford-siu.com', '(860) 555-2009', 'Liability', 15, 12, '2011-08-14', 'Active'),
(10, 'Monica', 'Freeman', 'monica.freeman@hartford-siu.com', '(860) 555-2010', 'Property', 10, 5, '2020-03-20', 'Active'),
(11, 'Steven', 'Blackwood', 'steven.blackwood@hartford-siu.com', '(860) 555-2011', 'Fraud', 12, 11, '2013-05-09', 'Active'),
(12, 'Catherine', 'Hart', 'catherine.hart@hartford-siu.com', '(860) 555-2012', 'Liability', 12, 8, '2016-12-01', 'Active'),
(13, 'Douglas', 'Kim', 'douglas.kim@hartford-siu.com', '(860) 555-2013', 'Property', 15, 13, '2009-10-25', 'Active'),
(14, 'Lisa', 'Fernandez', 'lisa.fernandez@hartford-siu.com', '(860) 555-2014', 'Fraud', 10, 7, '2018-07-17', 'Active'),
(15, 'Robert', 'Singh', 'robert.singh@hartford-siu.com', '(860) 555-2015', 'Liability', 12, 9, '2015-01-08', 'Active'),
(16, 'Andrea', 'Volkov', 'andrea.volkov@hartford-siu.com', '(860) 555-2016', 'Property', 10, 4, '2021-02-14', 'Active'),
(17, 'Thomas', 'McAllister', 'thomas.mcallister@hartford-siu.com', '(860) 555-2017', 'Fraud', 15, 0, '2022-09-01', 'On Leave'),
(18, 'Jennifer', 'Okonkwo', 'jennifer.okonkwo@hartford-siu.com', '(860) 555-2018', 'Liability', 12, 10, '2014-11-20', 'Active'),
(19, 'Paul', 'Bergman', 'paul.bergman@hartford-siu.com', '(860) 555-2019', 'Property', 12, 6, '2017-04-03', 'Active'),
(20, 'Michelle', 'Santos', 'michelle.santos@hartford-siu.com', '(860) 555-2020', 'Fraud', 10, 0, '2008-06-15', 'Inactive');

-- ============================================================================
-- VERIFICATION
-- ============================================================================
SELECT 'Reference tables created successfully!' AS STATUS;
