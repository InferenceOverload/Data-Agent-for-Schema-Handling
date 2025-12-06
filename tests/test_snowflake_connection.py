#!/usr/bin/env python3
"""Test script to verify Snowflake connection using key-pair authentication."""

import json
import os
from pathlib import Path

from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization
import snowflake.connector


def load_config(config_path: str) -> dict:
    """Load Snowflake configuration from JSON file."""
    with open(config_path, "r") as f:
        return json.load(f)


def load_private_key(key_path: str) -> bytes:
    """Load and decode the private key from file."""
    # Expand ~ to home directory
    key_path = os.path.expanduser(key_path)

    with open(key_path, "rb") as key_file:
        private_key = serialization.load_pem_private_key(
            key_file.read(),
            password=None,
            backend=default_backend()
        )

    # Convert to bytes format that Snowflake expects
    private_key_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )

    return private_key_bytes


def test_snowflake_connection():
    """Test connection to Snowflake and run a simple query."""
    # Get the project root directory (parent of tests/)
    project_root = Path(__file__).parent.parent
    config_path = project_root / "config" / "snowflake_config.json"

    print(f"Loading config from: {config_path}")
    config = load_config(str(config_path))

    print(f"Loading private key from: {config['private_key_path']}")
    private_key_bytes = load_private_key(config["private_key_path"])

    print(f"\nConnecting to Snowflake...")
    print(f"  Account: {config['account']}")
    print(f"  User: {config['user']}")
    print(f"  Role: {config['role']}")
    print(f"  Warehouse: {config['warehouse']}")
    print(f"  Database: {config['database']}")
    print(f"  Schema: {config['schema']}")

    # Connect to Snowflake
    conn = snowflake.connector.connect(
        account=config["account"],
        user=config["user"],
        private_key=private_key_bytes,
        role=config["role"],
        warehouse=config["warehouse"],
        database=config["database"],
        schema=config["schema"]
    )

    try:
        cursor = conn.cursor()

        # Run test query
        query = "SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE()"
        print(f"\nExecuting query: {query}")

        cursor.execute(query)
        result = cursor.fetchone()

        print("\n" + "=" * 50)
        print("SUCCESS! Connected to Snowflake!")
        print("=" * 50)
        print(f"  Current User:      {result[0]}")
        print(f"  Current Role:      {result[1]}")
        print(f"  Current Warehouse: {result[2]}")
        print("=" * 50)

    finally:
        cursor.close()
        conn.close()
        print("\nConnection closed.")


if __name__ == "__main__":
    test_snowflake_connection()
