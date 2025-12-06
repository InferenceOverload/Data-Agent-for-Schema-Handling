#!/usr/bin/env python3
"""Debug why product tasks didn't populate data."""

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

        print("=" * 70)
        print("Debugging Product Tasks")
        print("=" * 70)

        # Check stream status
        print("\n1. Stream Status:")
        cursor.execute("SELECT SYSTEM$STREAM_HAS_DATA('DOMAIN.STREAM_ENRICHED_CHANGES')")
        has_data = cursor.fetchone()[0]
        print(f"   STREAM_ENRICHED_CHANGES has data: {has_data}")

        # Check stream contents
        print("\n2. Stream Contents (sample):")
        cursor.execute("""
            SELECT claim_id, METADATA$ACTION, METADATA$ISUPDATE
            FROM DOMAIN.STREAM_ENRICHED_CHANGES
            LIMIT 5
        """)
        stream_rows = cursor.fetchall()
        if stream_rows:
            for row in stream_rows:
                print(f"   claim_id={row[0]}, action={row[1]}, isupdate={row[2]}")
        else:
            print("   Stream is empty (already consumed)")

        # Check task history for errors
        print("\n3. Recent Task History:")
        cursor.execute("""
            SELECT name, state, error_code, error_message,
                   query_id, return_value
            FROM TABLE(INFORMATION_SCHEMA.TASK_HISTORY())
            WHERE database_name = 'DE_AGENT_DEMO'
            ORDER BY scheduled_time DESC
            LIMIT 10
        """)
        history = cursor.fetchall()
        for row in history:
            print(f"   {row[0]}: {row[1]}")
            if row[2]:
                print(f"      Error: {row[2]} - {row[3]}")
            if row[5]:
                print(f"      Return: {row[5]}")

        # Try to run the product loading manually
        print("\n4. Running Product Load Manually...")

        # First check if CLAIMS_ENRICHED has data
        cursor.execute("SELECT COUNT(*) FROM DOMAIN.CLAIMS_ENRICHED")
        enriched_count = cursor.fetchone()[0]
        print(f"   CLAIMS_ENRICHED count: {enriched_count}")

        if enriched_count > 0:
            print("\n5. Running direct MERGE into PRODUCT.CLAIMS_CURRENT_STATE...")

            # Simplified merge that doesn't rely on stream
            cursor.execute("""
                MERGE INTO PRODUCT.CLAIMS_CURRENT_STATE tgt
                USING (
                    SELECT
                        e.claim_id, e.claim_number, e.policy_id, e.customer_id,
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
                ) src
                ON tgt.claim_id = src.claim_id
                WHEN MATCHED THEN UPDATE SET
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
                )
            """)
            print("   ✓ MERGE completed")

            cursor.execute("SELECT COUNT(*) FROM PRODUCT.CLAIMS_CURRENT_STATE")
            product_count = cursor.fetchone()[0]
            print(f"   CLAIMS_CURRENT_STATE count: {product_count}")

            # Now run analytics
            print("\n6. Running Analytics Aggregation...")
            cursor.execute("TRUNCATE TABLE PRODUCT.CLAIMS_ANALYTICS")
            cursor.execute("""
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
                GROUP BY p.normalized_status, p.claim_category, p.customer_segment, adj.region
            """)
            print("   ✓ Analytics aggregation completed")

            cursor.execute("SELECT COUNT(*) FROM PRODUCT.CLAIMS_ANALYTICS")
            analytics_count = cursor.fetchone()[0]
            print(f"   CLAIMS_ANALYTICS count: {analytics_count}")

        # Final summary
        print("\n" + "=" * 70)
        print("FINAL ROW COUNTS")
        print("=" * 70)
        cursor.execute("""
            SELECT 'STAGE.CLAIMS' as layer, COUNT(*) as row_count FROM STAGE.CLAIMS
            UNION ALL
            SELECT 'DOMAIN.CLAIMS', COUNT(*) FROM DOMAIN.CLAIMS
            UNION ALL
            SELECT 'DOMAIN.CLAIMS_ENRICHED', COUNT(*) FROM DOMAIN.CLAIMS_ENRICHED
            UNION ALL
            SELECT 'PRODUCT.CLAIMS_CURRENT_STATE', COUNT(*) FROM PRODUCT.CLAIMS_CURRENT_STATE
            UNION ALL
            SELECT 'PRODUCT.CLAIMS_ANALYTICS', COUNT(*) FROM PRODUCT.CLAIMS_ANALYTICS
        """)
        counts = cursor.fetchall()
        for layer, count in counts:
            status = "✓" if count > 0 else "○"
            print(f"  {status} {layer:<35} {count:>8,}")

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
