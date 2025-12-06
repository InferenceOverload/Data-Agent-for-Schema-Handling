#!/usr/bin/env python3
"""Test the SP_PROCESS_CLAIMS stored procedure with a fresh start."""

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


def test_procedure():
    project_root = Path(__file__).parent.parent
    config_path = project_root / "config" / "snowflake_config.json"

    config = load_config(str(config_path))
    private_key_bytes = load_private_key(config["private_key_path"])

    conn = snowflake.connector.connect(
        account=config["account"],
        user=config["user"],
        private_key=private_key_bytes,
        role=config["role"],
        warehouse=config["warehouse"],
        database=config["database"]
    )

    try:
        cursor = conn.cursor()

        print("=" * 70)
        print("TESTING SP_PROCESS_CLAIMS - FRESH RUN")
        print("=" * 70)

        # Clear existing data for fresh test
        print("\n[SETUP] Clearing existing domain data...")
        cursor.execute("TRUNCATE TABLE DOMAIN.CLAIMS")
        cursor.execute("TRUNCATE TABLE DOMAIN.PROCESSING_LOG")
        cursor.execute("TRUNCATE TABLE DOMAIN.ERROR_LOG")
        cursor.execute("TRUNCATE TABLE DOMAIN.BATCH_CONTROL")
        print("  Done.")

        # Call procedure
        print("\n[TEST] Calling SP_PROCESS_CLAIMS('ALL')")
        print("-" * 70)

        cursor.execute("CALL DOMAIN.SP_PROCESS_CLAIMS('ALL')")
        result = cursor.fetchone()[0]
        result_dict = json.loads(result)

        print("\nProcedure Result:")
        for key, value in result_dict.items():
            print(f"  {key}: {value}")

        # Verification
        print("\n" + "=" * 70)
        print("VERIFICATION: ROW COUNTS")
        print("=" * 70)

        cursor.execute("SELECT COUNT(*) FROM DOMAIN.CLAIMS")
        print(f"\nDOMAIN.CLAIMS total rows: {cursor.fetchone()[0]}")

        cursor.execute("SELECT COUNT(*) FROM DOMAIN.CLAIMS WHERE is_current = TRUE")
        print(f"DOMAIN.CLAIMS current rows: {cursor.fetchone()[0]}")

        # Processing log
        print("\n" + "=" * 70)
        print("PROCESSING LOG")
        print("=" * 70)

        cursor.execute("""
            SELECT batch_id, execution_status, records_processed, records_inserted,
                   records_updated, records_skipped, records_errored, duration_seconds
            FROM DOMAIN.PROCESSING_LOG
            ORDER BY start_timestamp DESC
            LIMIT 1
        """)
        log = cursor.fetchone()
        print(f"\nBatch ID: {log[0]}")
        print(f"Status: {log[1]}")
        print(f"Records Processed: {log[2]}")
        print(f"Inserted: {log[3]}")
        print(f"Updated: {log[4]}")
        print(f"Skipped: {log[5]}")
        print(f"Errored: {log[6]}")
        print(f"Duration: {log[7]} seconds")

        # Sample claims
        print("\n" + "=" * 70)
        print("SAMPLE PROCESSED CLAIMS")
        print("=" * 70)

        cursor.execute("""
            SELECT claim_id, claim_number, normalized_status, normalized_type,
                   complexity_score, data_quality_score, scd_version
            FROM DOMAIN.CLAIMS
            WHERE is_current = TRUE
            ORDER BY claim_id
            LIMIT 5
        """)

        print(f"\n{'ID':<6} {'CLAIM_NUMBER':<15} {'STATUS':<12} {'TYPE':<10} {'CMPLX':<6} {'DQ':<4} {'VER':<4}")
        print("-" * 70)
        for row in cursor.fetchall():
            print(f"{row[0]:<6} {row[1]:<15} {row[2]:<12} {row[3]:<10} {row[4]:<6} {row[5]:<4} {row[6]:<4}")

        # Status distribution
        print("\n" + "=" * 70)
        print("STATUS DISTRIBUTION")
        print("=" * 70)

        cursor.execute("""
            SELECT normalized_status, COUNT(*) as cnt
            FROM DOMAIN.CLAIMS
            WHERE is_current = TRUE
            GROUP BY normalized_status
            ORDER BY cnt DESC
        """)

        print(f"\n{'STATUS':<20} {'COUNT':>10}")
        print("-" * 35)
        for row in cursor.fetchall():
            print(f"{row[0]:<20} {row[1]:>10}")

        print("\n" + "=" * 70)
        print("TEST COMPLETED SUCCESSFULLY!")
        print("=" * 70)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    test_procedure()
