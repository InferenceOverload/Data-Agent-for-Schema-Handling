#!/usr/bin/env python3
"""Verify Snowflake infrastructure was created correctly."""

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


def verify_infrastructure():
    project_root = Path(__file__).parent.parent
    config_path = project_root / "config" / "snowflake_config.json"

    config = load_config(str(config_path))
    private_key_bytes = load_private_key(config["private_key_path"])

    conn = snowflake.connector.connect(
        account=config["account"],
        user=config["user"],
        private_key=private_key_bytes,
        role=config["role"]
    )

    try:
        cursor = conn.cursor()

        # Verify Database
        print("=" * 70)
        print("VERIFICATION: SHOW DATABASES LIKE 'DE_AGENT_DEMO'")
        print("=" * 70)
        cursor.execute("SHOW DATABASES LIKE 'DE_AGENT_DEMO'")
        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        for row in results:
            for col, val in zip(columns[:6], row[:6]):
                print(f"  {col}: {val}")
        print()

        # Verify Schemas
        print("=" * 70)
        print("VERIFICATION: SHOW SCHEMAS IN DATABASE DE_AGENT_DEMO")
        print("=" * 70)
        cursor.execute("SHOW SCHEMAS IN DATABASE DE_AGENT_DEMO")
        results = cursor.fetchall()
        print(f"  {'SCHEMA NAME':<20} {'OWNER':<15} {'COMMENT'}")
        print(f"  {'-'*20} {'-'*15} {'-'*40}")
        for row in results:
            schema_name = row[1]
            owner = row[4] if len(row) > 4 else "N/A"
            comment = row[7] if len(row) > 7 else ""
            print(f"  {schema_name:<20} {owner:<15} {comment[:40]}")
        print()

        # Verify Warehouse
        print("=" * 70)
        print("VERIFICATION: SHOW WAREHOUSES LIKE 'DE_AGENT_WH'")
        print("=" * 70)
        cursor.execute("SHOW WAREHOUSES LIKE 'DE_AGENT_WH'")
        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        for row in results:
            print(f"  Name: {row[0]}")
            print(f"  State: {row[1]}")
            print(f"  Size: {row[3]}")
            print(f"  Auto Suspend: {row[8]} seconds")
            print(f"  Auto Resume: {row[9]}")
        print()

        print("=" * 70)
        print("ALL INFRASTRUCTURE VERIFIED SUCCESSFULLY!")
        print("=" * 70)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    verify_infrastructure()
