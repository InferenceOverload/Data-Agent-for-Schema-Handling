#!/usr/bin/env python3
"""Execute task chain and verify full pipeline works."""

import json
import os
import time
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

        # =====================================================================
        # STEP 1: Check current task status
        # =====================================================================
        print("=" * 70)
        print("STEP 1: Checking Task Status")
        print("=" * 70)

        cursor.execute("SHOW TASKS IN DATABASE DE_AGENT_DEMO")
        tasks = cursor.fetchall()

        print(f"\n{'Task Name':<40} {'Schema':<10} {'State':<12}")
        print("-" * 65)
        for task in tasks:
            name = task[0]
            schema = task[1]
            state = task[10]
            print(f"{name:<40} {schema:<10} {state:<12}")

        # =====================================================================
        # STEP 2: Resume tasks in correct order (children first, root last)
        # =====================================================================
        print("\n" + "=" * 70)
        print("STEP 2: Resuming Tasks (children first, root last)")
        print("=" * 70)

        resume_order = [
            "DOMAIN.TASK_AGGREGATE_ANALYTICS",
            "DOMAIN.TASK_LOAD_PRODUCT_CURRENT",
            "DOMAIN.TASK_ENRICH_CLAIMS"
        ]

        for task_name in resume_order:
            try:
                cursor.execute(f"ALTER TASK {task_name} RESUME")
                print(f"  ✓ Resumed: {task_name}")
            except Exception as e:
                if "already started" in str(e).lower() or "already resumed" in str(e).lower():
                    print(f"  ○ Already running: {task_name}")
                else:
                    print(f"  ✗ Error resuming {task_name}: {e}")

        # =====================================================================
        # STEP 3: Check stream status before execution
        # =====================================================================
        print("\n" + "=" * 70)
        print("STEP 3: Checking Stream Status")
        print("=" * 70)

        cursor.execute("SELECT SYSTEM$STREAM_HAS_DATA('DOMAIN.STREAM_CLAIMS_CHANGES')")
        stream1_has_data = cursor.fetchone()[0]
        print(f"  STREAM_CLAIMS_CHANGES has data: {stream1_has_data}")

        cursor.execute("SELECT SYSTEM$STREAM_HAS_DATA('DOMAIN.STREAM_ENRICHED_CHANGES')")
        stream2_has_data = cursor.fetchone()[0]
        print(f"  STREAM_ENRICHED_CHANGES has data: {stream2_has_data}")

        # =====================================================================
        # STEP 4: Execute root task to trigger the chain
        # =====================================================================
        print("\n" + "=" * 70)
        print("STEP 4: Executing Root Task (TASK_ENRICH_CLAIMS)")
        print("=" * 70)

        try:
            cursor.execute("EXECUTE TASK DOMAIN.TASK_ENRICH_CLAIMS")
            print("  ✓ Task execution triggered")
        except Exception as e:
            print(f"  ✗ Error: {e}")

        # =====================================================================
        # STEP 5: Wait and monitor task history
        # =====================================================================
        print("\n" + "=" * 70)
        print("STEP 5: Waiting for Task Chain to Complete (checking every 10s)")
        print("=" * 70)

        max_wait = 120  # 2 minutes max
        wait_interval = 10
        elapsed = 0

        while elapsed < max_wait:
            time.sleep(wait_interval)
            elapsed += wait_interval

            cursor.execute("""
                SELECT name, state, scheduled_time, completed_time,
                       error_code, error_message
                FROM TABLE(INFORMATION_SCHEMA.TASK_HISTORY())
                WHERE database_name = 'DE_AGENT_DEMO'
                  AND scheduled_time >= DATEADD(MINUTE, -5, CURRENT_TIMESTAMP())
                ORDER BY scheduled_time DESC
                LIMIT 10
            """)
            history = cursor.fetchall()

            print(f"\n  [{elapsed}s] Task History:")
            if not history:
                print("    No recent task executions found")
            else:
                for row in history:
                    name = row[0]
                    state = row[1]
                    error = row[5] if row[5] else ""
                    state_icon = "✓" if state == "SUCCEEDED" else ("✗" if state == "FAILED" else "○")
                    print(f"    {state_icon} {name}: {state} {error[:50] if error else ''}")

            # Check if all three tasks have completed successfully
            succeeded_tasks = [r[0] for r in history if r[1] == "SUCCEEDED"]
            if all(t in str(succeeded_tasks) for t in ["ENRICH", "PRODUCT", "ANALYTICS"]):
                print("\n  ✓ All tasks completed successfully!")
                break

        # =====================================================================
        # STEP 6: Verify row counts in all tables
        # =====================================================================
        print("\n" + "=" * 70)
        print("STEP 6: Verifying Row Counts Across All Layers")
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

        print(f"\n  {'Layer':<35} {'Row Count':>12}")
        print("  " + "-" * 50)
        for layer, count in counts:
            status = "✓" if count > 0 else "○"
            print(f"  {status} {layer:<33} {count:>12,}")

        # =====================================================================
        # STEP 7: Query sample enriched data
        # =====================================================================
        print("\n" + "=" * 70)
        print("STEP 7: Sample Enriched Data (Verify Joins Worked)")
        print("=" * 70)

        cursor.execute("""
            SELECT
                claim_id,
                claim_number,
                customer_full_name,
                policy_number,
                adjuster_full_name,
                claim_category,
                severity_level,
                priority_score,
                risk_score,
                sla_breach_flag
            FROM DOMAIN.CLAIMS_ENRICHED
            LIMIT 5
        """)
        enriched = cursor.fetchall()

        if enriched:
            print("\n  Sample enriched claims:")
            print("  " + "-" * 100)
            for row in enriched:
                print(f"""
  Claim ID: {row[0]} ({row[1]})
    Customer: {row[2]}
    Policy: {row[3]}
    Adjuster: {row[4]}
    Category: {row[5]}
    Severity: {row[6]} | Priority: {row[7]} | Risk: {row[8]}
    SLA Breach: {row[9]}""")
        else:
            print("\n  No enriched data found - task may not have processed yet")

        # =====================================================================
        # STEP 8: Query analytics aggregations
        # =====================================================================
        print("\n" + "=" * 70)
        print("STEP 8: Analytics Aggregations")
        print("=" * 70)

        cursor.execute("""
            SELECT
                claim_status,
                claim_category,
                customer_segment,
                total_claims,
                total_incurred,
                claims_with_fraud_flag,
                high_severity_claims,
                claims_breaching_sla
            FROM PRODUCT.CLAIMS_ANALYTICS
            ORDER BY total_claims DESC
            LIMIT 10
        """)
        analytics = cursor.fetchall()

        if analytics:
            print(f"\n  {'Status':<15} {'Category':<15} {'Segment':<10} {'Claims':>8} {'Incurred':>15} {'Fraud':>6} {'High Sev':>8} {'SLA Breach':>10}")
            print("  " + "-" * 100)
            for row in analytics:
                incurred = f"${row[4]:,.0f}" if row[4] else "$0"
                print(f"  {str(row[0]):<15} {str(row[1]):<15} {str(row[2]):<10} {row[3]:>8} {incurred:>15} {row[5]:>6} {row[6]:>8} {row[7]:>10}")
        else:
            print("\n  No analytics data found - task may not have processed yet")

        # =====================================================================
        # FINAL SUMMARY
        # =====================================================================
        print("\n" + "=" * 70)
        print("PIPELINE VERIFICATION SUMMARY")
        print("=" * 70)

        # Re-check counts
        cursor.execute("SELECT COUNT(*) FROM DOMAIN.CLAIMS_ENRICHED")
        enriched_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM PRODUCT.CLAIMS_CURRENT_STATE")
        product_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM PRODUCT.CLAIMS_ANALYTICS")
        analytics_count = cursor.fetchone()[0]

        all_good = enriched_count > 0 and product_count > 0 and analytics_count > 0

        if all_good:
            print("""
  ╔═══════════════════════════════════════════════════════════════════╗
  ║                     PIPELINE WORKING CORRECTLY                    ║
  ╠═══════════════════════════════════════════════════════════════════╣
  ║  ✓ STAGE.CLAIMS → DOMAIN.CLAIMS (via SP_PROCESS_CLAIMS)          ║
  ║  ✓ DOMAIN.CLAIMS → DOMAIN.CLAIMS_ENRICHED (via TASK_ENRICH)      ║
  ║  ✓ DOMAIN.CLAIMS_ENRICHED → PRODUCT.CLAIMS_CURRENT_STATE         ║
  ║  ✓ PRODUCT.CLAIMS_CURRENT_STATE → PRODUCT.CLAIMS_ANALYTICS       ║
  ╚═══════════════════════════════════════════════════════════════════╝
""")
        else:
            print(f"""
  ⚠ Pipeline may not have fully executed yet

  Current state:
    DOMAIN.CLAIMS_ENRICHED: {enriched_count} rows
    PRODUCT.CLAIMS_CURRENT_STATE: {product_count} rows
    PRODUCT.CLAIMS_ANALYTICS: {analytics_count} rows

  Try running again or check task history for errors.
""")

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
