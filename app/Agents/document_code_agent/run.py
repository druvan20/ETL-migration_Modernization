# filename: run.py

"""CLI entry point for ad-hoc runs.

Usage:
    python -m document_code_agent.run path/to/legacy_analysis_report.json
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .agent import run_document_code_agent
from .errors import DocumentCodeAgentError


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Agent 2 — Document Code Agent")
    parser.add_argument(
        "analysis_package",
        type=Path,
        help="Path to legacy_analysis_report.json (Agent 1 output)",
    )
    args = parser.parse_args()

    if not args.analysis_package.exists():
        print(f"ERROR: file not found: {args.analysis_package}", file=sys.stderr)
        return 2

    try:
        final = run_document_code_agent(args.analysis_package)
    except DocumentCodeAgentError as exc:
        print("=" * 72, file=sys.stderr)
        print(f"Agent 2 failed: {type(exc).__name__}", file=sys.stderr)
        print(str(exc), file=sys.stderr)
        if exc.context:
            print(f"Context: {exc.context}", file=sys.stderr)
        print("=" * 72, file=sys.stderr)
        return 1

    print("=" * 72)
    print(f"Agent 2 run complete — status: {final.agent_phase_status.value}")
    print(f"Run ID         : {final.run_id}")
    print(f"Pipeline ID    : {final.pipeline_id}")
    print(f"Version        : v{final.documentation.version_number}")
    print(f"Technical spec : {final.documentation.technical_specification}")
    print(f"Functional spec: {final.documentation.functional_specification}")
    print(f"Technical JSON : {final.documentation.technical_specification_json}")
    print(f"Functional JSON: {final.documentation.functional_specification_json}")
    print(f"Metadata       : {final.documentation.metadata_sidecar}")
    print(f"Token usage    : {final.token_usage_total}")
    print("=" * 72)
    return 0 if final.agent_phase_status.value == "AWAITING_APPROVAL" else 1


if __name__ == "__main__":
    sys.exit(main())
