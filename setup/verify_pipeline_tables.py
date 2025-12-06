#!/usr/bin/env python3
"""Verify pipeline table structures and row counts."""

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


def verify_tables():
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

        # =====================================================================
        # ROW COUNTS
        # =====================================================================
        print("=" * 70)
        print("PIPELINE TABLE ROW COUNTS")
        print("=" * 70)
        print()

        tables = [
            ("STAGE.CLAIMS", 500),
            ("DOMAIN.CLAIMS", 0),
            ("DOMAIN.CLAIMS_ENRICHED", 0),
            ("PRODUCT.CLAIMS_CURRENT_STATE", 0),
            ("PRODUCT.CLAIMS_ANALYTICS", 0),
            ("PRODUCT.CLAIMS_DAILY_SNAPSHOT", 0),
        ]

        print(f"{'TABLE':<35} {'EXPECTED':>10} {'ACTUAL':>10}")
        print(f"{'-'*35} {'-'*10} {'-'*10}")

        for table_name, expected in tables:
            cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
            actual = cursor.fetchone()[0]
            status = "✓" if actual == expected else ("(populated)" if actual > 0 else "(empty)")
            print(f"{table_name:<35} {expected:>10} {actual:>10} {status}")

        # =====================================================================
        # DESCRIBE STAGE.CLAIMS
        # =====================================================================
        print()
        print("=" * 70)
        print("DESCRIBE TABLE STAGE.CLAIMS")
        print("=" * 70)
        cursor.execute("DESCRIBE TABLE STAGE.CLAIMS")
        results = cursor.fetchall()

        print(f"\n{'#':<3} {'COLUMN NAME':<30} {'TYPE':<25} {'NULL':<6}")
        print(f"{'-'*3} {'-'*30} {'-'*25} {'-'*6}")
        for i, row in enumerate(results, 1):
            col_name = row[0]
            col_type = row[1]
            nullable = "Y" if row[3] == "Y" else "N"
            print(f"{i:<3} {col_name:<30} {col_type:<25} {nullable:<6}")

        print(f"\nTotal columns: {len(results)}")

        # =====================================================================
        # DESCRIBE DOMAIN.CLAIMS
        # =====================================================================
        print()
        print("=" * 70)
        print("DESCRIBE TABLE DOMAIN.CLAIMS")
        print("=" * 70)
        cursor.execute("DESCRIBE TABLE DOMAIN.CLAIMS")
        results = cursor.fetchall()

        print(f"\n{'#':<3} {'COLUMN NAME':<30} {'TYPE':<25} {'NULL':<6}")
        print(f"{'-'*3} {'-'*30} {'-'*25} {'-'*6}")
        for i, row in enumerate(results, 1):
            col_name = row[0]
            col_type = row[1]
            nullable = "Y" if row[3] == "Y" else "N"
            print(f"{i:<3} {col_name:<30} {col_type:<25} {nullable:<6}")

        print(f"\nTotal columns: {len(results)}")

        # =====================================================================
        # COLUMN COUNTS SUMMARY
        # =====================================================================
        print()
        print("=" * 70)
        print("COLUMN COUNT SUMMARY")
        print("=" * 70)

        table_specs = [
            ("STAGE.CLAIMS", 35),
            ("DOMAIN.CLAIMS", 45),
            ("DOMAIN.CLAIMS_ENRICHED", 60),
            ("PRODUCT.CLAIMS_CURRENT_STATE", 50),
            ("PRODUCT.CLAIMS_ANALYTICS", 29),
            ("PRODUCT.CLAIMS_DAILY_SNAPSHOT", 12),
        ]

        print(f"\n{'TABLE':<35} {'EXPECTED':>10} {'ACTUAL':>10} {'STATUS':>10}")
        print(f"{'-'*35} {'-'*10} {'-'*10} {'-'*10}")

        for table_name, expected in table_specs:
            cursor.execute(f"DESCRIBE TABLE {table_name}")
            actual = len(cursor.fetchall())
            status = "✓ OK" if actual == expected else f"({actual - expected:+d})"
            print(f"{table_name:<35} {expected:>10} {actual:>10} {status:>10}")

        print()
        print("=" * 70)
        print("VERIFICATION COMPLETE")
        print("=" * 70)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    verify_tables()
