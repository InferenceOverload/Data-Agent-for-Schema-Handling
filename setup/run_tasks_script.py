#!/usr/bin/env python3
"""Run SQL tasks script that may contain complex SQL blocks."""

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


def parse_task_sql(file_path: str) -> list[str]:
    """Parse SQL file handling CREATE TASK with complex AS blocks."""
    with open(file_path, "r") as f:
        content = f.read()

    statements = []
    current_stmt = ""
    i = 0
    in_task_body = False
    paren_depth = 0
    in_begin_block = False

    while i < len(content):
        char = content[i]

        # Track parentheses for nested statements
        if char == '(':
            paren_depth += 1
        elif char == ')':
            paren_depth -= 1

        # Check for BEGIN block (for TASK 3 with procedural SQL)
        if content[i:i+5].upper() == 'BEGIN' and not in_begin_block:
            # Check if it's a standalone BEGIN (not part of a word)
            if i == 0 or not content[i-1].isalnum():
                in_begin_block = True

        # Check for END; that closes BEGIN block
        if in_begin_block and content[i:i+4].upper() == 'END;':
            current_stmt += 'END;'
            i += 4
            in_begin_block = False
            continue

        # Check for CREATE TASK
        if content[i:i+11].upper() == 'CREATE TASK' or content[i:i+19].upper() == 'CREATE OR REPLACE T':
            in_task_body = True

        # Handle semicolon (statement terminator)
        if char == ';' and paren_depth == 0 and not in_begin_block:
            current_stmt += ';'

            # Check if this is the end of a task (after MERGE or a standalone statement)
            if in_task_body and 'MERGE INTO' in current_stmt.upper():
                # This is a task - the semicolon ends the MERGE which ends the task
                in_task_body = False

            # Clean up the statement
            stmt = current_stmt.strip()
            # Remove single-line comments
            stmt = re.sub(r'^--.*$', '', stmt, flags=re.MULTILINE).strip()
            if stmt and stmt != ';':
                statements.append(stmt)
            current_stmt = ""
            i += 1
            continue

        current_stmt += char
        i += 1

    # Handle any remaining content
    if current_stmt.strip() and current_stmt.strip() != ';':
        stmt = re.sub(r'^--.*$', '', current_stmt.strip(), flags=re.MULTILINE).strip()
        if stmt:
            statements.append(stmt)

    return statements


def run_tasks_script():
    setup_dir = Path(__file__).parent
    project_root = setup_dir.parent
    config_path = project_root / "config" / "snowflake_config.json"
    sql_file = setup_dir / "10_create_tasks.sql"

    print("=" * 60)
    print("Creating tasks and task chain")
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

        statements = parse_task_sql(str(sql_file))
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
                    if results and len(results) <= 5:
                        for row in results:
                            # Truncate long output
                            row_str = str(row)[:100]
                            print(f"    → {row_str}")
                    elif results:
                        print(f"    → ({len(results)} rows returned)")
                print("    ✓ Success")
            except snowflake.connector.errors.ProgrammingError as e:
                print(f"    ✗ Error: {e.msg[:200]}")
                if "already exists" not in e.msg.lower():
                    raise

        print("\n" + "=" * 60)
        print("TASKS CREATED SUCCESSFULLY!")
        print("=" * 60)

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_tasks_script()
