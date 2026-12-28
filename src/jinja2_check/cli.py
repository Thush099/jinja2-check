"""CLI entry point for jinja2-check."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .linter import lint_file, lint_source


def _format_issue(issue) -> str:
    return str(issue)


logger = logging.getLogger("jinja2_check")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="jinja2-check",
        description="Static linter for Jinja2 templates — catches errors at dev time.",
    )
    parser.add_argument("paths", nargs="*", help="Template files or directories to lint.")
    parser.add_argument("--stdin", action="store_true", help="Read template from stdin.")
    parser.add_argument("--json", action="store_true", help="Output findings as JSON.")
    parser.add_argument(
        "--severity",
        choices=["error", "warning", "info"],
        default="info",
        help="Minimum severity to report.",
    )
    parser.add_argument("--no-color", action="store_true", help="Disable colored output.")
    args = parser.parse_args(argv)

    severity_order = {"error": 0, "warning": 1, "info": 2}
    min_severity = severity_order[args.severity]

    all_issues = []

    if args.stdin:
        source = sys.stdin.read()
        stdin_issues = lint_source(source)
        for issue in stdin_issues:
            issue.path = "<stdin>"
        all_issues.extend(stdin_issues)
    elif args.paths:
        for path_str in args.paths:
            p = Path(path_str)
            if p.is_dir():
                for tmpl in (
                    sorted(p.rglob("*.j2"))
                    + sorted(p.rglob("*.jinja2"))
                    + sorted(p.rglob("*.html"))
                ):
                    all_issues.extend(lint_file(tmpl))
            else:
                all_issues.extend(lint_file(p))
    else:
        parser.print_help()
        return 0

    # Filter by severity
    filtered = [i for i in all_issues if severity_order.get(i.severity, 2) <= min_severity]

    if args.json:
        print(
            json.dumps(
                [
                    {
                        "severity": i.severity,
                        "rule": i.rule,
                        "message": i.message,
                        "line": i.line,
                        "column": i.column,
                        "path": i.path,
                    }
                    for i in filtered
                ],
                indent=2,
            )
        )
    else:
        if not filtered:
            print("✅ No issues found.")
        else:
            for issue in filtered:
                print(_format_issue(issue))
            print(f"\n{len(filtered)} issue(s) found.")

    # Exit code: 1 if errors, 0 otherwise
    if any(i.severity == "error" for i in filtered):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
