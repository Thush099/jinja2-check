"""Tests for path reporting and JSON output in the CLI."""

import json

from jinja2_check.cli import main


def _tree(tmp_path):
    (tmp_path / "posts.html").write_text(
        "{% for post in posts %}\n  <li>{{ post|e }}</li>\n", encoding="utf-8"
    )
    (tmp_path / "clean.html").write_text(
        "{% if user %}<p>{{ user.name|e }}</p>{% endif %}", encoding="utf-8"
    )
    return tmp_path


def test_directory_scan_names_the_file(tmp_path, capsys):
    root = _tree(tmp_path)
    assert main([str(root)]) == 1
    out = capsys.readouterr().out
    finding_lines = [line for line in out.splitlines() if "[unclosed-tag]" in line]
    assert finding_lines
    # Without the path a directory scan cannot be acted on.
    assert all(line.startswith(str(root) + "/posts.html:") for line in finding_lines)
    assert "clean.html:" not in out


def test_json_includes_path_and_line(tmp_path, capsys):
    root = _tree(tmp_path)
    assert main([str(root), "--json"]) == 1
    findings = json.loads(capsys.readouterr().out)
    broken = [f for f in findings if f["rule"] == "unclosed-tag"]
    assert broken and broken[0]["path"].endswith("posts.html")
    assert broken[0]["line"] == 1


def test_stdin_findings_are_labelled(capsys, monkeypatch):
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO("{% if x %}hi"))
    assert main(["--stdin", "--json"]) == 1
    findings = json.loads(capsys.readouterr().out)
    assert findings and all(f["path"] == "<stdin>" for f in findings)
