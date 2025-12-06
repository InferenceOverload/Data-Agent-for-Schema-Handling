#!/usr/bin/env python3
"""Create all tasks in the DOMAIN schema (tasks in same graph must be in same schema)."""

import json
import os
from pathlib import Path

from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization
import snowflake.connector


def load_config(config_path: str) -> dict:
    with open(config_path, "r") as f:
        return json.load(f)


def load_private_key(key_path: str) -> bytes:
    key_path = os.path.expanduser(key_path)
    with open(key_path, "rb") as key_file:
        private_key = serialization.load_pem_private_key(
            key_file.read(),
            password=None,
            backend=default_backend()
        )
    return private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )


def main():
    setup_dir = Path(__file__).parent
    project_root = setup_dir.parent
    config_path = project_root / "config" / "snowflake_config.json"

    print("=" * 60)
    print("Creating Task Chain in DOMAIN Schema")
    print("=" * 60)

    config = load_config(str(config_path))
    private_key_bytes = load_private_key(config["private_key_path"])

    conn = snowflake.connector.connect(
        account=config["account"],
        user=config["user"],
        private_key=private_key_bytes,
        role=config["role"],
        warehouse=config.get("warehouse")
    )

    try:
        cursor = conn.cursor()
        cursor.execute("USE ROLE ACCOUNTADMIN")
        cursor.execute("USE DATABASE DE_AGENT_DEMO")
        cursor.execute("USE WAREHOUSE DE_AGENT_WH")

        # Task 1: TASK_ENRICH_CLAIMS (Root Task)
        print("\n[1/3] Creating DOMAIN.TASK_ENRICH_CLAIMS (root task)...")
        task1_sql = """CREATE OR REPLACE TASK DOMAIN.TASK_ENRICH_CLAIMS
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
)"""
        cursor.execute(task1_sql)
        print("    ✓ TASK_ENRICH_CLAIMS created")

        # Task 2: TASK_LOAD_PRODUCT_CURRENT (in DOMAIN schema)
        print("\n[2/3] Creating DOMAIN.TASK_LOAD_PRODUCT_CURRENT...")
        task2_sql = """CREATE OR REPLACE TASK DOMAIN.TASK_LOAD_PRODUCT_CURRENT
    WAREHOUSE = DE_AGENT_WH
    COMMENT = 'Loads enriched claims into PRODUCT.CLAIMS_CURRENT_STATE'
    AFTER DOMAIN.TASK_ENRICH_CLAIMS
AS
MERGE INTO PRODUCT.CLAIMS_CURRENT_STATE tgt
USING (
    SELECT e.claim_id, e.claim_number, e.policy_id, e.customer_id,
        e.claim_date, e.loss_date, e.reported_date, e.assigned_date, e.estimated_closure_date,
        e.modified_timestamp::DATE AS last_activity_date,
        e.initial_reserve, e.outstanding_reserve AS current_reserve, e.paid_amount AS paid_to_date,
        e.outstanding_reserve AS outstanding_amount, e.total_incurred, e.deductible_amount,
        e.expected_avg_cost AS expected_total_cost, 0 AS recovery_amount,
        e.claim_type, e.claim_category, e.claim_subcategory, e.claim_status, e.normalized_status, e.severity_level,
        e.policy_number, e.policy_type_name, e.policy_coverage_limit, e.policy_status,
        e.customer_full_name, e.customer_segment, e.customer_risk_tier, e.customer_state, e.customer_tenure_years,
        e.adjuster_id, e.adjuster_full_name, e.adjuster_specialization, e.examiner_id,
        e.priority_score, e.complexity_score, e.risk_score, e.fraud_flag, e.litigation_flag,
        e.sla_days, e.age_of_claim AS days_open, e.sla_breach_flag,
        CASE WHEN e.sla_breach_flag = TRUE THEN 0 ELSE GREATEST(0, e.sla_days - e.age_of_claim) END AS days_until_sla_breach,
        e.source_system, e.created_timestamp, CURRENT_TIMESTAMP() AS last_updated_timestamp,
        MD5(COALESCE(e.claim_status, '') || COALESCE(e.paid_amount::VARCHAR, '0') || COALESCE(e.outstanding_reserve::VARCHAR, '0') || COALESCE(e.adjuster_id::VARCHAR, '-1')) AS record_hash
    FROM DOMAIN.CLAIMS_ENRICHED e
    WHERE e.claim_id IN (SELECT DISTINCT claim_id FROM DOMAIN.STREAM_ENRICHED_CHANGES WHERE METADATA$ACTION = 'INSERT')
) src
ON tgt.claim_id = src.claim_id
WHEN MATCHED AND tgt.record_hash != src.record_hash THEN UPDATE SET
    tgt.claim_number = src.claim_number, tgt.policy_id = src.policy_id, tgt.customer_id = src.customer_id,
    tgt.claim_date = src.claim_date, tgt.loss_date = src.loss_date, tgt.reported_date = src.reported_date,
    tgt.assigned_date = src.assigned_date, tgt.estimated_closure_date = src.estimated_closure_date,
    tgt.last_activity_date = src.last_activity_date, tgt.initial_reserve = src.initial_reserve,
    tgt.current_reserve = src.current_reserve, tgt.paid_to_date = src.paid_to_date,
    tgt.outstanding_amount = src.outstanding_amount, tgt.total_incurred = src.total_incurred,
    tgt.deductible_amount = src.deductible_amount, tgt.expected_total_cost = src.expected_total_cost,
    tgt.claim_type = src.claim_type, tgt.claim_category = src.claim_category, tgt.claim_subcategory = src.claim_subcategory,
    tgt.claim_status = src.claim_status, tgt.normalized_status = src.normalized_status, tgt.severity_level = src.severity_level,
    tgt.policy_number = src.policy_number, tgt.policy_type_name = src.policy_type_name,
    tgt.policy_coverage_limit = src.policy_coverage_limit, tgt.policy_status = src.policy_status,
    tgt.customer_full_name = src.customer_full_name, tgt.customer_segment = src.customer_segment,
    tgt.customer_risk_tier = src.customer_risk_tier, tgt.customer_state = src.customer_state,
    tgt.customer_tenure_years = src.customer_tenure_years, tgt.adjuster_id = src.adjuster_id,
    tgt.adjuster_full_name = src.adjuster_full_name, tgt.adjuster_specialization = src.adjuster_specialization,
    tgt.examiner_id = src.examiner_id, tgt.priority_score = src.priority_score,
    tgt.complexity_score = src.complexity_score, tgt.risk_score = src.risk_score,
    tgt.fraud_flag = src.fraud_flag, tgt.litigation_flag = src.litigation_flag,
    tgt.sla_days = src.sla_days, tgt.days_open = src.days_open, tgt.sla_breach_flag = src.sla_breach_flag,
    tgt.days_until_sla_breach = src.days_until_sla_breach, tgt.last_updated_timestamp = src.last_updated_timestamp,
    tgt.record_hash = src.record_hash
WHEN NOT MATCHED THEN INSERT (
    claim_id, claim_number, policy_id, customer_id, claim_date, loss_date, reported_date, assigned_date, estimated_closure_date,
    last_activity_date, initial_reserve, current_reserve, paid_to_date, outstanding_amount, total_incurred,
    deductible_amount, expected_total_cost, recovery_amount, claim_type, claim_category, claim_subcategory,
    claim_status, normalized_status, severity_level, policy_number, policy_type_name, policy_coverage_limit, policy_status,
    customer_full_name, customer_segment, customer_risk_tier, customer_state, customer_tenure_years,
    adjuster_id, adjuster_full_name, adjuster_specialization, examiner_id,
    priority_score, complexity_score, risk_score, fraud_flag, litigation_flag,
    sla_days, days_open, sla_breach_flag, days_until_sla_breach, source_system, created_timestamp, last_updated_timestamp, record_hash
) VALUES (
    src.claim_id, src.claim_number, src.policy_id, src.customer_id, src.claim_date, src.loss_date, src.reported_date,
    src.assigned_date, src.estimated_closure_date, src.last_activity_date, src.initial_reserve, src.current_reserve,
    src.paid_to_date, src.outstanding_amount, src.total_incurred, src.deductible_amount, src.expected_total_cost, src.recovery_amount,
    src.claim_type, src.claim_category, src.claim_subcategory, src.claim_status, src.normalized_status, src.severity_level,
    src.policy_number, src.policy_type_name, src.policy_coverage_limit, src.policy_status,
    src.customer_full_name, src.customer_segment, src.customer_risk_tier, src.customer_state, src.customer_tenure_years,
    src.adjuster_id, src.adjuster_full_name, src.adjuster_specialization, src.examiner_id,
    src.priority_score, src.complexity_score, src.risk_score, src.fraud_flag, src.litigation_flag,
    src.sla_days, src.days_open, src.sla_breach_flag, src.days_until_sla_breach,
    src.source_system, src.created_timestamp, src.last_updated_timestamp, src.record_hash
)"""
        cursor.execute(task2_sql)
        print("    ✓ TASK_LOAD_PRODUCT_CURRENT created")

        # Task 3: TASK_AGGREGATE_ANALYTICS (in DOMAIN schema)
        print("\n[3/3] Creating DOMAIN.TASK_AGGREGATE_ANALYTICS...")
        task3_sql = """CREATE OR REPLACE TASK DOMAIN.TASK_AGGREGATE_ANALYTICS
    WAREHOUSE = DE_AGENT_WH
    COMMENT = 'Aggregates claims metrics for analytics and reporting'
    AFTER DOMAIN.TASK_LOAD_PRODUCT_CURRENT
AS
BEGIN
    TRUNCATE TABLE PRODUCT.CLAIMS_ANALYTICS;
    INSERT INTO PRODUCT.CLAIMS_ANALYTICS (
        claim_status, claim_category, customer_segment, adjuster_region,
        total_claims, open_claims, closed_claims, pending_claims, reopened_claims,
        total_incurred, total_paid, total_outstanding, avg_reserve, max_claim_amount, min_claim_amount,
        claims_with_fraud_flag, claims_with_litigation, claims_with_subrogation, high_severity_claims,
        avg_days_to_close, avg_days_to_first_contact, claims_breaching_sla, avg_complexity_score,
        report_month, report_quarter, report_year, created_timestamp, last_refreshed_timestamp
    )
    SELECT
        p.normalized_status AS claim_status, p.claim_category, p.customer_segment, adj.region AS adjuster_region,
        COUNT(*) AS total_claims,
        SUM(CASE WHEN p.normalized_status = 'OPEN' THEN 1 ELSE 0 END) AS open_claims,
        SUM(CASE WHEN p.normalized_status IN ('CLOSED_PAID', 'CLOSED_DENIED') THEN 1 ELSE 0 END) AS closed_claims,
        SUM(CASE WHEN p.normalized_status = 'PENDING' THEN 1 ELSE 0 END) AS pending_claims,
        SUM(CASE WHEN p.normalized_status = 'REOPENED' THEN 1 ELSE 0 END) AS reopened_claims,
        SUM(p.total_incurred) AS total_incurred,
        SUM(p.paid_to_date) AS total_paid,
        SUM(p.outstanding_amount) AS total_outstanding,
        AVG(p.current_reserve) AS avg_reserve,
        MAX(p.total_incurred) AS max_claim_amount,
        MIN(p.total_incurred) AS min_claim_amount,
        SUM(CASE WHEN p.fraud_flag = TRUE THEN 1 ELSE 0 END) AS claims_with_fraud_flag,
        SUM(CASE WHEN p.litigation_flag = TRUE THEN 1 ELSE 0 END) AS claims_with_litigation,
        0 AS claims_with_subrogation,
        SUM(CASE WHEN p.severity_level IN ('High', 'Critical') THEN 1 ELSE 0 END) AS high_severity_claims,
        AVG(CASE WHEN p.normalized_status IN ('CLOSED_PAID', 'CLOSED_DENIED') THEN p.days_open ELSE NULL END) AS avg_days_to_close,
        NULL AS avg_days_to_first_contact,
        SUM(CASE WHEN p.sla_breach_flag = TRUE THEN 1 ELSE 0 END) AS claims_breaching_sla,
        AVG(p.complexity_score) AS avg_complexity_score,
        DATE_TRUNC('MONTH', CURRENT_DATE()) AS report_month,
        CONCAT(YEAR(CURRENT_DATE()), '-Q', QUARTER(CURRENT_DATE())) AS report_quarter,
        YEAR(CURRENT_DATE()) AS report_year,
        CURRENT_TIMESTAMP() AS created_timestamp,
        CURRENT_TIMESTAMP() AS last_refreshed_timestamp
    FROM PRODUCT.CLAIMS_CURRENT_STATE p
    LEFT JOIN REF.ADJUSTERS adj ON p.adjuster_id = adj.adjuster_id
    GROUP BY p.normalized_status, p.claim_category, p.customer_segment, adj.region;
    RETURN 'Analytics aggregation completed';
END"""
        cursor.execute(task3_sql)
        print("    ✓ TASK_AGGREGATE_ANALYTICS created")

        # Show all tasks
        print("\n" + "=" * 60)
        print("Task Chain Created Successfully")
        print("=" * 60)
        cursor.execute("SHOW TASKS IN SCHEMA DOMAIN")
        results = cursor.fetchall()
        print("\nTasks in DOMAIN schema:")
        for row in results:
            print(f"  {row[0]}: State={row[10]}")

        # Show task graph
        print("\n" + "=" * 60)
        print("Task Dependency Graph")
        print("=" * 60)
        print("""
    STREAM_CLAIMS_CHANGES (CDC)
            │
            ▼
    ┌───────────────────────┐
    │  TASK_ENRICH_CLAIMS   │ ◄── Root task, runs every 5 min
    │  (Schedule: 5 MIN)    │     when stream has data
    └───────────────────────┘
            │
            ▼
    ┌───────────────────────────────┐
    │  TASK_LOAD_PRODUCT_CURRENT    │ ◄── Loads to PRODUCT layer
    │  (After: TASK_ENRICH_CLAIMS)  │
    └───────────────────────────────┘
            │
            ▼
    ┌───────────────────────────────┐
    │  TASK_AGGREGATE_ANALYTICS     │ ◄── Aggregates metrics
    │  (After: TASK_LOAD_PRODUCT)   │
    └───────────────────────────────┘
""")

        print("=" * 60)
        print("Note: All tasks are created in SUSPENDED state.")
        print("To start the pipeline, run:")
        print("  ALTER TASK DOMAIN.TASK_AGGREGATE_ANALYTICS RESUME;")
        print("  ALTER TASK DOMAIN.TASK_LOAD_PRODUCT_CURRENT RESUME;")
        print("  ALTER TASK DOMAIN.TASK_ENRICH_CLAIMS RESUME;")
        print("=" * 60)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
