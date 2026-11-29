"""Tests for the Jinja2 linter."""
import pytest
from jinja2_check import lint_source, lint_file, LintIssue


class TestSyntaxErrors:
    def test_unclosed_tag_detected(self):
        source = "{% if x %}\n  <p>hello</p>\n"
        issues = lint_source(source)
        # Jinja2 parser will catch this as a syntax error
        assert any(i.severity == "error" for i in issues)

    def test_mismatched_tag(self):
        source = "{% if x %}\n  <p>hi</p>\n{% endfor %}"
        issues = lint_source(source)
        assert any(i.severity == "error" for i in issues)


class TestAssignmentInCondition:
    def test_single_equals_flagged(self):
        source = '{% if x = 5 %}hi{% endif %}'
        issues = lint_source(source)
        assert any(i.rule == "assignment-in-condition" for i in issues)

    def test_double_equals_ok(self):
        source = '{% if x == 5 %}hi{% endif %}'
        issues = lint_source(source)
        assert not any(i.rule == "assignment-in-condition" for i in issues)

    def test_not_equals_ok(self):
        source = '{% if x != 5 %}hi{% endif %}'
        issues = lint_source(source)
        assert not any(i.rule == "assignment-in-condition" for i in issues)


class TestDeprecatedSyntax:
    def test_string_filter_flagged(self):
        source = '{{ value|string }}'
        issues = lint_source(source)
        assert any(i.rule == "deprecated-string-filter" for i in issues)

    def test_include_with_flagged(self):
        source = '{% include "nav.html" with user %}'
        issues = lint_source(source)
        assert any(i.rule == "deprecated-include-with" for i in issues)


class TestEmptyBlocks:
    def test_empty_if_block(self):
        source = '{% if x %}{% endif %}'
        issues = lint_source(source)
        assert any(i.rule == "empty-if-block" for i in issues)

    def test_empty_for_block(self):
        source = '{% for item in items %}{% endfor %}'
        issues = lint_source(source)
        assert any(i.rule == "empty-for-block" for i in issues)

    def test_non_empty_block_ok(self):
        source = '{% if x %}hello{% endif %}'
        issues = lint_source(source)
        assert not any(i.rule == "empty-if-block" for i in issues)


class TestSafeFilter:
    def test_safe_filter_flagged(self):
        source = '{{ content|safe }}'
        issues = lint_source(source)
        assert any(i.rule == "safe-filter" for i in issues)

    def test_no_safe_ok(self):
        source = '{{ content|e }}'
        issues = lint_source(source)
        assert not any(i.rule == "safe-filter" for i in issues)


class TestCleanTemplate:
    def test_valid_template_no_errors(self):
        source = '''{% extends "base.html" %}
{% block content %}
  {% if user %}
    <p>Hello {{ user.name|e }}</p>
  {% else %}
    <p>Hello guest</p>
  {% endif %}
{% endblock %}'''
        issues = lint_source(source)
        errors = [i for i in issues if i.severity == "error"]
        assert len(errors) == 0


class TestLintFile:
    def test_file_not_found(self, tmp_path):
        issues = lint_file(tmp_path / "missing.j2")
        assert any(i.rule == "file-not-found" for i in issues)


class TestLintIssue:
    def test_str_format(self):
        issue = LintIssue("error", "test-rule", "test message", 42)
        assert "line 42" in str(issue)
        assert "ERROR" in str(issue)
        assert "test message" in str(issue)
