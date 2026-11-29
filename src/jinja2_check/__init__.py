"""Static linter for Jinja2 templates — catches errors at dev time, not runtime."""
from .linter import lint_source, lint_file, LintIssue

__all__ = ["lint_source", "lint_file", "LintIssue"]
