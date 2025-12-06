#!/usr/bin/env python3
"""Show TASK_ENRICH_CLAIMS definition (first 50 lines)."""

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

        # Get task definition using GET_DDL
        print("=" * 80)
        print("TASK DEFINITION: DOMAIN.TASK_ENRICH_CLAIMS (First 50 lines)")
        print("=" * 80)

        cursor.execute("SELECT GET_DDL('TASK', 'DOMAIN.TASK_ENRICH_CLAIMS')")
        result = cursor.fetchone()
        ddl = result[0]

        lines = ddl.split('\n')
        for i, line in enumerate(lines[:50], 1):
            print(f"{i:3d}| {line}")

        if len(lines) > 50:
            print(f"\n... ({len(lines) - 50} more lines)")
            print(f"\nTotal lines: {len(lines)}")

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
