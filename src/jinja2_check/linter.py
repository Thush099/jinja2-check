"""Core linting logic using Jinja2's own parser for accuracy."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from jinja2 import Environment
from jinja2.environment import Template
from jinja2.exceptions import TemplateSyntaxError
from jinja2.lexer import TokenStream


@dataclass
class LintIssue:
    severity: str  # "error" | "warning" | "info"
    rule: str
    message: str
    line: int
    column: int = 0

    def __str__(self) -> str:
        return f"{self.severity.upper()} [{self.rule}] line {self.line}: {self.message}"


def _check_deprecated_syntax(source: str) -> list[LintIssue]:
    """Detect deprecated Jinja2 patterns."""
    issues = []
    for i, line in enumerate(source.splitlines(), 1):
        # Deprecated: |string filter (use |e or explicit conversion)
        if re.search(r'\|\s*string\b', line) and 'attr' not in line:
            issues.append(LintIssue(
                "warning", "deprecated-string-filter",
                "The |string filter is deprecated in Jinja2 3.x — use explicit str() or |e for escaping.",
                i,
            ))
        # Deprecated: {% include %} with `with` context (use `with context`)
        if re.search(r'\{%\s*include\s+.*\bwith\b(?!\s+context)', line):
            issues.append(LintIssue(
                "warning", "deprecated-include-with",
                "`include ... with` is ambiguous — use `include ... with context` or `without context`.",
                i,
            ))
    return issues


def _check_assignment_operators(source: str) -> list[LintIssue]:
    """Detect = used instead of == in conditions (common mistake)."""
    issues = []
    in_comment = False
    for i, line in enumerate(source.splitlines(), 1):
        # Track raw block comments
        if '{% raw %}' in line:
            in_comment = True
        if '{% endraw %}' in line:
            in_comment = False
        if in_comment:
            continue
        # Check for single = in if/elif conditions (not ==, !=, <=, >=)
        # Match: {% if x = y %} or {% elif x = y %}
        match = re.search(r'\{%-?\s*(?:if|elif)\s+([^%]*?)\s*-?%\}', line)
        if match:
            cond = match.group(1)
            # Find = that is not ==, !=, <=, >=
            if re.search(r'(?<![=!<>])=(?!=)', cond):
                tag_str = "{{% if " + cond.strip() + " %}}"
                issues.append(LintIssue(
                    "error", "assignment-in-condition",
                    f"Single `=` in condition (use `==` for comparison): {tag_str}",
                    i,
                ))
    return issues


def _check_unclosed_tags(source: str) -> list[LintIssue]:
    """Detect unclosed block tags (if/endif, for/endfor, etc.)."""
    issues = []
    stack: list[tuple[str, int]] = []
    tag_pairs = {
        "if": "endif", "for": "endfor", "block": "endblock",
        "filter": "endfilter", "with": "endwith", "call": "endcall",
        "raw": "endraw", "autoescape": "endautoescape", "set": None,
    }
    open_tags = set(tag_pairs.keys())
    close_tags = {v for v in tag_pairs.values() if v}

    for i, line in enumerate(source.splitlines(), 1):
        for match in re.finditer(r'\{%-?\s*(\w+)', line):
            tag = match.group(1)
            if tag in open_tags and tag_pairs[tag] is not None:
                stack.append((tag, i))
            elif tag in close_tags:
                if stack and tag_pairs[stack[-1][0]] == tag:
                    stack.pop()
                elif not stack:
                    issues.append(LintIssue(
                        "error", "unmatched-closing-tag",
                        f"Unexpected closing tag `{{% {tag} %}}` — no matching opening tag.",
                        i,
                    ))
                else:
                    issues.append(LintIssue(
                        "error", "mismatched-closing-tag",
                        f"Closing tag `{{% {tag} %}}` does not match `{{% {stack[-1][0]} %}}` opened at line {stack[-1][1]}.",
                        i,
                    ))

    for tag, line in stack:
        issues.append(LintIssue(
            "error", "unclosed-tag",
            f"Tag `{{% {tag} %}}` opened at line {line} is never closed.",
            line,
        ))
    return issues


def _check_empty_blocks(source: str) -> list[LintIssue]:
    """Detect empty if/for blocks (likely a mistake)."""
    issues = []
    for i, line in enumerate(source.splitlines(), 1):
        stripped = line.strip()
        # {% if ... %} immediately followed by {% endif %}
        if re.match(r'\{%-?\s*if\b.*-?%\}\s*\{%-?\s*endif\s*-?%\}', stripped):
            issues.append(LintIssue(
                "info", "empty-if-block",
                "Empty `if` block — remove it or add content.",
                i,
            ))
        if re.match(r'\{%-?\s*for\b.*-?%\}\s*\{%-?\s*endfor\s*-?%\}', stripped):
            issues.append(LintIssue(
                "info", "empty-for-block",
                "Empty `for` block — remove it or add content.",
                i,
            ))
    return issues


def _check_missing_else(source: str) -> list[LintIssue]:
    """Suggest using else in for loops that might produce empty output."""
    issues = []
    for i, line in enumerate(source.splitlines(), 1):
        # {% for ... %} ... {% endfor %} without {% else %}
        pass  # This is too context-dependent to check per-line
    return issues


def _check_html_escaping(source: str) -> list[LintIssue]:
    """Warn about |safe filter usage (potential XSS risk)."""
    issues = []
    for i, line in enumerate(source.splitlines(), 1):
        if re.search(r'\|\s*safe\b', line):
            issues.append(LintIssue(
                "info", "safe-filter",
                "Use of `|safe` — ensure the value is trusted/escaped to prevent XSS.",
                i,
            ))
    return issues


def _check_whitespace_control(source: str) -> list[LintIssue]:
    """Info about inconsistent whitespace control."""
    issues = []
    lines = source.splitlines()
    has_trim = any('{%-' in l or '-%}' in l or '{{-' in l or '-}}' in l for l in lines)
    has_no_trim = any(('{%' in l and '{%-' not in l and '%}' in l and '-%}' not in l) for l in lines)
    if has_trim and has_no_trim:
        # Find first inconsistency
        for i, line in enumerate(lines, 1):
            if '{%-' in line or '-%}' in line:
                issues.append(LintIssue(
                    "info", "inconsistent-whitespace",
                    "Template mixes whitespace control (`{%-`) and non-whitespace control (`{%`). "
                    "Consider being consistent for predictable output.",
                    i,
                ))
                break
    return issues


def lint_source(source: str) -> list[LintIssue]:
    """Lint a Jinja2 template source string. Returns a list of LintIssue."""
    issues: list[LintIssue] = []

    # Try to parse with Jinja2 (catches syntax errors)
    env = Environment()
    try:
        env.parse(source)
    except TemplateSyntaxError as e:
        issues.append(LintIssue(
            "error", "syntax-error",
            str(e.message),
            e.lineno or 0,
        ))

    # Run all custom checks regardless of parser result
    issues.extend(_check_deprecated_syntax(source))
    issues.extend(_check_assignment_operators(source))
    issues.extend(_check_unclosed_tags(source))
    issues.extend(_check_empty_blocks(source))
    issues.extend(_check_html_escaping(source))
    issues.extend(_check_whitespace_control(source))

    # Sort by line number
    issues.sort(key=lambda x: x.line)
    return issues


def lint_file(path: str | Path) -> list[LintIssue]:
    """Lint a Jinja2 template file."""
    p = Path(path)
    if not p.exists():
        return [LintIssue("error", "file-not-found", f"File not found: {p}", 0)]
    source = p.read_text(encoding="utf-8")
    return lint_source(source)
