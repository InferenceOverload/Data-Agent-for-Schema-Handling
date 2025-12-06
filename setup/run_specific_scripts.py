#!/usr/bin/env python3
"""Run specific SQL scripts."""

import json
import os
import re
import sys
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


def parse_sql_file(file_path: str) -> list[str]:
    with open(file_path, "r") as f:
        content = f.read()
    content = re.sub(r'--.*$', '', content, flags=re.MULTILINE)
    statements = []
    for stmt in content.split(';'):
        stmt = stmt.strip()
        if stmt:
            statements.append(stmt)
    return statements


def execute_sql_file(cursor, file_path: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"Executing: {Path(file_path).name}")
    print('=' * 60)

    statements = parse_sql_file(file_path)

    for i, stmt in enumerate(statements, 1):
        first_line = stmt.split('\n')[0][:50]
        if len(stmt.split('\n')[0]) > 50:
            first_line += "..."

        print(f"\n[{i}/{len(statements)}] {first_line}")

        try:
            cursor.execute(stmt)
            if cursor.description:
                results = cursor.fetchall()
                if results:
                    for row in results:
                        print(f"    → {row}")
            print("    ✓ Success")
        except snowflake.connector.errors.ProgrammingError as e:
            print(f"    ✗ Error: {e.msg}")
            raise


def run_scripts(script_names: list[str]):
    setup_dir = Path(__file__).parent
    project_root = setup_dir.parent
    config_path = project_root / "config" / "snowflake_config.json"

    print("=" * 60)
    print("Running specific SQL scripts")
    print("=" * 60)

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

        for script_name in script_names:
            sql_file = setup_dir / script_name
            if sql_file.exists():
                execute_sql_file(cursor, str(sql_file))
            else:
                print(f"Warning: {script_name} not found")

        print("\n" + "=" * 60)
        print("SCRIPTS COMPLETED SUCCESSFULLY!")
        print("=" * 60)

    except Exception as e:
        print(f"\n{'=' * 60}")
        print(f"FAILED: {e}")
        print("=" * 60)
        sys.exit(1)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    scripts = sys.argv[1:] if len(sys.argv) > 1 else [
        "03_create_stage_tables.sql",
        "04_create_domain_tables.sql",
        "05_create_product_tables.sql"
    ]
    run_scripts(scripts)
