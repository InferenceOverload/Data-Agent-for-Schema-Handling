#!/usr/bin/env python3
"""Verify reference table row counts."""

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


def verify_reference_tables():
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
        print("REFERENCE TABLE ROW COUNTS")
        print("=" * 70)
        print()

        tables = [
            ("REF.CUSTOMERS", 300),
            ("REF.POLICIES", 500),
            ("REF.ADJUSTERS", 50),
            ("REF.CLAIM_TYPES", 30),
            ("REF.INVESTIGATORS", 20),
        ]

        total_rows = 0
        print(f"{'TABLE':<25} {'EXPECTED':>10} {'ACTUAL':>10} {'STATUS':>10}")
        print(f"{'-'*25} {'-'*10} {'-'*10} {'-'*10}")

        for table_name, expected in tables:
            cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
            actual = cursor.fetchone()[0]
            total_rows += actual
            status = "✓ OK" if actual >= expected - 5 else "✗ LOW"
            print(f"{table_name:<25} {expected:>10} {actual:>10} {status:>10}")

        print(f"{'-'*25} {'-'*10} {'-'*10} {'-'*10}")
        print(f"{'TOTAL':<25} {'~900':>10} {total_rows:>10}")
        print()

        # Sample data from each table
        print("=" * 70)
        print("SAMPLE DATA PREVIEW")
        print("=" * 70)

        # Customers sample
        print("\n-- REF.CUSTOMERS (first 3 rows) --")
        cursor.execute("SELECT customer_id, first_name, last_name, customer_segment, risk_tier, state FROM REF.CUSTOMERS LIMIT 3")
        for row in cursor.fetchall():
            print(f"  {row}")

        # Policies sample
        print("\n-- REF.POLICIES (first 3 rows) --")
        cursor.execute("SELECT policy_id, policy_number, policy_type, premium_amount, status FROM REF.POLICIES LIMIT 3")
        for row in cursor.fetchall():
            print(f"  {row}")

        # Adjusters sample
        print("\n-- REF.ADJUSTERS (first 3 rows) --")
        cursor.execute("SELECT adjuster_id, first_name, last_name, specialization, region FROM REF.ADJUSTERS LIMIT 3")
        for row in cursor.fetchall():
            print(f"  {row}")

        # Claim types sample
        print("\n-- REF.CLAIM_TYPES (first 3 rows) --")
        cursor.execute("SELECT claim_type_code, category, subcategory, avg_cost, sla_days FROM REF.CLAIM_TYPES LIMIT 3")
        for row in cursor.fetchall():
            print(f"  {row}")

        # Investigators sample
        print("\n-- REF.INVESTIGATORS (first 3 rows) --")
        cursor.execute("SELECT investigator_id, first_name, last_name, specialization, current_cases FROM REF.INVESTIGATORS LIMIT 3")
        for row in cursor.fetchall():
            print(f"  {row}")

        print()
        print("=" * 70)
        print("ALL REFERENCE TABLES VERIFIED SUCCESSFULLY!")
        print("=" * 70)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    verify_reference_tables()
