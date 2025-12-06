#!/usr/bin/env python3
"""Verify task chain and show first 50 lines of TASK_ENRICH_CLAIMS."""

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

        # =====================================================================
        # SECTION 1: Task Definitions (First 50 lines of TASK_ENRICH_CLAIMS)
        # =====================================================================
        print("=" * 80)
        print("TASK DEFINITIONS - TASK_ENRICH_CLAIMS (First 50 lines)")
        print("=" * 80)

        cursor.execute("DESC TASK DOMAIN.TASK_ENRICH_CLAIMS")
        result = cursor.fetchone()
        task_definition = result[10]  # The 11th column contains the task body

        lines = task_definition.split('\n')
        for i, line in enumerate(lines[:50], 1):
            print(f"{i:3d}| {line}")

        if len(lines) > 50:
            print(f"... ({len(lines) - 50} more lines)")

        # =====================================================================
        # SECTION 2: Task Dependency Graph
        # =====================================================================
        print("\n" + "=" * 80)
        print("TASK DEPENDENCY GRAPH")
        print("=" * 80)

        cursor.execute("""
            SELECT
                name,
                database_name,
                schema_name,
                state,
                schedule,
                predecessors,
                condition,
                comment
            FROM TABLE(INFORMATION_SCHEMA.TASK_DEPENDENTS(
                TASK_NAME => 'DOMAIN.TASK_ENRICH_CLAIMS',
                RECURSIVE => TRUE
            ))
        """)
        dependents = cursor.fetchall()

        # Also get root task info
        cursor.execute("SHOW TASKS LIKE 'TASK_ENRICH_CLAIMS' IN SCHEMA DOMAIN")
        root = cursor.fetchone()

        print("""
┌─────────────────────────────────────────────────────────────────────────────┐
│                        CLAIMS PROCESSING PIPELINE                           │
└─────────────────────────────────────────────────────────────────────────────┘

    ╔═══════════════════════════════════════════════════════════════════════╗
    ║  STREAM: DOMAIN.STREAM_CLAIMS_CHANGES                                 ║
    ║  └─ Captures INSERT/UPDATE/DELETE on DOMAIN.CLAIMS                    ║
    ╚═══════════════════════════════════════════════════════════════════════╝
                                    │
                                    ▼
    ╔═══════════════════════════════════════════════════════════════════════╗
    ║  TASK: DOMAIN.TASK_ENRICH_CLAIMS                        [ROOT TASK]   ║
    ║  ├─ Schedule: Every 5 minutes                                         ║
    ║  ├─ Condition: SYSTEM$STREAM_HAS_DATA('STREAM_CLAIMS_CHANGES')        ║
    ║  ├─ Action: MERGE INTO DOMAIN.CLAIMS_ENRICHED                         ║
    ║  └─ Enriches with: Policy, Customer, Adjuster, Claim Type data        ║
    ╚═══════════════════════════════════════════════════════════════════════╝
                                    │
                                    ▼
    ╔═══════════════════════════════════════════════════════════════════════╗
    ║  TASK: DOMAIN.TASK_LOAD_PRODUCT_CURRENT                [CHILD TASK]   ║
    ║  ├─ Predecessor: TASK_ENRICH_CLAIMS                                   ║
    ║  ├─ Action: MERGE INTO PRODUCT.CLAIMS_CURRENT_STATE                   ║
    ║  └─ Creates consumer-ready current state view                         ║
    ╚═══════════════════════════════════════════════════════════════════════╝
                                    │
                                    ▼
    ╔═══════════════════════════════════════════════════════════════════════╗
    ║  TASK: DOMAIN.TASK_AGGREGATE_ANALYTICS                 [CHILD TASK]   ║
    ║  ├─ Predecessor: TASK_LOAD_PRODUCT_CURRENT                            ║
    ║  ├─ Action: TRUNCATE + INSERT INTO PRODUCT.CLAIMS_ANALYTICS           ║
    ║  └─ Pre-aggregated metrics by status, category, segment, region       ║
    ╚═══════════════════════════════════════════════════════════════════════╝
""")

        # =====================================================================
        # SECTION 3: Test Results - Data in Each Layer
        # =====================================================================
        print("\n" + "=" * 80)
        print("TEST RESULTS - DATA IN EACH LAYER")
        print("=" * 80)

        # Stage layer
        cursor.execute("SELECT COUNT(*) FROM STAGE.CLAIMS")
        stage_count = cursor.fetchone()[0]

        # Domain layer
        cursor.execute("SELECT COUNT(*) FROM DOMAIN.CLAIMS")
        domain_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM DOMAIN.CLAIMS_ENRICHED")
        enriched_count = cursor.fetchone()[0]

        # Product layer
        cursor.execute("SELECT COUNT(*) FROM PRODUCT.CLAIMS_CURRENT_STATE")
        product_current_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM PRODUCT.CLAIMS_ANALYTICS")
        product_analytics_count = cursor.fetchone()[0]

        # Streams
        cursor.execute("SELECT SYSTEM$STREAM_HAS_DATA('DOMAIN.STREAM_CLAIMS_CHANGES')")
        stream_has_data = cursor.fetchone()[0]

        print(f"""
┌─────────────────────────────────────────────────────────────────────────────┐
│  LAYER                          TABLE                          ROW COUNT   │
├─────────────────────────────────────────────────────────────────────────────┤
│  STAGE                          CLAIMS                         {stage_count:>10}   │
│  DOMAIN                         CLAIMS (SCD Type 2)            {domain_count:>10}   │
│  DOMAIN                         CLAIMS_ENRICHED                {enriched_count:>10}   │
│  PRODUCT                        CLAIMS_CURRENT_STATE           {product_current_count:>10}   │
│  PRODUCT                        CLAIMS_ANALYTICS               {product_analytics_count:>10}   │
└─────────────────────────────────────────────────────────────────────────────┘

  Stream Status: DOMAIN.STREAM_CLAIMS_CHANGES has data = {stream_has_data}
""")

        # Check if we need to run the stored procedure first
        if domain_count == 0:
            print("  Note: DOMAIN.CLAIMS is empty. Run SP_PROCESS_CLAIMS to load data.")
        elif enriched_count == 0:
            print("  Note: DOMAIN.CLAIMS_ENRICHED is empty. Resume tasks to process data.")

        # Show task states
        print("\n" + "=" * 80)
        print("TASK STATES")
        print("=" * 80)
        cursor.execute("SHOW TASKS IN SCHEMA DOMAIN")
        tasks = cursor.fetchall()
        print(f"\n{'Task Name':<35} {'State':<12} {'Schedule/Predecessor':<25}")
        print("-" * 75)
        for task in tasks:
            name = task[0]
            state = task[10]
            schedule = task[4] if task[4] else f"AFTER {task[9]}" if task[9] else "N/A"
            print(f"{name:<35} {state:<12} {schedule:<25}")

        print("\n" + "=" * 80)
        print("NEXT STEPS TO RUN PIPELINE")
        print("=" * 80)
        print("""
To start the automated pipeline:

1. Resume tasks (child tasks first, then root):
   ALTER TASK DOMAIN.TASK_AGGREGATE_ANALYTICS RESUME;
   ALTER TASK DOMAIN.TASK_LOAD_PRODUCT_CURRENT RESUME;
   ALTER TASK DOMAIN.TASK_ENRICH_CLAIMS RESUME;

2. The pipeline will automatically run every 5 minutes when:
   - Stream DOMAIN.STREAM_CLAIMS_CHANGES has new data
   - Tasks trigger in order: ENRICH → LOAD_PRODUCT → AGGREGATE

3. To manually trigger (for testing):
   EXECUTE TASK DOMAIN.TASK_ENRICH_CLAIMS;

4. To check task history:
   SELECT * FROM TABLE(INFORMATION_SCHEMA.TASK_HISTORY())
   WHERE DATABASE_NAME = 'DE_AGENT_DEMO'
   ORDER BY SCHEDULED_TIME DESC LIMIT 10;
""")

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
