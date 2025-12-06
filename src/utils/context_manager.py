"""Smart Context Manager for coordinating large SQL procedure modifications.

This module determines the best strategy for handling large SQL objects based on
size and complexity, providing intelligent chunking and modification planning.
"""

import re
from typing import Dict, List, Any, Optional


class ContextManager:
    """Manages context and strategy selection for procedure modifications."""

    # Section marker patterns commonly found in stored procedures
    SECTION_MARKERS = [
        r'--\s*Section\s+\d+',           # -- Section 1, -- Section 2.1
        r'--\s*\d+\.\d+:',                # -- 1.1:, -- 3.5:
        r'--\s*STEP\s+\d+',               # -- STEP 1
        r'--\s*(VALIDATION|INSERT|UPDATE|MERGE|DELETE|TRANSFORM|CTE|TEMP)',
        r'--\s*={3,}',                    # -- ===== (separators)
        r'--\s*-{3,}',                    # -- ----- (separators)
    ]

    # High-risk modification types
    HIGH_RISK_TYPES = [
        "insert_columns",
        "insert_select",
        "scd_change_detection",
        "merge_logic",
        "transaction_handling"
    ]

    # Complex logic indicators
    COMPLEX_LOGIC_INDICATORS = [
        "json parsing",
        "telematics",
        "auto-assign",
        "investigator assignment",
        "fraud detection",
        "variant",
        "try_parse_json",
        "case when"
    ]

    def assess_modification_complexity(self, analysis_results: Dict) -> str:
        """
        Examine analysis results to determine modification complexity.

        Args:
            analysis_results: Dictionary containing analysis data with keys:
                - changes_required: List of change descriptions
                - risks: List of identified risks
                - new_logic: Description of new business logic

        Returns:
            Complexity level: "simple" | "medium" | "complex"
        """
        high_risk_count = 0
        modification_locations = 0
        has_complex_logic = False

        # Count high-risk changes
        changes = analysis_results.get("changes_required", [])
        if isinstance(changes, list):
            for change in changes:
                change_text = str(change).lower()

                # Check for high-risk types
                for risk_type in self.HIGH_RISK_TYPES:
                    if risk_type.lower() in change_text:
                        high_risk_count += 1
                        break

                # Count modification locations
                if "line" in change_text or "location" in change_text:
                    modification_locations += 1

        # Check for complex logic indicators
        analysis_text = str(analysis_results).lower()
        for indicator in self.COMPLEX_LOGIC_INDICATORS:
            if indicator in analysis_text:
                has_complex_logic = True
                break

        # Also check if explicitly marked as HIGH complexity
        complexity = analysis_results.get("complexity_assessment", "").upper()
        if complexity == "HIGH":
            has_complex_logic = True

        # Check risks
        risks = analysis_results.get("risks", [])
        if isinstance(risks, list):
            high_risk_count += sum(1 for r in risks if "high" in str(r).lower())

        # Decision logic
        if high_risk_count >= 5 or has_complex_logic:
            return "complex"
        elif modification_locations >= 8 or high_risk_count >= 3:
            return "medium"
        else:
            return "simple"

    def select_modification_strategy(self, line_count: int, complexity: str) -> str:
        """
        Choose optimal modification strategy based on procedure size and complexity.

        Args:
            line_count: Number of lines in the procedure DDL
            complexity: Complexity level from assess_modification_complexity()

        Returns:
            Strategy name: "single_pass" | "sectional" | "test_driven_sectional"
        """
        # Complex modifications always use test-driven approach
        if complexity == "complex":
            return "test_driven_sectional"

        # Simple procedures under 300 lines
        if line_count < 300 and complexity == "simple":
            return "single_pass"

        # Medium procedures or medium complexity
        if line_count < 600:
            return "sectional"

        # Large procedures or complex modifications
        return "test_driven_sectional"

    def chunk_by_section_markers(self, ddl: str) -> List[Dict[str, Any]]:
        """
        Split procedure DDL into logical sections based on comment markers.

        Args:
            ddl: The stored procedure DDL code

        Returns:
            List of section dictionaries:
            [{
                "name": str,          # Section name/identifier
                "start_line": int,    # 1-indexed start line
                "end_line": int,      # 1-indexed end line (inclusive)
                "code": str,          # Section code content
                "marker": str         # The marker that identified this section
            }, ...]
        """
        lines = ddl.split('\n')
        sections = []
        current_section = None

        # Compile all section marker patterns
        combined_pattern = '|'.join(f'({p})' for p in self.SECTION_MARKERS)
        section_regex = re.compile(combined_pattern, re.IGNORECASE)

        for i, line in enumerate(lines):
            line_num = i + 1  # 1-indexed

            match = section_regex.search(line)
            if match:
                # Close previous section
                if current_section:
                    current_section["end_line"] = line_num - 1
                    current_section["code"] = '\n'.join(
                        lines[current_section["start_line"] - 1:current_section["end_line"]]
                    )
                    sections.append(current_section)

                # Extract section name from the line
                section_name = self._extract_section_name(line, match.group())

                current_section = {
                    "name": section_name,
                    "start_line": line_num,
                    "end_line": len(lines),  # Will be updated
                    "code": "",
                    "marker": match.group().strip()
                }

        # Close final section
        if current_section:
            current_section["end_line"] = len(lines)
            current_section["code"] = '\n'.join(
                lines[current_section["start_line"] - 1:current_section["end_line"]]
            )
            sections.append(current_section)

        # If no sections found, return the entire DDL as one section
        if not sections:
            sections.append({
                "name": "entire_procedure",
                "start_line": 1,
                "end_line": len(lines),
                "code": ddl,
                "marker": ""
            })

        return sections

    def _extract_section_name(self, line: str, marker: str) -> str:
        """Extract a clean section name from a marker line."""
        # Remove the marker itself and clean up
        name = line.strip()

        # Remove common comment prefixes
        name = re.sub(r'^--\s*', '', name)

        # Remove separator characters
        name = re.sub(r'^[=\-]+\s*', '', name)
        name = re.sub(r'\s*[=\-]+$', '', name)

        # Clean up
        name = name.strip()

        # If empty, use the marker
        if not name:
            name = marker.strip()

        # Truncate if too long
        if len(name) > 50:
            name = name[:50] + "..."

        return name

    def create_modification_outline(
        self,
        analysis_results: Dict,
        new_columns: List[Dict]
    ) -> str:
        """
        Create a skeleton-first modification outline for the agent.

        Args:
            analysis_results: Results from the analysis agent
            new_columns: List of new column definitions

        Returns:
            Formatted outline string with modification plan
        """
        outline_parts = []

        # Header
        outline_parts.append("=" * 70)
        outline_parts.append("MODIFICATION OUTLINE")
        outline_parts.append("=" * 70)

        # Procedure info
        procedure = analysis_results.get("procedure", "Unknown")
        outline_parts.append(f"\nProcedure: {procedure}")
        outline_parts.append(f"Complexity: {analysis_results.get('complexity_assessment', 'Unknown')}")

        # New columns summary
        outline_parts.append(f"\nNew Columns ({len(new_columns)}):")
        for col in new_columns:
            col_name = col.get("name", "unknown")
            col_type = col.get("type", "unknown")
            desc = col.get("description", "")
            outline_parts.append(f"  - {col_name} ({col_type}): {desc}")

        # Changes required
        changes = analysis_results.get("changes_required", [])
        if changes:
            outline_parts.append(f"\nChanges Required ({len(changes) if isinstance(changes, list) else 'N/A'}):")
            if isinstance(changes, list):
                for i, change in enumerate(changes, 1):
                    if isinstance(change, dict):
                        location = change.get("location", "unknown")
                        change_type = change.get("type", "unknown")
                        desc = change.get("description", "")
                        risk = change.get("risk_level", "unknown")
                        outline_parts.append(f"\n  {i}. [{change_type}] at {location}")
                        outline_parts.append(f"     Description: {desc}")
                        outline_parts.append(f"     Risk: {risk}")
                    else:
                        outline_parts.append(f"  {i}. {change}")
            else:
                outline_parts.append(f"  {changes}")

        # Implementation order
        outline_parts.append("\n" + "-" * 70)
        outline_parts.append("IMPLEMENTATION ORDER (Bottom to Top)")
        outline_parts.append("-" * 70)
        outline_parts.append("""
1. SCD Change Detection Logic (highest line numbers)
   - Add new column comparisons to WHERE clause

2. INSERT Statements (2 locations)
   - Second INSERT SELECT list (changed claims)
   - Second INSERT column list
   - First INSERT SELECT list (new claims)
   - First INSERT column list

3. Transformation Logic
   - Derived column calculations (JSON parsing, auto-assignment)
   - Source column additions

4. Validation Rules
   - New validation checks (prior_claims_count >= 0, JSON structure)
   - NULL validation additions

5. Variable Declarations (lowest line numbers)
   - New counter variables
""")

        # Risks and considerations
        risks = analysis_results.get("risks", [])
        if risks:
            outline_parts.append("-" * 70)
            outline_parts.append("RISKS & CONSIDERATIONS")
            outline_parts.append("-" * 70)
            if isinstance(risks, list):
                for risk in risks:
                    outline_parts.append(f"  * {risk}")
            else:
                outline_parts.append(f"  {risks}")

        outline_parts.append("\n" + "=" * 70)

        return '\n'.join(outline_parts)

    def get_sections_needing_modification(
        self,
        sections: List[Dict],
        analysis_results: Dict
    ) -> List[Dict]:
        """
        Identify which sections need modification based on analysis.

        Args:
            sections: List of sections from chunk_by_section_markers()
            analysis_results: Results from the analysis agent

        Returns:
            List of sections that need modification, with modification details added
        """
        sections_to_modify = []

        # Extract line numbers from analysis
        changes = analysis_results.get("changes_required", [])
        modification_lines = set()

        if isinstance(changes, list):
            for change in changes:
                if isinstance(change, dict):
                    location = change.get("location", "")
                    # Extract line numbers from location string
                    line_matches = re.findall(r'line[s]?\s*(\d+)(?:\s*-\s*(\d+))?',
                                             str(location).lower())
                    for match in line_matches:
                        start = int(match[0])
                        modification_lines.add(start)
                        if match[1]:
                            end = int(match[1])
                            modification_lines.update(range(start, end + 1))

        # Match sections to modifications
        for section in sections:
            section_start = section["start_line"]
            section_end = section["end_line"]

            # Check if any modification line falls within this section
            section_mods = [
                line for line in modification_lines
                if section_start <= line <= section_end
            ]

            if section_mods:
                section_copy = section.copy()
                section_copy["modification_lines"] = sorted(section_mods)
                sections_to_modify.append(section_copy)

        return sections_to_modify

    def estimate_token_count(self, text: str) -> int:
        """
        Estimate token count for a piece of text.

        Uses a simple heuristic of ~4 characters per token for SQL code.

        Args:
            text: The text to estimate

        Returns:
            Estimated token count
        """
        # SQL tends to be more verbose, estimate ~4 chars per token
        return len(text) // 4

    def will_fit_in_context(
        self,
        text: str,
        max_tokens: int = 100000,
        safety_margin: float = 0.7
    ) -> bool:
        """
        Check if text will fit within context window.

        Args:
            text: The text to check
            max_tokens: Maximum context window size
            safety_margin: Fraction of context to use (default 70%)

        Returns:
            True if text fits with safety margin
        """
        estimated_tokens = self.estimate_token_count(text)
        available_tokens = int(max_tokens * safety_margin)
        return estimated_tokens <= available_tokens


# Convenience functions for direct use

def assess_modification_complexity(analysis_results: Dict) -> str:
    """Convenience function to assess modification complexity."""
    manager = ContextManager()
    return manager.assess_modification_complexity(analysis_results)


def select_modification_strategy(line_count: int, complexity: str) -> str:
    """Convenience function to select modification strategy."""
    manager = ContextManager()
    return manager.select_modification_strategy(line_count, complexity)


def chunk_by_section_markers(ddl: str) -> List[Dict[str, Any]]:
    """Convenience function to chunk DDL by section markers."""
    manager = ContextManager()
    return manager.chunk_by_section_markers(ddl)


def create_modification_outline(
    analysis_results: Dict,
    new_columns: List[Dict]
) -> str:
    """Convenience function to create modification outline."""
    manager = ContextManager()
    return manager.create_modification_outline(analysis_results, new_columns)
