#!/usr/bin/env python3
"""Debug task creation issues."""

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

        # Check existing tasks
        print("Existing tasks:")
        cursor.execute("SHOW TASKS IN DATABASE DE_AGENT_DEMO")
        results = cursor.fetchall()
        for row in results:
            print(f"  Schema: {row[1]}, Name: {row[0]}, State: {row[10]}")

        # Check if DOMAIN.TASK_ENRICH_CLAIMS exists
        print("\nChecking DOMAIN.TASK_ENRICH_CLAIMS...")
        cursor.execute("DESC TASK DOMAIN.TASK_ENRICH_CLAIMS")
        results = cursor.fetchall()
        for row in results:
            print(f"  {row}")

        # Try creating a simpler task first (without COMMENT)
        print("\nCreating simpler TASK_LOAD_PRODUCT_CURRENT (no COMMENT)...")
        simple_task = """
CREATE OR REPLACE TASK PRODUCT.TASK_LOAD_PRODUCT_CURRENT
    WAREHOUSE = DE_AGENT_WH
    AFTER DOMAIN.TASK_ENRICH_CLAIMS
AS
SELECT 'test'
"""
        cursor.execute(simple_task)
        print("✓ Simple task created successfully")

        # Now try with COMMENT
        print("\nRecreating with COMMENT...")
        task_with_comment = """
CREATE OR REPLACE TASK PRODUCT.TASK_LOAD_PRODUCT_CURRENT
    WAREHOUSE = DE_AGENT_WH
    AFTER DOMAIN.TASK_ENRICH_CLAIMS
    COMMENT = 'Test comment'
AS
SELECT 'test'
"""
        cursor.execute(task_with_comment)
        print("✓ Task with COMMENT created successfully")

        # Now try with the full MERGE
        print("\nRecreating with full MERGE...")
        full_task = """CREATE OR REPLACE TASK PRODUCT.TASK_LOAD_PRODUCT_CURRENT
    WAREHOUSE = DE_AGENT_WH
    AFTER DOMAIN.TASK_ENRICH_CLAIMS
    COMMENT = 'Loads enriched claims into PRODUCT.CLAIMS_CURRENT_STATE'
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
        cursor.execute(full_task)
        print("✓ Full MERGE task created successfully")

    except Exception as e:
        print(f"Error: {e}")
        raise

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
