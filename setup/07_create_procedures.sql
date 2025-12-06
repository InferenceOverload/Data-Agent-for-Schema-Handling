-- ============================================================================
-- DE_AGENT_DEMO - Claims Processing Stored Procedure
-- SP_PROCESS_CLAIMS: Process claims from STAGE to DOMAIN with SCD Type 2
--
-- Features:
--   - Data quality validation
--   - Business rule application
--   - SCD Type 2 change tracking
--   - Auto-assignment logic
--   - Comprehensive audit logging
--
-- Author: DE Agent Demo
-- Version: 1.0
-- ============================================================================

USE ROLE ACCOUNTADMIN;
USE DATABASE DE_AGENT_DEMO;
USE WAREHOUSE DE_AGENT_WH;

CREATE OR REPLACE PROCEDURE DOMAIN.SP_PROCESS_CLAIMS(P_BATCH_ID VARCHAR)
RETURNS VARIANT
LANGUAGE SQL
EXECUTE AS CALLER
AS
$$
DECLARE
    -- =========================================================================
    -- Variable Declarations
    -- =========================================================================
    v_procedure_name    VARCHAR DEFAULT 'SP_PROCESS_CLAIMS';
    v_start_time        TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP();
    v_log_id            INTEGER;

    -- Counters
    v_total_source      INTEGER DEFAULT 0;
    v_validated         INTEGER DEFAULT 0;
    v_inserted          INTEGER DEFAULT 0;
    v_updated           INTEGER DEFAULT 0;
    v_expired           INTEGER DEFAULT 0;
    v_skipped           INTEGER DEFAULT 0;
    v_errored           INTEGER DEFAULT 0;
    v_auto_assigned     INTEGER DEFAULT 0;
    v_tmp_count         INTEGER DEFAULT 0;

    -- Control flags
    v_has_errors        BOOLEAN DEFAULT FALSE;
    v_step_name         VARCHAR;

    -- Result object
    v_result            VARIANT;

BEGIN
    -- =========================================================================
    -- INITIALIZATION: Log procedure start
    -- =========================================================================
    v_step_name := 'INITIALIZATION';

    INSERT INTO DOMAIN.PROCESSING_LOG (
        batch_id, procedure_name, execution_status, start_timestamp,
        step_name, step_details
    ) VALUES (
        :P_BATCH_ID, :v_procedure_name, 'STARTED', :v_start_time,
        'INITIALIZATION', 'Beginning claims processing for batch: ' || :P_BATCH_ID
    );

    -- Get the log_id for updates
    SELECT MAX(log_id) INTO v_log_id
    FROM DOMAIN.PROCESSING_LOG
    WHERE batch_id = :P_BATCH_ID AND procedure_name = :v_procedure_name;

    -- Count source records
    SELECT COUNT(*) INTO v_total_source
    FROM STAGE.CLAIMS
    WHERE batch_id LIKE :P_BATCH_ID || '%' OR :P_BATCH_ID = 'ALL';

    -- =========================================================================
    -- SECTION 1: DATA QUALITY VALIDATION (Lines ~70-140)
    -- Validate required fields, referential integrity, and business rules
    -- =========================================================================
    v_step_name := 'DATA_QUALITY_VALIDATION';

    -- 1.1: Check for NULL required fields
    INSERT INTO DOMAIN.ERROR_LOG (
        batch_id, source_table, source_record_id, source_claim_number,
        error_category, error_code, error_severity, error_message,
        field_name, field_value
    )
    SELECT
        :P_BATCH_ID,
        'STAGE.CLAIMS',
        s.claim_id,
        s.claim_number,
        'VALIDATION',
        'NULL_REQUIRED',
        'ERROR',
        'Required field is NULL or empty',
        CASE
            WHEN s.claim_id IS NULL THEN 'claim_id'
            WHEN s.policy_id IS NULL THEN 'policy_id'
            WHEN s.customer_id IS NULL THEN 'customer_id'
            WHEN s.claim_date IS NULL THEN 'claim_date'
            WHEN s.claim_type IS NULL THEN 'claim_type'
            WHEN s.claim_status IS NULL THEN 'claim_status'
        END,
        NULL
    FROM STAGE.CLAIMS s
    WHERE (batch_id LIKE :P_BATCH_ID || '%' OR :P_BATCH_ID = 'ALL')
      AND (s.claim_id IS NULL OR s.policy_id IS NULL OR s.customer_id IS NULL
           OR s.claim_date IS NULL OR s.claim_type IS NULL OR s.claim_status IS NULL);

    -- 1.2: Validate foreign key to POLICIES
    INSERT INTO DOMAIN.ERROR_LOG (
        batch_id, source_table, source_record_id, source_claim_number,
        error_category, error_code, error_severity, error_message,
        field_name, field_value, expected_value
    )
    SELECT
        :P_BATCH_ID,
        'STAGE.CLAIMS',
        s.claim_id,
        s.claim_number,
        'REFERENTIAL',
        'FK_POLICY_NOT_FOUND',
        'WARNING',
        'Policy ID does not exist in REF.POLICIES',
        'policy_id',
        s.policy_id::VARCHAR,
        'Valid policy_id from REF.POLICIES'
    FROM STAGE.CLAIMS s
    LEFT JOIN REF.POLICIES p ON s.policy_id = p.policy_id
    WHERE (s.batch_id LIKE :P_BATCH_ID || '%' OR :P_BATCH_ID = 'ALL')
      AND p.policy_id IS NULL
      AND s.policy_id IS NOT NULL;

    -- 1.3: Validate foreign key to CUSTOMERS
    INSERT INTO DOMAIN.ERROR_LOG (
        batch_id, source_table, source_record_id, source_claim_number,
        error_category, error_code, error_severity, error_message,
        field_name, field_value
    )
    SELECT
        :P_BATCH_ID,
        'STAGE.CLAIMS',
        s.claim_id,
        s.claim_number,
        'REFERENTIAL',
        'FK_CUSTOMER_NOT_FOUND',
        'WARNING',
        'Customer ID does not exist in REF.CUSTOMERS',
        'customer_id',
        s.customer_id::VARCHAR
    FROM STAGE.CLAIMS s
    LEFT JOIN REF.CUSTOMERS c ON s.customer_id = c.customer_id
    WHERE (s.batch_id LIKE :P_BATCH_ID || '%' OR :P_BATCH_ID = 'ALL')
      AND c.customer_id IS NULL
      AND s.customer_id IS NOT NULL;

    -- 1.4: Validate date logic (loss_date <= reported_date)
    INSERT INTO DOMAIN.ERROR_LOG (
        batch_id, source_table, source_record_id, source_claim_number,
        error_category, error_code, error_severity, error_message,
        field_name, field_value, expected_value
    )
    SELECT
        :P_BATCH_ID,
        'STAGE.CLAIMS',
        s.claim_id,
        s.claim_number,
        'BUSINESS_RULE',
        'INVALID_DATE_SEQUENCE',
        'WARNING',
        'Date sequence violation: loss_date should be <= reported_date',
        'date_sequence',
        'loss_date=' || s.loss_date::VARCHAR || ', reported_date=' || s.reported_date::VARCHAR,
        'loss_date <= reported_date'
    FROM STAGE.CLAIMS s
    WHERE (s.batch_id LIKE :P_BATCH_ID || '%' OR :P_BATCH_ID = 'ALL')
      AND s.loss_date > s.reported_date;

    -- 1.5: Validate amounts (no negative values)
    INSERT INTO DOMAIN.ERROR_LOG (
        batch_id, source_table, source_record_id, source_claim_number,
        error_category, error_code, error_severity, error_message,
        field_name, field_value
    )
    SELECT
        :P_BATCH_ID,
        'STAGE.CLAIMS',
        s.claim_id,
        s.claim_number,
        'VALIDATION',
        'NEGATIVE_AMOUNT',
        'WARNING',
        'Financial amount is negative',
        'paid_amount',
        s.paid_amount::VARCHAR
    FROM STAGE.CLAIMS s
    WHERE (s.batch_id LIKE :P_BATCH_ID || '%' OR :P_BATCH_ID = 'ALL')
      AND s.paid_amount < 0;

    -- Count validation errors
    SELECT COUNT(*) INTO v_errored
    FROM DOMAIN.ERROR_LOG
    WHERE batch_id = :P_BATCH_ID AND error_severity = 'ERROR';

    -- =========================================================================
    -- SECTION 2: BUSINESS RULE APPLICATION (Lines ~140-250)
    -- Calculate derived fields and apply Hartford-specific business rules
    -- =========================================================================
    v_step_name := 'BUSINESS_RULE_APPLICATION';

    -- Create temporary table with all transformations applied
    CREATE OR REPLACE TEMPORARY TABLE DOMAIN.TMP_CLAIMS_TRANSFORMED AS
    SELECT
        s.claim_id,
        s.claim_number,
        s.policy_id,
        s.customer_id,
        s.claim_date,
        s.loss_date,
        s.reported_date,
        s.first_contact_date,
        s.inspection_date,
        s.initial_reserve,
        s.paid_amount,
        s.outstanding_reserve,
        s.total_incurred,
        s.deductible_amount,
        s.claim_type,
        s.claim_status,
        s.loss_location,
        s.loss_description,
        s.cause_of_loss,
        s.reporter_name,
        s.reporter_phone,
        s.reporter_email,
        s.reporter_relationship,
        s.adjuster_id,
        s.examiner_id,
        s.assigned_date,
        s.fraud_flag,
        s.subrogation_flag,
        s.litigation_flag,
        s.catastrophe_flag,
        s.created_timestamp,
        s.modified_timestamp,
        s.source_system,
        s.batch_id,
        s.record_version AS stage_record_version,

        -- DERIVED: days_to_report
        DATEDIFF(DAY, s.loss_date, s.reported_date) AS days_to_report,

        -- DERIVED: age_of_claim
        DATEDIFF(DAY, s.claim_date, CURRENT_DATE()) AS age_of_claim,

        -- DERIVED: days_since_last_update
        DATEDIFF(DAY, s.modified_timestamp::DATE, CURRENT_DATE()) AS days_since_last_update,

        -- DERIVED: complexity_score (1-10)
        LEAST(10,
            3
            + CASE WHEN s.total_incurred > 100000 THEN 3
                   WHEN s.total_incurred > 50000 THEN 2
                   ELSE 0 END
            + CASE WHEN s.claim_type IN ('AUT-LIA', 'HOM-LIA') THEN 1 ELSE 0 END
            + CASE WHEN s.fraud_flag = TRUE THEN 2 ELSE 0 END
            + CASE WHEN s.litigation_flag = TRUE THEN 1 ELSE 0 END
            + CASE WHEN s.catastrophe_flag = TRUE THEN 1 ELSE 0 END
        ) AS complexity_score,

        -- DERIVED: data_quality_score (0-100)
        (
            CASE WHEN s.first_contact_date IS NOT NULL THEN 10 ELSE 0 END
            + CASE WHEN s.inspection_date IS NOT NULL THEN 10 ELSE 0 END
            + CASE WHEN s.reporter_name IS NOT NULL THEN 10 ELSE 0 END
            + CASE WHEN s.reporter_phone IS NOT NULL THEN 10 ELSE 0 END
            + CASE WHEN s.reporter_email IS NOT NULL THEN 10 ELSE 0 END
            + CASE WHEN s.loss_description IS NOT NULL AND LENGTH(s.loss_description) > 20 THEN 15 ELSE 0 END
            + CASE WHEN s.cause_of_loss IS NOT NULL THEN 10 ELSE 0 END
            + CASE WHEN s.adjuster_id IS NOT NULL THEN 15 ELSE 0 END
            + CASE WHEN s.assigned_date IS NOT NULL THEN 10 ELSE 0 END
        ) AS data_quality_score,

        -- DERIVED: normalized_status
        CASE
            WHEN UPPER(s.claim_status) IN ('OPEN', 'NEW', 'RECEIVED') THEN 'OPEN'
            WHEN UPPER(s.claim_status) LIKE '%REVIEW%' THEN 'IN_REVIEW'
            WHEN UPPER(s.claim_status) LIKE '%PENDING%' THEN 'PENDING'
            WHEN UPPER(s.claim_status) LIKE '%INVESTIGATION%' THEN 'INVESTIGATING'
            WHEN UPPER(s.claim_status) IN ('APPROVED', 'ACCEPTED') THEN 'APPROVED'
            WHEN UPPER(s.claim_status) LIKE '%PAID%' THEN 'CLOSED_PAID'
            WHEN UPPER(s.claim_status) LIKE '%DENIED%' THEN 'CLOSED_DENIED'
            WHEN UPPER(s.claim_status) LIKE '%REOPEN%' THEN 'REOPENED'
            ELSE 'OTHER'
        END AS normalized_status,

        -- DERIVED: normalized_type
        CASE
            WHEN s.claim_type LIKE 'AUT-%' THEN 'AUTO'
            WHEN s.claim_type LIKE 'HOM-%' THEN 'PROPERTY'
            WHEN s.claim_type LIKE 'LIF-%' THEN 'LIFE'
            WHEN s.claim_type LIKE 'GEN-%' THEN 'GENERAL'
            ELSE 'UNKNOWN'
        END AS normalized_type,

        -- DERIVED: previous_claim_count (simplified - count all prior claims)
        0 AS previous_claim_count,

        -- DERIVED: customer_claim_frequency
        'MEDIUM' AS customer_claim_frequency,

        CURRENT_TIMESTAMP() AS domain_processed_timestamp

    FROM STAGE.CLAIMS s
    WHERE (s.batch_id LIKE :P_BATCH_ID || '%' OR :P_BATCH_ID = 'ALL')
      AND s.claim_id NOT IN (
          SELECT DISTINCT source_record_id
          FROM DOMAIN.ERROR_LOG
          WHERE batch_id = :P_BATCH_ID
            AND error_severity = 'ERROR'
            AND source_record_id IS NOT NULL
      );

    SELECT COUNT(*) INTO v_validated FROM DOMAIN.TMP_CLAIMS_TRANSFORMED;

    -- =========================================================================
    -- SECTION 3: SCD TYPE 2 LOGIC (Lines ~250-340)
    -- Handle inserts, updates with history tracking
    -- =========================================================================
    v_step_name := 'SCD_TYPE_2_PROCESSING';

    -- 3.1: Identify NEW claims
    CREATE OR REPLACE TEMPORARY TABLE DOMAIN.TMP_NEW_CLAIMS AS
    SELECT t.*
    FROM DOMAIN.TMP_CLAIMS_TRANSFORMED t
    LEFT JOIN DOMAIN.CLAIMS d ON t.claim_id = d.claim_id AND d.is_current = TRUE
    WHERE d.claim_id IS NULL;

    SELECT COUNT(*) INTO v_inserted FROM DOMAIN.TMP_NEW_CLAIMS;

    -- 3.2: Identify CHANGED claims
    CREATE OR REPLACE TEMPORARY TABLE DOMAIN.TMP_CHANGED_CLAIMS AS
    SELECT
        t.*,
        d.scd_version AS current_version,
        d.scd_effective_date AS original_effective_date
    FROM DOMAIN.TMP_CLAIMS_TRANSFORMED t
    INNER JOIN DOMAIN.CLAIMS d ON t.claim_id = d.claim_id AND d.is_current = TRUE
    WHERE (
        t.claim_status != d.claim_status
        OR ABS(COALESCE(t.paid_amount, 0) - COALESCE(d.paid_amount, 0)) > 100
        OR ABS(COALESCE(t.outstanding_reserve, 0) - COALESCE(d.outstanding_reserve, 0)) > 100
        OR COALESCE(t.adjuster_id, -1) != COALESCE(d.adjuster_id, -1)
        OR COALESCE(t.fraud_flag, FALSE) != COALESCE(d.fraud_flag, FALSE)
        OR COALESCE(t.litigation_flag, FALSE) != COALESCE(d.litigation_flag, FALSE)
    );

    SELECT COUNT(*) INTO v_updated FROM DOMAIN.TMP_CHANGED_CLAIMS;

    -- 3.3: Calculate skipped
    v_skipped := v_validated - v_inserted - v_updated;

    -- 3.4: EXPIRE old records for changed claims
    UPDATE DOMAIN.CLAIMS d
    SET
        scd_end_date = DATEADD(DAY, -1, CURRENT_DATE()),
        is_current = FALSE
    WHERE d.claim_id IN (SELECT claim_id FROM DOMAIN.TMP_CHANGED_CLAIMS)
      AND d.is_current = TRUE;

    SELECT COUNT(*) INTO v_expired
    FROM DOMAIN.TMP_CHANGED_CLAIMS;

    -- 3.5: INSERT new claims
    INSERT INTO DOMAIN.CLAIMS (
        claim_id, claim_number, policy_id, customer_id,
        claim_date, loss_date, reported_date, first_contact_date, inspection_date,
        initial_reserve, paid_amount, outstanding_reserve, total_incurred, deductible_amount,
        claim_type, claim_status, loss_location, loss_description, cause_of_loss,
        reporter_name, reporter_phone, reporter_email, reporter_relationship,
        adjuster_id, examiner_id, assigned_date,
        fraud_flag, subrogation_flag, litigation_flag, catastrophe_flag,
        created_timestamp, modified_timestamp, source_system, batch_id, stage_record_version,
        days_to_report, age_of_claim, days_since_last_update,
        complexity_score, data_quality_score, normalized_status, normalized_type,
        previous_claim_count, customer_claim_frequency, domain_processed_timestamp,
        scd_effective_date, scd_end_date, is_current, scd_version
    )
    SELECT
        claim_id, claim_number, policy_id, customer_id,
        claim_date, loss_date, reported_date, first_contact_date, inspection_date,
        initial_reserve, paid_amount, outstanding_reserve, total_incurred, deductible_amount,
        claim_type, claim_status, loss_location, loss_description, cause_of_loss,
        reporter_name, reporter_phone, reporter_email, reporter_relationship,
        adjuster_id, examiner_id, assigned_date,
        fraud_flag, subrogation_flag, litigation_flag, catastrophe_flag,
        created_timestamp, modified_timestamp, source_system, batch_id, stage_record_version,
        days_to_report, age_of_claim, days_since_last_update,
        complexity_score, data_quality_score, normalized_status, normalized_type,
        previous_claim_count, customer_claim_frequency, domain_processed_timestamp,
        claim_date,
        TO_DATE('9999-12-31'),
        TRUE,
        1
    FROM DOMAIN.TMP_NEW_CLAIMS;

    -- 3.6: INSERT new version for changed claims
    INSERT INTO DOMAIN.CLAIMS (
        claim_id, claim_number, policy_id, customer_id,
        claim_date, loss_date, reported_date, first_contact_date, inspection_date,
        initial_reserve, paid_amount, outstanding_reserve, total_incurred, deductible_amount,
        claim_type, claim_status, loss_location, loss_description, cause_of_loss,
        reporter_name, reporter_phone, reporter_email, reporter_relationship,
        adjuster_id, examiner_id, assigned_date,
        fraud_flag, subrogation_flag, litigation_flag, catastrophe_flag,
        created_timestamp, modified_timestamp, source_system, batch_id, stage_record_version,
        days_to_report, age_of_claim, days_since_last_update,
        complexity_score, data_quality_score, normalized_status, normalized_type,
        previous_claim_count, customer_claim_frequency, domain_processed_timestamp,
        scd_effective_date, scd_end_date, is_current, scd_version
    )
    SELECT
        claim_id, claim_number, policy_id, customer_id,
        claim_date, loss_date, reported_date, first_contact_date, inspection_date,
        initial_reserve, paid_amount, outstanding_reserve, total_incurred, deductible_amount,
        claim_type, claim_status, loss_location, loss_description, cause_of_loss,
        reporter_name, reporter_phone, reporter_email, reporter_relationship,
        adjuster_id, examiner_id, assigned_date,
        fraud_flag, subrogation_flag, litigation_flag, catastrophe_flag,
        created_timestamp, modified_timestamp, source_system, batch_id, stage_record_version,
        days_to_report, age_of_claim, days_since_last_update,
        complexity_score, data_quality_score, normalized_status, normalized_type,
        previous_claim_count, customer_claim_frequency, domain_processed_timestamp,
        CURRENT_DATE(),
        TO_DATE('9999-12-31'),
        TRUE,
        current_version + 1
    FROM DOMAIN.TMP_CHANGED_CLAIMS;

    -- =========================================================================
    -- SECTION 4: AUTO-ASSIGNMENT RULES (Lines ~340-380)
    -- =========================================================================
    v_step_name := 'AUTO_ASSIGNMENT';

    -- Create temp table with adjuster assignments for high-value unassigned claims
    CREATE OR REPLACE TEMPORARY TABLE DOMAIN.TMP_AUTO_ASSIGN AS
    SELECT
        dc.claim_id,
        dc.scd_version,
        (
            SELECT MIN(a.adjuster_id)
            FROM REF.ADJUSTERS a
            WHERE a.status = 'Active'
              AND a.specialization = CASE
                  WHEN dc.normalized_type = 'AUTO' THEN 'Auto'
                  WHEN dc.normalized_type = 'PROPERTY' THEN 'Property'
                  ELSE 'Casualty'
              END
        ) AS new_adjuster_id
    FROM DOMAIN.CLAIMS dc
    WHERE dc.is_current = TRUE
      AND dc.adjuster_id IS NULL
      AND dc.total_incurred > 100000
      AND dc.normalized_status IN ('OPEN', 'IN_REVIEW');

    -- Apply auto-assignments
    UPDATE DOMAIN.CLAIMS dc
    SET
        adjuster_id = aa.new_adjuster_id,
        assigned_date = CURRENT_DATE()
    FROM DOMAIN.TMP_AUTO_ASSIGN aa
    WHERE dc.claim_id = aa.claim_id
      AND dc.scd_version = aa.scd_version;

    SELECT COUNT(*) INTO v_auto_assigned FROM DOMAIN.TMP_AUTO_ASSIGN;

    DROP TABLE IF EXISTS DOMAIN.TMP_AUTO_ASSIGN;

    -- Update adjuster caseloads using a merge pattern
    MERGE INTO REF.ADJUSTERS a
    USING (
        SELECT adjuster_id, COUNT(*) as case_count
        FROM DOMAIN.CLAIMS dc
        WHERE dc.is_current = TRUE
          AND dc.normalized_status NOT IN ('CLOSED_PAID', 'CLOSED_DENIED')
          AND dc.adjuster_id IS NOT NULL
        GROUP BY adjuster_id
    ) counts
    ON a.adjuster_id = counts.adjuster_id
    WHEN MATCHED THEN UPDATE SET current_caseload = counts.case_count;

    -- =========================================================================
    -- SECTION 5: AUDIT & COMPLETION (Lines ~380-430)
    -- =========================================================================
    v_step_name := 'AUDIT_AND_COMPLETION';

    -- Update processing log
    UPDATE DOMAIN.PROCESSING_LOG
    SET
        execution_status = 'COMPLETED',
        end_timestamp = CURRENT_TIMESTAMP(),
        duration_seconds = DATEDIFF(SECOND, start_timestamp, CURRENT_TIMESTAMP()),
        records_processed = :v_validated,
        records_inserted = :v_inserted,
        records_updated = :v_updated,
        records_expired = :v_expired,
        records_skipped = :v_skipped,
        records_errored = :v_errored,
        step_name = 'COMPLETED',
        step_details = 'Processing completed. Source: ' || :v_total_source ||
                       ', New: ' || :v_inserted || ', Updated: ' || :v_updated
    WHERE log_id = :v_log_id;

    -- Insert/update batch control
    DELETE FROM DOMAIN.BATCH_CONTROL WHERE batch_id = :P_BATCH_ID;

    INSERT INTO DOMAIN.BATCH_CONTROL (
        batch_id, batch_type, source_system, batch_status,
        record_count_source, record_count_processed,
        started_timestamp, completed_timestamp
    ) VALUES (
        :P_BATCH_ID,
        'INCREMENTAL',
        'STAGE.CLAIMS',
        'COMPLETED',
        :v_total_source,
        :v_validated,
        :v_start_time,
        CURRENT_TIMESTAMP()
    );

    -- Build result
    v_result := OBJECT_CONSTRUCT(
        'status', 'SUCCESS',
        'batch_id', :P_BATCH_ID,
        'source_records', :v_total_source,
        'validated_records', :v_validated,
        'inserted', :v_inserted,
        'updated', :v_updated,
        'expired', :v_expired,
        'skipped', :v_skipped,
        'errors', :v_errored,
        'auto_assigned', :v_auto_assigned,
        'duration_seconds', DATEDIFF(SECOND, :v_start_time, CURRENT_TIMESTAMP())
    );

    -- Cleanup
    DROP TABLE IF EXISTS DOMAIN.TMP_CLAIMS_TRANSFORMED;
    DROP TABLE IF EXISTS DOMAIN.TMP_NEW_CLAIMS;
    DROP TABLE IF EXISTS DOMAIN.TMP_CHANGED_CLAIMS;

    RETURN v_result;

EXCEPTION
    WHEN OTHER THEN
        LET err_code := SQLCODE;
        LET err_msg := SQLERRM;

        UPDATE DOMAIN.PROCESSING_LOG
        SET
            execution_status = 'FAILED',
            end_timestamp = CURRENT_TIMESTAMP(),
            step_name = :v_step_name,
            error_message = :err_msg
        WHERE log_id = :v_log_id;

        RETURN OBJECT_CONSTRUCT(
            'status', 'FAILED',
            'batch_id', :P_BATCH_ID,
            'step', :v_step_name,
            'error_code', :err_code,
            'error_message', :err_msg
        );
END;
$$;

GRANT USAGE ON PROCEDURE DOMAIN.SP_PROCESS_CLAIMS(VARCHAR) TO ROLE ACCOUNTADMIN;

SELECT 'Stored procedure SP_PROCESS_CLAIMS created successfully' AS STATUS;
