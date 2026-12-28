"""Static linter for Jinja2 templates — catches errors at dev time, not runtime."""

from .linter import LintIssue, lint_file, lint_source

__all__ = ["lint_source", "lint_file", "LintIssue"]
