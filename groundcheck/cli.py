"""Command-line interface for GroundCheck."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Sequence

from .checker import check_grounding


def parse_example_file(content: str) -> tuple[str, str]:
    """Parse a combined example file containing [REFERENCE] and [ANSWER] sections."""
    ref_match = re.search(
        r"\[REFERENCE\]\s*(.*?)\s*\[ANSWER\]\s*(.*)$",
        content,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if not ref_match:
        raise ValueError(
            "Example file must contain '[REFERENCE]' and '[ANSWER]' section headers."
        )
    return ref_match.group(1).strip(), ref_match.group(2).strip()


def format_report(result: dict) -> str:
    """Format a grounding check result into a human-readable CLI report."""
    summary = result["summary"]
    lines = [
        "GroundCheck Report",
        "==================",
        f"Overall Verdict : {result['overall_verdict']}",
        (
            f"Summary         : {summary['total_claims']} claim(s) | "
            f"Supported: {summary['supported']} | "
            f"Partially Supported: {summary['partially_supported']} | "
            f"Unsupported: {summary['unsupported']} | "
            f"Contradictions: {summary['contradictions']}"
        ),
        "",
    ]

    if not result["claims"]:
        lines.append("No verifiable claims found in the provided answer.")
        return "\n".join(lines)

    for idx, item in enumerate(result["claims"], start=1):
        tag = item["verdict"]
        if item.get("contradiction"):
            tag = f"{tag} (CONTRADICTION)"
        lines.append(f"Claim {idx}: [{tag}]")
        lines.append(f"  Claim      : {item['claim']}")
        if item["evidence"]:
            for ev_idx, ev in enumerate(item["evidence"], start=1):
                prefix = "  Evidence   : " if ev_idx == 1 else "               "
                lines.append(f"{prefix}{ev}")
        else:
            lines.append("  Evidence   : (none)")
        lines.append(f"  Explanation: {item['explanation']}")
        lines.append("")

    return "\n".join(lines).rstrip()


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the GroundCheck CLI."""
    parser = argparse.ArgumentParser(
        prog="groundcheck",
        description="Verify an AI-generated answer claim-by-claim against a reference policy.",
    )
    parser.add_argument(
        "--reference",
        type=Path,
        help="Path to the reference policy text file.",
    )
    parser.add_argument(
        "--answer",
        type=Path,
        help="Path to the AI-generated answer text file.",
    )
    parser.add_argument(
        "--example",
        type=Path,
        help="Path to a combined example file containing [REFERENCE] and [ANSWER] sections.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output the structured verification result as JSON.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.example is not None:
        if args.reference is not None or args.answer is not None:
            parser.error("Use either --example OR --reference and --answer, not both.")
        if not args.example.is_file():
            print(f"Error: example file not found: {args.example}", file=sys.stderr)
            return 2
        try:
            reference_text, answer_text = parse_example_file(
                args.example.read_text(encoding="utf-8")
            )
        except (ValueError, OSError, UnicodeDecodeError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
    else:
        if args.reference is None or args.answer is None:
            parser.error(
                "Both --reference and --answer are required (or pass --example)."
            )
        if not args.reference.is_file():
            print(f"Error: reference file not found: {args.reference}", file=sys.stderr)
            return 2
        if not args.answer.is_file():
            print(f"Error: answer file not found: {args.answer}", file=sys.stderr)
            return 2
        try:
            reference_text = args.reference.read_text(encoding="utf-8")
            answer_text = args.answer.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"Error reading input file: {exc}", file=sys.stderr)
            return 2

    result = check_grounding(reference_text, answer_text)

    if args.as_json:
        print(json.dumps(result, indent=2))
    else:
        print(format_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
