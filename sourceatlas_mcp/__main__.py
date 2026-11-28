from mcp.server.fastmcp import FastMCP
from .core import normalize_record, organize, citation, recency, evidence_table

mcp = FastMCP("SourceAtlas", instructions="Organize metadata for explicitly caller-supplied public research records. Never retrieves, verifies, or searches the web; do not mistake formatting for factual verification.")

@mcp.tool()
def normalize_source(record: dict) -> dict:
    """Normalize a supplied source URL or DOI and validate metadata syntax without network access."""
    return normalize_record(record)

@mcp.tool()
def group_sources(records: list[dict]) -> dict:
    """Identify duplicate sources by supplied DOI and normalized URL; show metadata conflicts and input indexes."""
    return organize(records)

@mcp.tool()
def format_citation(record: dict) -> str:
    """Create a plain-language draft citation from supplied source metadata."""
    return citation(record)

@mcp.tool()
def check_recency(records: list[dict], as_of: str, max_age_days: int = 365) -> dict:
    """Report date age, missing metadata and conflicts for a caller-supplied YYYY-MM-DD reference date."""
    return recency(records, as_of, max_age_days)

@mcp.tool()
def build_evidence_table(records: list[dict]) -> str:
    """Render a Markdown inventory of deduplicated caller-supplied public sources and conflicts."""
    return evidence_table(records)

def main():
    mcp.run(transport="stdio")

if __name__ == "__main__":
    main()
