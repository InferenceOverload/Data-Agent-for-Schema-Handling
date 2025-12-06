#!/usr/bin/env python3
"""Test different task syntaxes."""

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

        # Test 1: Minimal child task (no COMMENT)
        print("Test 1: Minimal child task without COMMENT...")
        sql1 = "CREATE OR REPLACE TASK DOMAIN.TASK_LOAD_PRODUCT_CURRENT WAREHOUSE = DE_AGENT_WH AFTER DOMAIN.TASK_ENRICH_CLAIMS AS SELECT 1"
        cursor.execute(sql1)
        print("  ✓ Success")

        # Test 2: Child task with COMMENT before AFTER
        print("\nTest 2: Child task with COMMENT before AFTER...")
        sql2 = "CREATE OR REPLACE TASK DOMAIN.TASK_LOAD_PRODUCT_CURRENT WAREHOUSE = DE_AGENT_WH COMMENT = 'Test' AFTER DOMAIN.TASK_ENRICH_CLAIMS AS SELECT 1"
        try:
            cursor.execute(sql2)
            print("  ✓ Success")
        except Exception as e:
            print(f"  ✗ Failed: {e}")

        # Test 3: Child task with COMMENT after AFTER
        print("\nTest 3: Child task with COMMENT after AFTER...")
        sql3 = "CREATE OR REPLACE TASK DOMAIN.TASK_LOAD_PRODUCT_CURRENT WAREHOUSE = DE_AGENT_WH AFTER DOMAIN.TASK_ENRICH_CLAIMS COMMENT = 'Test' AS SELECT 1"
        try:
            cursor.execute(sql3)
            print("  ✓ Success")
        except Exception as e:
            print(f"  ✗ Failed: {e}")

        # Test 4: Child task with multi-line, COMMENT after AFTER (to match our pattern)
        print("\nTest 4: Multi-line with COMMENT after AFTER...")
        sql4 = """CREATE OR REPLACE TASK DOMAIN.TASK_LOAD_PRODUCT_CURRENT
    WAREHOUSE = DE_AGENT_WH
    AFTER DOMAIN.TASK_ENRICH_CLAIMS
    COMMENT = 'Loads enriched claims into PRODUCT'
AS
SELECT 1"""
        try:
            cursor.execute(sql4)
            print("  ✓ Success")
        except Exception as e:
            print(f"  ✗ Failed: {e}")

        # Test 5: Multi-line, COMMENT before AFTER
        print("\nTest 5: Multi-line with COMMENT before AFTER...")
        sql5 = """CREATE OR REPLACE TASK DOMAIN.TASK_LOAD_PRODUCT_CURRENT
    WAREHOUSE = DE_AGENT_WH
    COMMENT = 'Loads enriched claims into PRODUCT'
    AFTER DOMAIN.TASK_ENRICH_CLAIMS
AS
SELECT 1"""
        try:
            cursor.execute(sql5)
            print("  ✓ Success")
        except Exception as e:
            print(f"  ✗ Failed: {e}")

        print("\n" + "=" * 60)
        print("Syntax tests complete")
        print("=" * 60)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
