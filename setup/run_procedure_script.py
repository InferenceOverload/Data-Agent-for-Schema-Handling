#!/usr/bin/env python3
"""Run SQL procedure script that contains $$ delimiters."""

import json
import os
import re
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


def parse_sql_with_procedures(file_path: str) -> list[str]:
    """Parse SQL file handling $$ delimited procedure bodies."""
    with open(file_path, "r") as f:
        content = f.read()

    statements = []
    # Track if we're inside a $$ block
    in_procedure = False
    current_stmt = ""
    i = 0

    while i < len(content):
        # Check for $$ delimiter
        if content[i:i+2] == '$$':
            current_stmt += '$$'
            i += 2
            in_procedure = not in_procedure
            continue

        # Check for semicolon (statement terminator)
        if content[i] == ';' and not in_procedure:
            current_stmt += ';'
            # Clean up the statement
            stmt = current_stmt.strip()
            # Remove single-line comments but preserve procedure body
            if not in_procedure:
                stmt = re.sub(r'^--.*$', '', stmt, flags=re.MULTILINE).strip()
            if stmt and stmt != ';':
                statements.append(stmt)
            current_stmt = ""
            i += 1
            continue

        current_stmt += content[i]
        i += 1

    # Handle any remaining content
    if current_stmt.strip():
        stmt = current_stmt.strip()
        if stmt and stmt != ';':
            statements.append(stmt)

    return statements


def run_procedure_script():
    setup_dir = Path(__file__).parent
    project_root = setup_dir.parent
    config_path = project_root / "config" / "snowflake_config.json"
    sql_file = setup_dir / "07_create_procedures.sql"

    print("=" * 60)
    print("Creating stored procedure")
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

        statements = parse_sql_with_procedures(str(sql_file))
        print(f"\nFound {len(statements)} statements to execute\n")

        for i, stmt in enumerate(statements, 1):
            # Get first line for display
            first_line = stmt.split('\n')[0][:60]
            if len(stmt.split('\n')[0]) > 60:
                first_line += "..."

            print(f"[{i}/{len(statements)}] {first_line}")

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

        print("\n" + "=" * 60)
        print("PROCEDURE CREATED SUCCESSFULLY!")
        print("=" * 60)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_procedure_script()
