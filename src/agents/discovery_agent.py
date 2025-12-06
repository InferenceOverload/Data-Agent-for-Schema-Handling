"""Discovery Agent using Strands to autonomously explore Snowflake pipelines."""

import json
import sys
from pathlib import Path

# Add project root to path for imports
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from strands import Agent
from strands.models import BedrockModel
from src.tools.snowflake_tools import ALL_TOOLS


class DiscoveryAgent:
    """Agent that discovers and maps Snowflake data pipelines using tools."""

    def __init__(self):
        """Initialize the Strands agent with Snowflake discovery tools."""

        # Configure Bedrock model
        self.model = BedrockModel(
            model_id="us.anthropic.claude-sonnet-4-20250514-v1:0",
            temperature=0.3,  # Lower temperature for more consistent discovery
        )

        # System prompt for discovery agent
        self.system_prompt = """You are an expert data pipeline discovery agent.

Your job is to explore Snowflake databases and understand their structure, dependencies, and data flow.

AVAILABLE TOOLS:
- query_snowflake_metadata: Run SQL queries against INFORMATION_SCHEMA
- get_object_ddl: Get CREATE statements for objects (tables, tasks, procedures)
- discover_all_tables: Find all tables in specified schemas
- discover_all_tasks: Find all tasks with dependencies
- discover_all_procedures: Find all stored procedures
- discover_all_streams: Find all streams
- get_table_lineage: Find downstream dependencies for a table
- describe_table_structure: Get column details for a table
- get_full_procedure_ddl: Get complete DDL for a stored procedure
- get_task_dependency_chain: Get task execution order and dependencies

DISCOVERY STRATEGY:
1. Start broad (discover all tables, tasks, procedures)
2. Then go deep (get DDL, analyze dependencies)
3. Build a complete picture of data flow
4. Identify relationships and dependencies

When asked to discover a pipeline:
- Be systematic and thorough
- Call tools in logical order
- Synthesize results into clear structure
- Highlight key findings (complexity, dependencies, risks)

FORMAT YOUR RESPONSE as a structured report with sections:
1. SUMMARY: High-level overview
2. TABLES: List by schema with row counts
3. TASKS: Execution chain with dependencies
4. PROCEDURES: With line counts
5. STREAMS: With source tables
6. DATA FLOW: How data moves through the pipeline
7. KEY FINDINGS: Important observations
"""

        # Create the Strands agent
        self.agent = Agent(
            model=self.model,
            tools=ALL_TOOLS,
            system_prompt=self.system_prompt
        )

    def discover_pipeline(self, query: str = None) -> dict:
        """Discover the data pipeline using natural language query.

        Args:
            query: Natural language description of what to discover.
                   If None, discovers entire pipeline.

        Returns:
            Structured dictionary with discovery results
        """
        if query is None:
            query = """Discover the complete data pipeline in the DE_AGENT_DEMO database.

Focus on:
1. All tables in STAGE, DOMAIN, PRODUCT, REF schemas
2. All tasks and their dependencies (use get_task_dependency_chain)
3. All stored procedures (especially SP_PROCESS_CLAIMS)
4. All streams
5. Lineage for STAGE.CLAIMS table (what depends on it)

Return a comprehensive structured report with:
- Summary statistics
- Table inventory by schema
- Task execution chain
- Procedure details
- Data flow description"""

        print("=" * 70)
        print("DISCOVERY AGENT - Pipeline Exploration")
        print("=" * 70)
        print(f"\nQuery: {query}\n")
        print("-" * 70)

        # Let the agent autonomously discover using tools
        response = self.agent(query)

        # Extract the final text response
        result_text = str(response)

        return {
            "query": query,
            "discovery_result": result_text,
            "raw_response": response
        }

    def discover_impact_for_new_columns(self, table_name: str, new_columns: list) -> dict:
        """Discover what would be impacted by adding new columns to a table.

        Args:
            table_name: Fully qualified table name (e.g., 'STAGE.CLAIMS')
            new_columns: List of new column names

        Returns:
            Impact analysis dictionary
        """
        query = f"""Analyze the impact of adding new columns to {table_name}.

New columns to add: {', '.join(new_columns)}

I need you to:
1. Get the complete lineage for {table_name} - what tasks, procedures, views depend on it?
2. For each downstream object, get its DDL using get_object_ddl or get_full_procedure_ddl
3. Identify WHERE in each object the new columns would need to be added
4. Assess complexity (how many lines of code affected, how many objects)
5. Identify any risks or challenges

Return a structured impact analysis with:
- AFFECTED OBJECTS: List of all objects that need changes
- IMPACT BY OBJECT: For each object, what changes are needed
- COMPLEXITY ASSESSMENT: How difficult is this change
- RECOMMENDED ORDER: What order to make the changes
- RISKS: Any potential issues to watch for"""

        return self.discover_pipeline(query)

    def get_summary(self, discovery_result: dict) -> str:
        """Generate a human-readable summary of discovery results.

        Args:
            discovery_result: Output from discover_pipeline()

        Returns:
            Formatted summary string
        """
        return discovery_result.get("discovery_result", "No results")
