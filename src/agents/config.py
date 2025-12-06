"""
Agent Configuration - Loads all configuration for the DE Agent.

Handles Snowflake config, AWS Bedrock config, and agent settings.
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv


@dataclass
class SnowflakeConfig:
    """Snowflake connection configuration."""
    account: str
    user: str
    private_key_path: str
    role: str = "ACCOUNTADMIN"
    warehouse: str = "COMPUTE_WH"
    database: str = "DE_AGENT_DEMO"
    schema: str = "STAGE"


@dataclass
class BedrockConfig:
    """AWS Bedrock configuration."""
    region: str = "us-east-1"
    profile: str = "default"
    model_id: str = "us.anthropic.claude-sonnet-4-20250514-v1:0"


@dataclass
class AgentSettings:
    """Agent behavior settings."""
    max_tokens: int = 4096
    temperature: float = 0.1
    debug: bool = False
    log_level: str = "INFO"
    mapping_docs_path: str = "docs/"


@dataclass
class AgentConfig:
    """
    Complete configuration for the DE Agent.

    Loads from config files and environment variables.
    """
    snowflake: SnowflakeConfig = field(default_factory=SnowflakeConfig)
    bedrock: BedrockConfig = field(default_factory=BedrockConfig)
    settings: AgentSettings = field(default_factory=AgentSettings)
    project_root: Path = field(default_factory=Path)

    @classmethod
    def load(cls, config_dir: Optional[str] = None) -> "AgentConfig":
        """
        Load configuration from files and environment.

        Args:
            config_dir: Path to config directory. Auto-detected if not specified.

        Returns:
            Fully populated AgentConfig instance
        """
        # Find project root
        if config_dir:
            project_root = Path(config_dir).parent
        else:
            current = Path(__file__).resolve()
            for parent in [current] + list(current.parents):
                if (parent / "config").exists():
                    project_root = parent
                    break
            else:
                project_root = Path.cwd()

        config_path = project_root / "config"

        # Load .env file if it exists
        env_file = project_root / ".env"
        if env_file.exists():
            load_dotenv(env_file)

        # Load Snowflake config from JSON
        snowflake_config = cls._load_snowflake_config(config_path)

        # Load Bedrock config from environment
        bedrock_config = cls._load_bedrock_config()

        # Load agent settings from environment
        agent_settings = cls._load_agent_settings()

        return cls(
            snowflake=snowflake_config,
            bedrock=bedrock_config,
            settings=agent_settings,
            project_root=project_root
        )

    @staticmethod
    def _load_snowflake_config(config_path: Path) -> SnowflakeConfig:
        """Load Snowflake configuration from JSON file."""
        snowflake_file = config_path / "snowflake_config.json"

        if not snowflake_file.exists():
            raise FileNotFoundError(
                f"Snowflake config not found at {snowflake_file}"
            )

        with open(snowflake_file, 'r') as f:
            data = json.load(f)

        # Environment variables can override config file
        return SnowflakeConfig(
            account=os.getenv("SNOWFLAKE_ACCOUNT", data.get("account", "")),
            user=os.getenv("SNOWFLAKE_USER", data.get("user", "")),
            private_key_path=os.getenv(
                "SNOWFLAKE_PRIVATE_KEY_PATH",
                data.get("private_key_path", "")
            ),
            role=os.getenv("SNOWFLAKE_ROLE", data.get("role", "ACCOUNTADMIN")),
            warehouse=os.getenv(
                "SNOWFLAKE_WAREHOUSE",
                data.get("warehouse", "COMPUTE_WH")
            ),
            database=os.getenv(
                "SNOWFLAKE_DATABASE",
                data.get("database", "DE_AGENT_DEMO")
            ),
            schema=os.getenv("SNOWFLAKE_SCHEMA", data.get("schema", "STAGE"))
        )

    @staticmethod
    def _load_bedrock_config() -> BedrockConfig:
        """Load AWS Bedrock configuration from environment."""
        return BedrockConfig(
            region=os.getenv("AWS_REGION", "us-east-1"),
            profile=os.getenv("AWS_PROFILE", "default"),
            model_id=os.getenv(
                "BEDROCK_MODEL_ID",
                "us.anthropic.claude-sonnet-4-20250514-v1:0"
            )
        )

    @staticmethod
    def _load_agent_settings() -> AgentSettings:
        """Load agent settings from environment."""
        return AgentSettings(
            max_tokens=int(os.getenv("AGENT_MAX_TOKENS", "4096")),
            temperature=float(os.getenv("AGENT_TEMPERATURE", "0.1")),
            debug=os.getenv("AGENT_DEBUG", "false").lower() == "true",
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            mapping_docs_path=os.getenv("MAPPING_DOCS_PATH", "docs/")
        )

    def get_schemas(self) -> list[str]:
        """Get list of schemas to discover."""
        return ["STAGE", "DOMAIN", "PRODUCT", "REF"]

    def __repr__(self) -> str:
        return (
            f"AgentConfig(\n"
            f"  snowflake=SnowflakeConfig(account='{self.snowflake.account}', "
            f"database='{self.snowflake.database}'),\n"
            f"  bedrock=BedrockConfig(model='{self.bedrock.model_id}'),\n"
            f"  project_root='{self.project_root}'\n"
            f")"
        )
