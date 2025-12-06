-- ============================================================================
-- DE_AGENT_DEMO - Streams for Change Data Capture
-- Capture changes from DOMAIN.CLAIMS for downstream processing
-- ============================================================================

USE ROLE ACCOUNTADMIN;
USE DATABASE DE_AGENT_DEMO;
USE WAREHOUSE DE_AGENT_WH;

-- ============================================================================
-- STREAM: DOMAIN.STREAM_CLAIMS_CHANGES
-- Captures all changes (inserts, updates, deletes) to DOMAIN.CLAIMS
-- Used to trigger downstream enrichment and loading tasks
-- ============================================================================
CREATE OR REPLACE STREAM DOMAIN.STREAM_CLAIMS_CHANGES
ON TABLE DOMAIN.CLAIMS
APPEND_ONLY = FALSE
SHOW_INITIAL_ROWS = TRUE
COMMENT = 'Captures changes to DOMAIN.CLAIMS for downstream processing';

-- ============================================================================
-- STREAM: DOMAIN.STREAM_ENRICHED_CHANGES
-- Captures changes to enriched claims for product layer
-- ============================================================================
CREATE OR REPLACE STREAM DOMAIN.STREAM_ENRICHED_CHANGES
ON TABLE DOMAIN.CLAIMS_ENRICHED
APPEND_ONLY = FALSE
SHOW_INITIAL_ROWS = TRUE
COMMENT = 'Captures changes to DOMAIN.CLAIMS_ENRICHED for product loading';

-- ============================================================================
-- VERIFICATION
-- ============================================================================
SHOW STREAMS IN SCHEMA DOMAIN;

SELECT 'Streams created successfully' AS STATUS;
