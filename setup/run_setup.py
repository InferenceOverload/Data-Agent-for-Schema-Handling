#!/usr/bin/env python3
"""
Setup runner for Snowflake infrastructure.
Executes SQL files in order to create the DE_AGENT_DEMO environment.
"""

import json
import os
import re
import sys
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
    key_path = os.path.expanduser(key_path)

    with open(key_path, "rb") as key_file:
        private_key = serialization.load_pem_private_key(
            key_file.read(),
            password=None,
            backend=default_backend()
        )

    private_key_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )

    return private_key_bytes


def parse_sql_file(file_path: str) -> list[str]:
    """
    Parse SQL file and split into individual statements.
    Handles comments and multi-line statements.
    """
    with open(file_path, "r") as f:
        content = f.read()

    # Remove single-line comments (-- ...)
    content = re.sub(r'--.*$', '', content, flags=re.MULTILINE)

    # Split by semicolon and filter empty statements
    statements = []
    for stmt in content.split(';'):
        stmt = stmt.strip()
        if stmt:
            statements.append(stmt)

    return statements


def execute_sql_file(cursor, file_path: str) -> None:
    """Execute all statements in a SQL file."""
    print(f"\n{'=' * 60}")
    print(f"Executing: {Path(file_path).name}")
    print('=' * 60)

    statements = parse_sql_file(file_path)

    for i, stmt in enumerate(statements, 1):
        # Get first line for display (truncated)
        first_line = stmt.split('\n')[0][:50]
        if len(stmt.split('\n')[0]) > 50:
            first_line += "..."

        print(f"\n[{i}/{len(statements)}] {first_line}")

        try:
            cursor.execute(stmt)

            # Fetch and display results if any
            if cursor.description:
                results = cursor.fetchall()
                if results:
                    for row in results:
                        print(f"    → {row}")

            print("    ✓ Success")

        except snowflake.connector.errors.ProgrammingError as e:
            print(f"    ✗ Error: {e.msg}")
            raise


def run_setup():
    """Main setup runner."""
    # Get paths
    setup_dir = Path(__file__).parent
    project_root = setup_dir.parent
    config_path = project_root / "config" / "snowflake_config.json"

    print("=" * 60)
    print("DE_AGENT_DEMO Infrastructure Setup")
    print("=" * 60)

    # Load config
    print(f"\nLoading config from: {config_path}")
    config = load_config(str(config_path))

    # Load private key
    print(f"Loading private key from: {config['private_key_path']}")
    private_key_bytes = load_private_key(config["private_key_path"])

    # Connect to Snowflake (without database/schema for setup)
    print(f"\nConnecting to Snowflake...")
    print(f"  Account: {config['account']}")
    print(f"  User: {config['user']}")
    print(f"  Role: {config['role']}")

    conn = snowflake.connector.connect(
        account=config["account"],
        user=config["user"],
        private_key=private_key_bytes,
        role=config["role"],
        warehouse=config.get("warehouse")
    )

    try:
        cursor = conn.cursor()

        # Find and execute SQL files in order
        sql_files = sorted(setup_dir.glob("*.sql"))

        if not sql_files:
            print("\nNo SQL files found in setup directory!")
            return

        print(f"\nFound {len(sql_files)} SQL file(s) to execute:")
        for f in sql_files:
            print(f"  - {f.name}")

        # Execute each SQL file
        for sql_file in sql_files:
            execute_sql_file(cursor, str(sql_file))

        print("\n" + "=" * 60)
        print("SETUP COMPLETED SUCCESSFULLY!")
        print("=" * 60)

    except Exception as e:
        print(f"\n{'=' * 60}")
        print(f"SETUP FAILED: {e}")
        print("=" * 60)
        sys.exit(1)

    finally:
        cursor.close()
        conn.close()
        print("\nConnection closed.")


if __name__ == "__main__":
    run_setup()
