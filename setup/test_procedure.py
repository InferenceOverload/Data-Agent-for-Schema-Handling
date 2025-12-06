#!/usr/bin/env python3
"""Test the SP_PROCESS_CLAIMS stored procedure."""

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
        print("TESTING SP_PROCESS_CLAIMS STORED PROCEDURE")
        print("=" * 70)

        # Test 1: Call with 'ALL' to process all claims
        print("\n[TEST 1] Calling SP_PROCESS_CLAIMS('ALL')")
        print("-" * 70)

        cursor.execute("CALL DOMAIN.SP_PROCESS_CLAIMS('ALL')")
        result = cursor.fetchone()[0]

        # Parse the JSON result
        result_dict = json.loads(result)

        print("\nProcedure Result:")
        for key, value in result_dict.items():
            print(f"  {key}: {value}")

        # Check row counts in DOMAIN.CLAIMS
        print("\n" + "=" * 70)
        print("VERIFICATION: ROW COUNTS")
        print("=" * 70)

        cursor.execute("SELECT COUNT(*) FROM DOMAIN.CLAIMS")
        total_rows = cursor.fetchone()[0]
        print(f"\nDOMAIN.CLAIMS total rows: {total_rows}")

        cursor.execute("SELECT COUNT(*) FROM DOMAIN.CLAIMS WHERE is_current = TRUE")
        current_rows = cursor.fetchone()[0]
        print(f"DOMAIN.CLAIMS current rows: {current_rows}")

        cursor.execute("SELECT COUNT(*) FROM DOMAIN.CLAIMS WHERE is_current = FALSE")
        historical_rows = cursor.fetchone()[0]
        print(f"DOMAIN.CLAIMS historical rows: {historical_rows}")

        # Check processing log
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

        # Sample of processed claims
        print("\n" + "=" * 70)
        print("SAMPLE PROCESSED CLAIMS (first 5)")
        print("=" * 70)

        cursor.execute("""
            SELECT claim_id, claim_number, normalized_status, normalized_type,
                   complexity_score, data_quality_score, scd_version, is_current
            FROM DOMAIN.CLAIMS
            WHERE is_current = TRUE
            ORDER BY claim_id
            LIMIT 5
        """)

        print(f"\n{'ID':<6} {'CLAIM_NUMBER':<15} {'STATUS':<12} {'TYPE':<10} {'CMPLX':<6} {'DQ':<4} {'VER':<4}")
        print("-" * 70)
        for row in cursor.fetchall():
            print(f"{row[0]:<6} {row[1]:<15} {row[2]:<12} {row[3]:<10} {row[4]:<6} {row[5]:<4} {row[6]:<4}")

        # Check error log
        print("\n" + "=" * 70)
        print("ERROR LOG SUMMARY")
        print("=" * 70)

        cursor.execute("""
            SELECT error_category, error_code, error_severity, COUNT(*) as cnt
            FROM DOMAIN.ERROR_LOG
            WHERE batch_id = 'ALL'
            GROUP BY error_category, error_code, error_severity
            ORDER BY cnt DESC
        """)

        results = cursor.fetchall()
        if results:
            print(f"\n{'CATEGORY':<15} {'CODE':<25} {'SEVERITY':<10} {'COUNT':<6}")
            print("-" * 60)
            for row in results:
                print(f"{row[0]:<15} {row[1]:<25} {row[2]:<10} {row[3]:<6}")
        else:
            print("\nNo errors logged.")

        print("\n" + "=" * 70)
        print("TEST COMPLETED SUCCESSFULLY!")
        print("=" * 70)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    test_procedure()
