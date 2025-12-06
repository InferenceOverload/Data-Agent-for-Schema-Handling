USE ROLE ACCOUNTADMIN;
USE DATABASE DE_AGENT_DEMO;
USE WAREHOUSE DE_AGENT_WH;

CREATE OR REPLACE TASK DOMAIN.TASK_ENRICH_CLAIMS
    WAREHOUSE = DE_AGENT_WH
    SCHEDULE = '5 MINUTE'
    ALLOW_OVERLAPPING_EXECUTION = FALSE
    COMMENT = 'Enriches DOMAIN.CLAIMS with reference data and derived calculations'
WHEN
    SYSTEM$STREAM_HAS_DATA('DOMAIN.STREAM_CLAIMS_CHANGES')
AS
MERGE INTO DOMAIN.CLAIMS_ENRICHED tgt
USING (
    SELECT
        src.claim_id, src.claim_number, src.policy_id, src.customer_id,
        src.claim_date, src.loss_date, src.reported_date, src.first_contact_date, src.inspection_date,
        src.initial_reserve, src.paid_amount, src.outstanding_reserve, src.total_incurred, src.deductible_amount,
        src.claim_type, src.claim_status, src.loss_location, src.loss_description, src.cause_of_loss,
        src.reporter_name, src.reporter_phone, src.reporter_email, src.reporter_relationship,
        src.adjuster_id, src.examiner_id, src.assigned_date,
        src.fraud_flag, src.subrogation_flag, src.litigation_flag, src.catastrophe_flag,
        src.created_timestamp, src.modified_timestamp, src.source_system, src.batch_id, src.stage_record_version,
        src.days_to_report, src.age_of_claim, src.days_since_last_update,
        src.complexity_score, src.data_quality_score, src.normalized_status, src.normalized_type,
        src.previous_claim_count, src.customer_claim_frequency, src.domain_processed_timestamp,
        pol.policy_number,
        pol.policy_type AS policy_type_name,
        pol.coverage_a_limit AS policy_coverage_limit,
        pol.premium_amount AS policy_premium_amount,
        pol.status AS policy_status,
        cust.first_name || ' ' || cust.last_name AS customer_full_name,
        cust.email AS customer_email,
        cust.state AS customer_state,
        cust.customer_segment,
        cust.lifetime_value AS customer_lifetime_value,
        cust.risk_tier AS customer_risk_tier,
        cust.account_status AS customer_account_status,
        DATEDIFF(YEAR, cust.join_date, CURRENT_DATE()) AS customer_tenure_years,
        COALESCE(adj.first_name || ' ' || adj.last_name, 'Unassigned') AS adjuster_full_name,
        adj.specialization AS adjuster_specialization,
        adj.experience_years AS adjuster_experience_years,
        ct.category AS claim_category,
        ct.subcategory AS claim_subcategory,
        ct.avg_cost AS expected_avg_cost,
        ct.sla_days,
        CASE WHEN src.total_incurred > 100000 THEN 'Critical' WHEN src.total_incurred > 50000 THEN 'High' WHEN src.total_incurred > 10000 THEN 'Medium' ELSE 'Low' END AS severity_level,
        LEAST(100, GREATEST(1, CASE WHEN src.total_incurred > 100000 THEN 40 WHEN src.total_incurred > 50000 THEN 30 WHEN src.total_incurred > 10000 THEN 20 ELSE 10 END + CASE WHEN src.age_of_claim > 60 THEN 30 WHEN src.age_of_claim > 30 THEN 25 WHEN src.age_of_claim > 14 THEN 15 WHEN src.age_of_claim > 7 THEN 10 ELSE 5 END + CASE WHEN cust.customer_segment = 'Gold' THEN 20 WHEN cust.customer_segment = 'Silver' THEN 15 ELSE 10 END + CASE WHEN src.age_of_claim > COALESCE(ct.sla_days, 30) THEN 10 WHEN src.age_of_claim > COALESCE(ct.sla_days, 30) * 0.8 THEN 7 WHEN src.age_of_claim > COALESCE(ct.sla_days, 30) * 0.5 THEN 3 ELSE 0 END)) AS priority_score,
        DATEADD(DAY, COALESCE(ct.sla_days, 30) + (src.complexity_score * 3), src.claim_date) AS estimated_closure_date,
        CASE WHEN src.age_of_claim > COALESCE(ct.sla_days, 30) THEN TRUE ELSE FALSE END AS sla_breach_flag,
        LEAST(100, CASE WHEN src.fraud_flag = TRUE THEN 40 ELSE 0 END + CASE WHEN src.litigation_flag = TRUE THEN 20 ELSE 0 END + CASE WHEN cust.risk_tier = 'High' THEN 20 ELSE 0 END + CASE WHEN src.previous_claim_count > 3 THEN 15 ELSE src.previous_claim_count * 5 END + CASE WHEN src.total_incurred > ct.avg_cost * 2 THEN 10 ELSE 0 END) AS risk_score,
        CURRENT_TIMESTAMP() AS enriched_timestamp
    FROM DOMAIN.STREAM_CLAIMS_CHANGES src
    LEFT JOIN REF.POLICIES pol ON src.policy_id = pol.policy_id
    LEFT JOIN REF.CUSTOMERS cust ON src.customer_id = cust.customer_id
    LEFT JOIN REF.ADJUSTERS adj ON src.adjuster_id = adj.adjuster_id
    LEFT JOIN REF.CLAIM_TYPES ct ON src.claim_type = ct.claim_type_code
    WHERE src.METADATA$ACTION = 'INSERT' AND src.is_current = TRUE
) enriched
ON tgt.claim_id = enriched.claim_id
WHEN MATCHED THEN UPDATE SET
    tgt.claim_number = enriched.claim_number, tgt.policy_id = enriched.policy_id, tgt.customer_id = enriched.customer_id,
    tgt.claim_date = enriched.claim_date, tgt.loss_date = enriched.loss_date, tgt.reported_date = enriched.reported_date,
    tgt.first_contact_date = enriched.first_contact_date, tgt.inspection_date = enriched.inspection_date,
    tgt.initial_reserve = enriched.initial_reserve, tgt.paid_amount = enriched.paid_amount,
    tgt.outstanding_reserve = enriched.outstanding_reserve, tgt.total_incurred = enriched.total_incurred,
    tgt.deductible_amount = enriched.deductible_amount, tgt.claim_type = enriched.claim_type,
    tgt.claim_status = enriched.claim_status, tgt.loss_location = enriched.loss_location,
    tgt.loss_description = enriched.loss_description, tgt.cause_of_loss = enriched.cause_of_loss,
    tgt.reporter_name = enriched.reporter_name, tgt.reporter_phone = enriched.reporter_phone,
    tgt.reporter_email = enriched.reporter_email, tgt.reporter_relationship = enriched.reporter_relationship,
    tgt.adjuster_id = enriched.adjuster_id, tgt.examiner_id = enriched.examiner_id, tgt.assigned_date = enriched.assigned_date,
    tgt.fraud_flag = enriched.fraud_flag, tgt.subrogation_flag = enriched.subrogation_flag,
    tgt.litigation_flag = enriched.litigation_flag, tgt.catastrophe_flag = enriched.catastrophe_flag,
    tgt.created_timestamp = enriched.created_timestamp, tgt.modified_timestamp = enriched.modified_timestamp,
    tgt.source_system = enriched.source_system, tgt.batch_id = enriched.batch_id,
    tgt.days_to_report = enriched.days_to_report, tgt.age_of_claim = enriched.age_of_claim,
    tgt.days_since_last_update = enriched.days_since_last_update, tgt.complexity_score = enriched.complexity_score,
    tgt.data_quality_score = enriched.data_quality_score, tgt.normalized_status = enriched.normalized_status,
    tgt.normalized_type = enriched.normalized_type, tgt.previous_claim_count = enriched.previous_claim_count,
    tgt.customer_claim_frequency = enriched.customer_claim_frequency, tgt.domain_processed_timestamp = enriched.domain_processed_timestamp,
    tgt.policy_number = enriched.policy_number, tgt.policy_type_name = enriched.policy_type_name,
    tgt.policy_coverage_limit = enriched.policy_coverage_limit, tgt.policy_premium_amount = enriched.policy_premium_amount,
    tgt.policy_status = enriched.policy_status, tgt.customer_full_name = enriched.customer_full_name,
    tgt.customer_email = enriched.customer_email, tgt.customer_state = enriched.customer_state,
    tgt.customer_segment = enriched.customer_segment, tgt.customer_lifetime_value = enriched.customer_lifetime_value,
    tgt.customer_risk_tier = enriched.customer_risk_tier, tgt.customer_account_status = enriched.customer_account_status,
    tgt.customer_tenure_years = enriched.customer_tenure_years, tgt.adjuster_full_name = enriched.adjuster_full_name,
    tgt.adjuster_specialization = enriched.adjuster_specialization, tgt.adjuster_experience_years = enriched.adjuster_experience_years,
    tgt.claim_category = enriched.claim_category, tgt.claim_subcategory = enriched.claim_subcategory,
    tgt.expected_avg_cost = enriched.expected_avg_cost, tgt.sla_days = enriched.sla_days,
    tgt.severity_level = enriched.severity_level, tgt.priority_score = enriched.priority_score,
    tgt.estimated_closure_date = enriched.estimated_closure_date, tgt.sla_breach_flag = enriched.sla_breach_flag,
    tgt.risk_score = enriched.risk_score, tgt.enriched_timestamp = enriched.enriched_timestamp
WHEN NOT MATCHED THEN INSERT (
    claim_id, claim_number, policy_id, customer_id, claim_date, loss_date, reported_date, first_contact_date, inspection_date,
    initial_reserve, paid_amount, outstanding_reserve, total_incurred, deductible_amount,
    claim_type, claim_status, loss_location, loss_description, cause_of_loss,
    reporter_name, reporter_phone, reporter_email, reporter_relationship,
    adjuster_id, examiner_id, assigned_date, fraud_flag, subrogation_flag, litigation_flag, catastrophe_flag,
    created_timestamp, modified_timestamp, source_system, batch_id,
    days_to_report, age_of_claim, days_since_last_update, complexity_score, data_quality_score, normalized_status, normalized_type,
    previous_claim_count, customer_claim_frequency, domain_processed_timestamp,
    policy_number, policy_type_name, policy_coverage_limit, policy_premium_amount, policy_status,
    customer_full_name, customer_email, customer_state, customer_segment,
    customer_lifetime_value, customer_risk_tier, customer_account_status, customer_tenure_years,
    adjuster_full_name, adjuster_specialization, adjuster_experience_years,
    claim_category, claim_subcategory, expected_avg_cost, sla_days,
    severity_level, priority_score, estimated_closure_date, sla_breach_flag, risk_score, enriched_timestamp
) VALUES (
    enriched.claim_id, enriched.claim_number, enriched.policy_id, enriched.customer_id,
    enriched.claim_date, enriched.loss_date, enriched.reported_date, enriched.first_contact_date, enriched.inspection_date,
    enriched.initial_reserve, enriched.paid_amount, enriched.outstanding_reserve, enriched.total_incurred, enriched.deductible_amount,
    enriched.claim_type, enriched.claim_status, enriched.loss_location, enriched.loss_description, enriched.cause_of_loss,
    enriched.reporter_name, enriched.reporter_phone, enriched.reporter_email, enriched.reporter_relationship,
    enriched.adjuster_id, enriched.examiner_id, enriched.assigned_date,
    enriched.fraud_flag, enriched.subrogation_flag, enriched.litigation_flag, enriched.catastrophe_flag,
    enriched.created_timestamp, enriched.modified_timestamp, enriched.source_system, enriched.batch_id,
    enriched.days_to_report, enriched.age_of_claim, enriched.days_since_last_update,
    enriched.complexity_score, enriched.data_quality_score, enriched.normalized_status, enriched.normalized_type,
    enriched.previous_claim_count, enriched.customer_claim_frequency, enriched.domain_processed_timestamp,
    enriched.policy_number, enriched.policy_type_name, enriched.policy_coverage_limit, enriched.policy_premium_amount, enriched.policy_status,
    enriched.customer_full_name, enriched.customer_email, enriched.customer_state, enriched.customer_segment,
    enriched.customer_lifetime_value, enriched.customer_risk_tier, enriched.customer_account_status, enriched.customer_tenure_years,
    enriched.adjuster_full_name, enriched.adjuster_specialization, enriched.adjuster_experience_years,
    enriched.claim_category, enriched.claim_subcategory, enriched.expected_avg_cost, enriched.sla_days,
    enriched.severity_level, enriched.priority_score, enriched.estimated_closure_date, enriched.sla_breach_flag, enriched.risk_score,
    enriched.enriched_timestamp
);
