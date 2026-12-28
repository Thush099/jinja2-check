"""Core linting logic using Jinja2's own parser for accuracy."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment
from jinja2.exceptions import TemplateSyntaxError

# Parse optional tags that ship with Jinja2. Flask-Babel templates use the
# i18n extension, and applications may enable `do` or loop controls.
JINJA_EXTENSIONS = (
    "jinja2.ext.i18n",
    "jinja2.ext.do",
    "jinja2.ext.loopcontrols",
    "jinja2.ext.debug",
)


@dataclass
class LintIssue:
    severity: str  # "error" | "warning" | "info"
    rule: str
    message: str
    line: int
    column: int = 0
    path: str | None = None

    def __str__(self) -> str:
        # A directory scan reports several files at once, so file-backed
        # issues carry `path:line` the way a compiler does.
        if self.path:
            return f"{self.path}:{self.line}: {self.severity.upper()} [{self.rule}] {self.message}"
        return f"{self.severity.upper()} [{self.rule}] line {self.line}: {self.message}"


_RAW_BLOCK_RE = re.compile(r"{%-?\s*raw\s*-?%}.*?{%-?\s*endraw\s*-?%}", re.DOTALL)
_COMMENT_RE = re.compile(r"{#.*?#}", re.DOTALL)
# String literals inside Jinja expressions; masking them keeps pattern checks
# from mistaking delimiter/filter characters in quoted text for real syntax.
_STRING_RE = re.compile(
    r"'[^'\\]*(?:\\.[^'\\]*)*'"
    r'|"[^"\\]*(?:\\.[^"\\]*)*"',
    re.DOTALL,
)


def _blank(match: re.Match) -> str:
    """Replace matched text with spaces, preserving newlines so line numbers hold."""
    return "".join("\n" if ch == "\n" else " " for ch in match.group(0))


# Block tags that require a matching closing tag (or, for `set`, do not).
TAG_PAIRS = {
    "if": "endif",
    "for": "endfor",
    "block": "endblock",
    "filter": "endfilter",
    "with": "endwith",
    "call": "endcall",
    "raw": "endraw",
    "autoescape": "endautoescape",
    "macro": "endmacro",
    "trans": "endtrans",
    "set": None,
}
_OPEN_TAGS = set(TAG_PAIRS)
_CLOSE_TAGS = {end for end in TAG_PAIRS.values() if end}
_TAG_RE = re.compile(r"{%-?.*?-?%}", re.DOTALL)
_TAG_NAME_RE = re.compile(r"{%-?\s*(\w+)")
# Real Jinja expressions/tags only; prose containing `|safe` is not a filter.
_JINJA_RE = re.compile(r"{{.*?}}|{%.*?%}", re.DOTALL)


def _mask_literal_regions(source: str) -> str:
    """Blank raw blocks, comments, and strings inside Jinja markup.

    Only quoted text inside `{{ ... }}` or `{% ... %}` is a Jinja string. HTML
    prose also contains apostrophes and quotes, and blanking every quote pair
    could swallow a real tag that sits between them (for example
    `It's {{ value|safe }} isn't`). Scan tags explicitly so prose quotes are
    left alone while Jinja string literals are hidden from pattern checks.
    """
    masked = _COMMENT_RE.sub(_blank, _RAW_BLOCK_RE.sub(_blank, source))
    chars = list(masked)
    pos = 0
    length = len(masked)

    while pos < length - 1:
        opener = masked[pos : pos + 2]
        if opener not in ("{{", "{%"):
            pos += 1
            continue
        close = "}}" if opener == "{{" else "%}"
        end = pos + 2
        quote: str | None = None
        while end < length:
            ch = masked[end]
            if quote is not None:
                if ch == "\\":
                    end += 2
                    continue
                if ch == quote:
                    quote = None
                end += 1
                continue
            if ch in "'\"":
                quote = ch
            elif masked.startswith(close, end):
                break
            end += 1

        if end >= length:
            break
        tag = masked[pos : end + 2]
        chars[pos : end + 2] = _STRING_RE.sub(_blank, tag)
        pos = end + 2

    return "".join(chars)


def _iter_block_tags(source: str) -> list[tuple[int, str]]:
    """Return (line, tag name) for each block tag, using Jinja's lexer.

    Lexing skips comments, string literals, and raw-block contents, so tags that
    only appear as literal text are not reported.
    """
    tags: list[tuple[int, str]] = []
    in_block = False
    try:
        for lineno, token_type, value in Environment(
            autoescape=True, extensions=JINJA_EXTENSIONS
        ).lex(source):
            if token_type == "raw_begin":
                tags.append((lineno, "raw"))
            elif token_type == "raw_end":
                tags.append((lineno, "endraw"))
            elif token_type == "block_begin":
                in_block = True
            elif token_type == "name" and in_block:
                tags.append((lineno, value))
                in_block = False
            elif token_type == "block_end":
                in_block = False
    except TemplateSyntaxError:
        pass  # lint_source already reports the syntax error
    return tags


def _iter_block_spans(source: str) -> list[tuple[int, str, int, int]]:
    """Return (line, tag name, start, end) for each block tag in source order.

    Spans are found on a masked copy where comments, raw blocks, and string
    literals are blanked. Masking preserves length, so the offsets line up with
    the original source while tags that only appear as literal text are ignored.
    """
    masked = _mask_literal_regions(source)
    spans: list[tuple[int, str, int, int]] = []
    for match in _TAG_RE.finditer(masked):
        name = _TAG_NAME_RE.match(match.group(0))
        if not name:
            continue
        spans.append(
            (
                source.count("\n", 0, match.start()) + 1,
                name.group(1),
                match.start(),
                match.end(),
            )
        )
    return spans


def _iter_jinja_fragments(source: str):
    """Yield (first_line, fragment) for real Jinja expressions and tags only."""
    for match in _JINJA_RE.finditer(source):
        first_line = source.count("\n", 0, match.start()) + 1
        yield first_line, match.group(0)


def _check_deprecated_syntax(source: str) -> list[LintIssue]:
    """Detect deprecated Jinja2 patterns inside actual Jinja markup."""
    issues = []
    for first_line, fragment in _iter_jinja_fragments(source):
        # Deprecated: |string filter (use |e or explicit conversion)
        for match in re.finditer(r"\|\s*string\b", fragment):
            line = first_line + fragment.count("\n", 0, match.start())
            issues.append(
                LintIssue(
                    "warning",
                    "deprecated-string-filter",
                    "The |string filter is deprecated in Jinja2 3.x — use explicit str() or |e for escaping.",
                    line,
                )
            )
        # Deprecated: {% include %} with `with` context (use `with context`)
        for match in re.finditer(r"\{%\s*include\s+.*\bwith\b(?!\s+context)", fragment):
            line = first_line + fragment.count("\n", 0, match.start())
            issues.append(
                LintIssue(
                    "warning",
                    "deprecated-include-with",
                    "`include ... with` is ambiguous — use `include ... with context` or `without context`.",
                    line,
                )
            )
    return issues


def _check_assignment_operators(source: str) -> list[LintIssue]:
    """Detect = used instead of == in conditions (common mistake)."""
    issues = []
    # Scan whole tags rather than lines: Jinja allows conditions to span lines,
    # and a condition can contain '%' (e.g. modulo) without ending the tag.
    for match in _TAG_RE.finditer(source):
        tag = match.group(0)
        name = _TAG_NAME_RE.match(tag)
        if not name or name.group(1) not in {"if", "elif"}:
            continue
        condition = tag[name.end() :]
        if condition.endswith("%}"):
            condition = condition[:-2]
        condition = condition.rstrip("-").strip()
        # A lone = at bracket depth 0 is an assignment, not a comparison
        if _has_bare_assignment(condition):
            line = source.count("\n", 0, match.start()) + 1
            tag_str = "{% " + name.group(1) + " " + condition + " %}"
            issues.append(
                LintIssue(
                    "error",
                    "assignment-in-condition",
                    f"Single `=` in condition (use `==` for comparison): {tag_str}",
                    line,
                )
            )
    return issues


def _has_bare_assignment(cond: str) -> bool:
    """True if cond has a lone = at bracket depth 0 (not ==, !=, <=, >=).

    String literals are skipped so that '=' inside quoted text is not mistaken
    for an assignment operator.
    """
    depth = 0
    quote: str | None = None
    escape = False
    for pos, ch in enumerate(cond):
        if quote is not None:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == quote:
                quote = None
            continue
        if ch in "'\"":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(depth - 1, 0)
        elif ch == "=" and depth == 0:
            before = cond[pos - 1] if pos else ""
            after = cond[pos + 1] if pos + 1 < len(cond) else ""
            if before not in "=!<>" and after != "=":
                return True
    return False


def _check_unclosed_tags(source: str) -> list[LintIssue]:
    """Detect unclosed and mismatched block tags (if/endif, for/endfor, ...)."""
    issues = []
    stack: list[tuple[str, int]] = []

    for line, tag in _iter_block_tags(source):
        if tag in _OPEN_TAGS and TAG_PAIRS[tag] is not None:
            stack.append((tag, line))
        elif tag in _CLOSE_TAGS:
            if stack and TAG_PAIRS[stack[-1][0]] == tag:
                stack.pop()
            elif not stack:
                issues.append(
                    LintIssue(
                        "error",
                        "unmatched-closing-tag",
                        f"Unexpected closing tag `{{% {tag} %}}` — no matching opening tag.",
                        line,
                    )
                )
            else:
                issues.append(
                    LintIssue(
                        "error",
                        "mismatched-closing-tag",
                        f"Closing tag `{{% {tag} %}}` does not match `{{% {stack[-1][0]} %}}` opened at line {stack[-1][1]}.",
                        line,
                    )
                )

    for tag, line in stack:
        issues.append(
            LintIssue(
                "error",
                "unclosed-tag",
                f"Tag `{{% {tag} %}}` opened at line {line} is never closed.",
                line,
            )
        )
    return issues


def _check_empty_blocks(source: str) -> list[LintIssue]:
    """Detect empty if/for blocks (likely a mistake).

    Blocks are matched with a tag stack over the whole template, so a body
    spanning several lines is checked too and nested blocks pair correctly.
    Comments render nothing and are blanked before the body is measured;
    string literals and raw blocks are kept because they do render text.
    """
    issues = []
    content = _COMMENT_RE.sub(_blank, source)
    stack: list[tuple[str, int, int]] = []
    for line, tag, start, end in _iter_block_spans(source):
        if tag in _OPEN_TAGS and TAG_PAIRS[tag] is not None:
            stack.append((tag, line, end))
        elif tag in _CLOSE_TAGS:
            if stack and TAG_PAIRS[stack[-1][0]] == tag:
                open_tag, open_line, body_start = stack.pop()
                if open_tag in ("if", "for") and not content[body_start:start].strip():
                    issues.append(
                        LintIssue(
                            "info",
                            f"empty-{open_tag}-block",
                            f"Empty `{open_tag}` block — remove it or add content.",
                            open_line,
                        )
                    )
    issues.sort(key=lambda issue: issue.line)
    return issues


def _check_missing_else(source: str) -> list[LintIssue]:
    """Suggest using else in for loops that might produce empty output."""
    issues: list[LintIssue] = []
    return issues


def _check_html_escaping(source: str) -> list[LintIssue]:
    """Warn about |safe filter usage (potential XSS risk)."""
    issues = []
    for first_line, fragment in _iter_jinja_fragments(source):
        for match in re.finditer(r"\|\s*safe\b", fragment):
            line = first_line + fragment.count("\n", 0, match.start())
            issues.append(
                LintIssue(
                    "info",
                    "safe-filter",
                    "Use of `|safe` — ensure the value is trusted/escaped to prevent XSS.",
                    line,
                )
            )
    return issues


def _check_whitespace_control(source: str) -> list[LintIssue]:
    """Info about inconsistent whitespace control."""
    issues = []
    lines = source.splitlines()
    has_trim = any(
        "{%-" in line or "-%}" in line or "{{-" in line or "-}}" in line for line in lines
    )
    has_no_trim = any(
        ("{%" in line and "{%-" not in line and "%}" in line and "-%}" not in line)
        for line in lines
    )
    if has_trim and has_no_trim:
        # Find first inconsistency
        for i, line in enumerate(lines, 1):
            if "{%-" in line or "-%}" in line:
                issues.append(
                    LintIssue(
                        "info",
                        "inconsistent-whitespace",
                        "Template mixes whitespace control (`{%-`) and non-whitespace control (`{%`). "
                        "Consider being consistent for predictable output.",
                        i,
                    )
                )
                break
    return issues


def lint_source(source: str) -> list[LintIssue]:
    """Lint a Jinja2 template source string. Returns a list of LintIssue."""
    issues: list[LintIssue] = []

    # Try to parse with Jinja2 (catches syntax errors)
    env = Environment(autoescape=True, extensions=JINJA_EXTENSIONS)
    try:
        env.parse(source)
    except TemplateSyntaxError as e:
        issues.append(
            LintIssue(
                "error",
                "syntax-error",
                str(e.message),
                e.lineno or 0,
            )
        )

    # Pattern checks run on a copy with raw blocks, comments, and string
    # literals blanked out, so literal text is never reported as a defect.
    # Line numbers are preserved.
    code = _mask_literal_regions(source)

    # Run all custom checks regardless of parser result
    issues.extend(_check_deprecated_syntax(code))
    issues.extend(_check_assignment_operators(code))
    issues.extend(_check_unclosed_tags(source))
    issues.extend(_check_empty_blocks(source))
    issues.extend(_check_html_escaping(code))
    issues.extend(_check_whitespace_control(code))

    # Sort by line number
    issues.sort(key=lambda x: x.line)
    return issues


def lint_file(path: str | Path) -> list[LintIssue]:
    """Lint a Jinja2 template file."""
    p = Path(path)
    if not p.exists():
        return [
            LintIssue(
                "error",
                "file-not-found",
                f"File not found: {p}",
                0,
                path=str(p),
            )
        ]
    try:
        source = p.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        return [
            LintIssue(
                "error",
                "invalid-encoding",
                f"File is not valid UTF-8 ({exc.reason} at byte {exc.start}) — re-save it as UTF-8.",
                0,
                path=str(p),
            )
        ]
    except OSError as exc:
        return [
            LintIssue(
                "error",
                "file-read-error",
                f"Could not read file: {exc}",
                0,
                path=str(p),
            )
        ]
    issues = lint_source(source)
    for issue in issues:
        issue.path = str(p)
    return issues
