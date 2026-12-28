"""Tests for the Jinja2 linter."""

import pytest

from jinja2_check import LintIssue, lint_file, lint_source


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
        source = "{% if x = 5 %}hi{% endif %}"
        issues = lint_source(source)
        assert any(i.rule == "assignment-in-condition" for i in issues)

    def test_double_equals_ok(self):
        source = "{% if x == 5 %}hi{% endif %}"
        issues = lint_source(source)
        assert not any(i.rule == "assignment-in-condition" for i in issues)

    def test_not_equals_ok(self):
        source = "{% if x != 5 %}hi{% endif %}"
        issues = lint_source(source)
        assert not any(i.rule == "assignment-in-condition" for i in issues)

    def test_single_equals_after_modulo_flagged(self):
        source = "{% if count % 2 = 0 %}hi{% endif %}"
        issues = lint_source(source)
        assert any(i.rule == "assignment-in-condition" for i in issues)

    def test_modulo_comparison_ok(self):
        source = "{% if count % 2 == 0 %}hi{% endif %}"
        issues = lint_source(source)
        assert not any(i.rule == "assignment-in-condition" for i in issues)

    def test_multiline_condition_flagged(self):
        source = "{% if count\n     = 0 %}hi{% endif %}"
        issues = lint_source(source)
        assert any(i.rule == "assignment-in-condition" and i.line == 1 for i in issues)

    def test_single_equals_in_elif_flagged(self):
        source = "{% if x %}a{% elif x = 5 %}b{% endif %}"
        issues = lint_source(source)
        assert any(i.rule == "assignment-in-condition" for i in issues)


class TestDeprecatedSyntax:
    def test_string_filter_flagged(self):
        source = "{{ value|string }}"
        issues = lint_source(source)
        assert any(i.rule == "deprecated-string-filter" for i in issues)

    def test_string_filter_after_attribute_access_flagged(self):
        source = "{{ user.attr|string }}"
        issues = lint_source(source)
        assert any(i.rule == "deprecated-string-filter" for i in issues)

    def test_string_filter_between_prose_apostrophes_flagged(self):
        source = "<p>It's {{ value|string }} isn't it?</p>"
        issues = lint_source(source)
        assert any(i.rule == "deprecated-string-filter" for i in issues)

    def test_string_filter_in_string_literal_not_flagged(self):
        source = "{{ 'value|string' }}"
        issues = lint_source(source)
        assert not any(i.rule == "deprecated-string-filter" for i in issues)

    def test_include_with_flagged(self):
        source = '{% include "nav.html" with user %}'
        issues = lint_source(source)
        assert any(i.rule == "deprecated-include-with" for i in issues)


class TestEmptyBlocks:
    def test_empty_if_block(self):
        source = "{% if x %}{% endif %}"
        issues = lint_source(source)
        assert any(i.rule == "empty-if-block" for i in issues)

    def test_empty_for_block(self):
        source = "{% for item in items %}{% endfor %}"
        issues = lint_source(source)
        assert any(i.rule == "empty-for-block" for i in issues)

    def test_non_empty_block_ok(self):
        source = "{% if x %}hello{% endif %}"
        issues = lint_source(source)
        assert not any(i.rule == "empty-if-block" for i in issues)

    def test_empty_block_spanning_lines_flagged(self):
        source = "{% if user %}\n{% endif %}\n"
        issues = lint_source(source)
        assert any(i.rule == "empty-if-block" and i.line == 1 for i in issues)

    def test_empty_for_spanning_lines_flagged(self):
        source = "{% for x in xs %}\n  {# fill in later #}\n{% endfor %}\n"
        issues = lint_source(source)
        assert any(i.rule == "empty-for-block" and i.line == 1 for i in issues)

    def test_empty_if_between_prose_apostrophes_flagged(self):
        source = "<p>It's {% if x %}{% endif %} isn't it?</p>"
        issues = lint_source(source)
        assert any(i.rule == "empty-if-block" for i in issues)

    def test_quoted_text_body_not_empty(self):
        source = '{% if debug %}"debug mode"{% endif %}'
        assert not any(i.rule == "empty-if-block" for i in lint_source(source))

    def test_raw_block_body_not_empty(self):
        source = "{% if x %}{% raw %}literal{% endraw %}{% endif %}"
        assert not any(i.rule == "empty-if-block" for i in lint_source(source))

    def test_nested_empty_if_inside_used_for_flagged(self):
        source = "{% for x in xs %}{% if x %}{% endif %}{{ x }}{% endfor %}"
        issues = lint_source(source)
        assert any(i.rule == "empty-if-block" for i in issues)
        assert not any(i.rule == "empty-for-block" for i in issues)


class TestSafeFilter:
    def test_safe_filter_flagged(self):
        source = "{{ content|safe }}"
        issues = lint_source(source)
        assert any(i.rule == "safe-filter" for i in issues)

    def test_safe_filter_between_prose_apostrophes_flagged(self):
        source = "<p>It's {{ user.bio|safe }} isn't it?</p>"
        issues = lint_source(source)
        assert any(i.rule == "safe-filter" and i.line == 1 for i in issues)

    def test_safe_filter_in_string_literal_not_flagged(self):
        source = '{{ "foo|safe" }}'
        issues = lint_source(source)
        assert not any(i.rule == "safe-filter" for i in issues)

    def test_no_safe_ok(self):
        source = "{{ content|e }}"
        issues = lint_source(source)
        assert not any(i.rule == "safe-filter" for i in issues)


class TestBuiltInExtensions:
    """Valid optional Jinja2 tags should not be reported as syntax errors."""

    @pytest.mark.parametrize(
        "source",
        [
            "{% trans %}Hello{% endtrans %}",
            "{% trans count=n %}One{% pluralize %}Many{% endtrans %}",
            "{% for x in xs %}{% if x %}{% break %}{% endif %}{% endfor %}",
            "{% for x in xs %}{% if x %}{% continue %}{% endif %}{% endfor %}",
        ],
    )
    def test_optional_tags_parse(self, source):
        assert not any(i.rule == "syntax-error" for i in lint_source(source))

    def test_do_tag_parses(self):
        source = "{% do items.append(1) %}"
        assert not any(i.rule == "syntax-error" for i in lint_source(source))

    def test_debug_tag_parses(self):
        source = "{% debug %}"
        assert not any(i.rule == "syntax-error" for i in lint_source(source))

    def test_trans_block_is_balanced(self):
        source = "{% trans %}Hello{% endtrans %}"
        assert not any(
            i.rule in {"unclosed-tag", "unmatched-closing-tag"} for i in lint_source(source)
        )


class TestCleanTemplate:
    def test_valid_template_no_errors(self):
        source = """{% extends "base.html" %}
{% block content %}
  {% if user %}
    <p>Hello {{ user.name|e }}</p>
  {% else %}
    <p>Hello guest</p>
  {% endif %}
{% endblock %}"""
        issues = lint_source(source)
        errors = [i for i in issues if i.severity == "error"]
        assert len(errors) == 0


class TestLintFile:
    def test_file_not_found(self, tmp_path):
        issues = lint_file(tmp_path / "missing.j2")
        assert any(i.rule == "file-not-found" for i in issues)

    def test_directory_path_reports_read_error(self, tmp_path):
        issues = lint_file(tmp_path)
        assert [i.rule for i in issues] == ["file-read-error"]
        assert issues[0].path == str(tmp_path)


class TestLintIssue:
    def test_str_format(self):
        issue = LintIssue("error", "test-rule", "test message", 42)
        assert "line 42" in str(issue)
        assert "ERROR" in str(issue)
        assert "test message" in str(issue)


class TestLiteralRegions:
    def test_raw_block_content_not_parsed(self):
        source = "{% raw %}{% if x %}{% endraw %}"
        assert not any(i.severity == "error" for i in lint_source(source))

    def test_tags_in_comment_ignored(self):
        source = "{# TODO: {% if x %} #}<p>hi</p>"
        assert not any(i.rule == "unclosed-tag" for i in lint_source(source))

    def test_tags_in_string_literal_ignored(self):
        source = '{{ "literal {% if %}" }}'
        assert not any(i.rule == "unclosed-tag" for i in lint_source(source))

    def test_prose_containing_filter_markup_not_flagged(self):
        source = "<p>Use |safe and |string in documentation.</p>"
        rules = {i.rule for i in lint_source(source)}
        assert "safe-filter" not in rules
        assert "deprecated-string-filter" not in rules

    def test_raw_block_keeps_line_numbers(self):
        source = "a\n{% raw %}\n{% if %}\n{% endraw %}\nb\n{% if c %}d"
        issues = lint_source(source)
        unclosed = [i for i in issues if i.rule == "unclosed-tag"]
        assert [i.line for i in unclosed] == [6]


class TestTagBalancing:
    def test_unclosed_macro_detected(self):
        source = "{% macro card() %}<p>x</p>"
        issues = lint_source(source)
        assert any(i.rule == "unclosed-tag" and i.line == 1 for i in issues)

    def test_closed_macro_ok(self):
        source = "{% macro card() %}<p>x</p>{% endmacro %}"
        assert not any(i.severity == "error" for i in lint_source(source))

    def test_unmatched_closing_tag_detected(self):
        assert any(i.rule == "unmatched-closing-tag" for i in lint_source("{% endif %}"))


class TestConditionOperators:
    def test_keyword_argument_not_flagged(self):
        source = "{% if helper(a=1) %}x{% endif %}"
        assert not any(i.rule == "assignment-in-condition" for i in lint_source(source))

    def test_equals_in_string_literal_not_flagged(self):
        cases = [
            '{% if name == "foo=bar" %}x{% endif %}',
            "{% if name == 'foo=bar' %}x{% endif %}",
            '{% if url == "https://example.com?a=1&b=2" %}x{% endif %}',
        ]
        for source in cases:
            issues = lint_source(source)
            assert not any(i.rule == "assignment-in-condition" for i in issues), source


class TestNestedEmptyBlocks:
    def test_for_ending_with_nested_if_not_empty(self):
        source = "{% for x in xs %}{% if x %}{{ x|e }}{% endif %}{% endfor %}"
        assert not any(i.rule == "empty-for-block" for i in lint_source(source))


class TestEncoding:
    def test_non_utf8_file_reported(self, tmp_path):
        path = tmp_path / "latin1.html"
        path.write_bytes(("<p>caf" + chr(233) + "</p>").encode("latin-1"))
        issues = lint_file(path)
        assert [i.rule for i in issues] == ["invalid-encoding"]
        assert issues[0].severity == "error"


class TestFilePath:
    def test_file_backed_issue_names_the_file(self, tmp_path):
        path = tmp_path / "post.html"
        path.write_text("{% if x %}<p>hi</p>", encoding="utf-8")
        issues = lint_file(path)
        assert issues
        assert all(i.path == str(path) for i in issues)
        assert str(issues[0]).startswith(f"{path}:")

    def test_missing_file_names_the_path(self, tmp_path):
        path = tmp_path / "missing.j2"
        issue = lint_file(path)[0]
        assert issue.path == str(path)
        assert str(path) in str(issue)

    def test_source_only_issue_keeps_line_format(self):
        issue = lint_source("{% if x %}")[0]
        assert issue.path is None
        assert " line " in str(issue)
