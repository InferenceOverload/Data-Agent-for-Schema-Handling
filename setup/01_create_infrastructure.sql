-- ============================================================================
-- DE_AGENT_DEMO Infrastructure Setup
-- Claims Processing Pipeline: Stage → Domain → Product
-- ============================================================================

-- Use ACCOUNTADMIN role for setup
USE ROLE ACCOUNTADMIN;

-- ============================================================================
-- WAREHOUSE
-- ============================================================================
CREATE WAREHOUSE IF NOT EXISTS DE_AGENT_WH
    WAREHOUSE_SIZE = 'X-SMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = FALSE
    COMMENT = 'Warehouse for DE Agent Demo - Claims Processing Pipeline';

-- ============================================================================
-- DATABASE
-- ============================================================================
CREATE DATABASE IF NOT EXISTS DE_AGENT_DEMO
    COMMENT = 'Data Engineering Agent Demo - Claims Processing';

-- ============================================================================
-- SCHEMAS
-- Following enterprise data layer pattern:
--   STAGE   - Raw/landing zone for ingested data
--   DOMAIN  - Cleansed, conformed business entities
--   PRODUCT - Aggregated, consumer-ready data products
--   REF     - Reference/lookup tables
-- ============================================================================

USE DATABASE DE_AGENT_DEMO;

-- Stage Layer: Raw data landing zone
CREATE SCHEMA IF NOT EXISTS STAGE
    COMMENT = 'Stage layer - Raw/landing zone for ingested claims data';

-- Domain Layer: Cleansed business entities
CREATE SCHEMA IF NOT EXISTS DOMAIN
    COMMENT = 'Domain layer - Cleansed, conformed business entities';

-- Product Layer: Consumer-ready data products
CREATE SCHEMA IF NOT EXISTS PRODUCT
    COMMENT = 'Product layer - Aggregated, consumer-ready data products';

-- Reference Layer: Lookup and reference tables
CREATE SCHEMA IF NOT EXISTS REF
    COMMENT = 'Reference layer - Lookup and reference tables';

-- ============================================================================
-- GRANTS
-- ============================================================================

-- Grant usage on warehouse
GRANT USAGE ON WAREHOUSE DE_AGENT_WH TO ROLE ACCOUNTADMIN;
GRANT OPERATE ON WAREHOUSE DE_AGENT_WH TO ROLE ACCOUNTADMIN;

-- Grant full privileges on database
GRANT ALL PRIVILEGES ON DATABASE DE_AGENT_DEMO TO ROLE ACCOUNTADMIN;

-- Grant full privileges on all schemas
GRANT ALL PRIVILEGES ON SCHEMA DE_AGENT_DEMO.STAGE TO ROLE ACCOUNTADMIN;
GRANT ALL PRIVILEGES ON SCHEMA DE_AGENT_DEMO.DOMAIN TO ROLE ACCOUNTADMIN;
GRANT ALL PRIVILEGES ON SCHEMA DE_AGENT_DEMO.PRODUCT TO ROLE ACCOUNTADMIN;
GRANT ALL PRIVILEGES ON SCHEMA DE_AGENT_DEMO.REF TO ROLE ACCOUNTADMIN;

-- Grant future privileges on tables in each schema
GRANT ALL PRIVILEGES ON FUTURE TABLES IN SCHEMA DE_AGENT_DEMO.STAGE TO ROLE ACCOUNTADMIN;
GRANT ALL PRIVILEGES ON FUTURE TABLES IN SCHEMA DE_AGENT_DEMO.DOMAIN TO ROLE ACCOUNTADMIN;
GRANT ALL PRIVILEGES ON FUTURE TABLES IN SCHEMA DE_AGENT_DEMO.PRODUCT TO ROLE ACCOUNTADMIN;
GRANT ALL PRIVILEGES ON FUTURE TABLES IN SCHEMA DE_AGENT_DEMO.REF TO ROLE ACCOUNTADMIN;

-- ============================================================================
-- VERIFICATION
-- ============================================================================
SELECT 'Infrastructure setup completed successfully!' AS STATUS;
