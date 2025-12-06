"""
Snowflake Client - Wrapper for Snowflake connection and operations.

Provides a clean interface for executing queries and retrieving DDL.
"""

import json
import os
from pathlib import Path
from typing import Any, Optional
from contextlib import contextmanager

import snowflake.connector
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import serialization


class SnowflakeClient:
    """
    Snowflake database client with context manager support.

    Usage:
        with SnowflakeClient() as client:
            results = client.execute_query("SELECT * FROM my_table")
    """

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize client with configuration.

        Args:
            config_path: Path to snowflake_config.json.
                        Defaults to config/snowflake_config.json
        """
        self.config = self._load_config(config_path)
        self.connection = None
        self.cursor = None

    def _load_config(self, config_path: Optional[str] = None) -> dict:
        """Load Snowflake configuration from JSON file."""
        if config_path is None:
            # Find project root by looking for config directory
            current = Path(__file__).resolve()
            for parent in [current] + list(current.parents):
                config_file = parent / "config" / "snowflake_config.json"
                if config_file.exists():
                    config_path = str(config_file)
                    break
            else:
                raise FileNotFoundError(
                    "Could not find config/snowflake_config.json"
                )

        with open(config_path, 'r') as f:
            return json.load(f)

    def _load_private_key(self) -> bytes:
        """Load and decode the private key for authentication."""
        key_path = os.path.expanduser(self.config["private_key_path"])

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

    def connect(self) -> "SnowflakeClient":
        """
        Establish connection to Snowflake.

        Returns:
            self for method chaining
        """
        private_key_bytes = self._load_private_key()

        self.connection = snowflake.connector.connect(
            account=self.config["account"],
            user=self.config["user"],
            private_key=private_key_bytes,
            role=self.config.get("role", "ACCOUNTADMIN"),
            warehouse=self.config.get("warehouse", "COMPUTE_WH"),
            database=self.config.get("database"),
            schema=self.config.get("schema")
        )
        self.cursor = self.connection.cursor()
        return self

    def close(self) -> None:
        """Close the connection and cursor."""
        if self.cursor:
            self.cursor.close()
            self.cursor = None
        if self.connection:
            self.connection.close()
            self.connection = None

    def __enter__(self) -> "SnowflakeClient":
        """Context manager entry."""
        return self.connect()

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit."""
        self.close()

    def execute_query(
        self,
        sql: str,
        params: Optional[tuple] = None
    ) -> list[dict[str, Any]]:
        """
        Execute a SQL query and return results as list of dicts.

        Args:
            sql: SQL query to execute
            params: Optional query parameters

        Returns:
            List of dictionaries with column names as keys
        """
        if not self.cursor:
            raise RuntimeError("Not connected. Use 'with' statement or call connect()")

        if params:
            self.cursor.execute(sql, params)
        else:
            self.cursor.execute(sql)

        # Get column names
        columns = [desc[0] for desc in self.cursor.description] if self.cursor.description else []

        # Fetch all results
        rows = self.cursor.fetchall()

        # Convert to list of dicts
        return [dict(zip(columns, row)) for row in rows]

    def execute_ddl(self, sql: str) -> bool:
        """
        Execute a DDL statement (CREATE, ALTER, DROP, etc.)

        Args:
            sql: DDL statement to execute

        Returns:
            True if successful
        """
        if not self.cursor:
            raise RuntimeError("Not connected. Use 'with' statement or call connect()")

        self.cursor.execute(sql)
        return True

    def fetch_ddl(
        self,
        object_type: str,
        object_name: str,
        schema: Optional[str] = None,
        database: Optional[str] = None
    ) -> str:
        """
        Get DDL for a Snowflake object using GET_DDL().

        Args:
            object_type: Type of object (TABLE, VIEW, PROCEDURE, TASK, STREAM, etc.)
            object_name: Name of the object
            schema: Optional schema name (uses current if not specified)
            database: Optional database name (uses current if not specified)

        Returns:
            DDL string for the object
        """
        # Build fully qualified name
        parts = []
        if database:
            parts.append(database)
        if schema:
            parts.append(schema)
        parts.append(object_name)
        qualified_name = ".".join(parts)

        sql = f"SELECT GET_DDL('{object_type}', '{qualified_name}')"

        try:
            result = self.execute_query(sql)
            if result and len(result) > 0:
                # GET_DDL returns a single column with the DDL
                return list(result[0].values())[0]
            return ""
        except Exception as e:
            # Some objects may not support GET_DDL
            return f"-- Error getting DDL: {str(e)}"

    def use_schema(self, schema: str, database: Optional[str] = None) -> None:
        """
        Switch to a different schema/database context.

        Args:
            schema: Schema name to use
            database: Optional database name
        """
        if database:
            self.execute_ddl(f"USE DATABASE {database}")
        self.execute_ddl(f"USE SCHEMA {schema}")

    def get_current_context(self) -> dict[str, str]:
        """Get current database, schema, warehouse context."""
        result = self.execute_query("""
            SELECT
                CURRENT_DATABASE() as database,
                CURRENT_SCHEMA() as schema,
                CURRENT_WAREHOUSE() as warehouse,
                CURRENT_ROLE() as role
        """)
        return result[0] if result else {}
