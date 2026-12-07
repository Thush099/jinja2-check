# jinja2-check

Static linter for Jinja2 templates — catch errors at dev time, not runtime.

Jinja2 powers Flask, Ansible, SaltStack, MkDocs, Pelican, and Cookiecutter. Template bugs (unclosed tags, assignment typos, deprecated syntax) typically surface at runtime — in production. `jinja2-check` uses Jinja2's own parser for accuracy and flags issues before they ship.

## What it checks

| Severity | Rule | What it catches |
|---|---|---|
| ERROR | `syntax-error` | Broken Jinja2 syntax (parse failure) |
| ERROR | `assignment-in-condition` | `{% if x = 5 %}` — should be `==` |
| ERROR | `unclosed-tag` | `{% if %}` without `{% endif %}` |
| ERROR | `invalid-encoding` | Template file is not valid UTF-8 (reported instead of crashing the scan) |
| ERROR | `file-not-found` | Template file does not exist |
| ERROR | `file-read-error` | File exists but could not be read (permissions, directory, I/O) |
| ERROR | `mismatched-closing-tag` | `{% endfor %}` closing an `{% if %}` |
| ERROR | `unmatched-closing-tag` | `{% endif %}` with no matching opening tag |
| WARNING | `deprecated-string-filter` | `\|string` deprecated in Jinja2 3.x |
| WARNING | `deprecated-include-with` | `{% include ... with %}` without `context` |
| INFO | `empty-if-block` | `{% if %}{% endif %}` with no content |
| INFO | `empty-for-block` | `{% for %}{% endfor %}` with no content |
| INFO | `safe-filter` | `\|safe` usage (XSS risk if untrusted) |
| INFO | `inconsistent-whitespace` | Mix of `{%-` and `{%` whitespace control |

## Install

Not on PyPI yet — install straight from the repository:

```bash
pip install "jinja2-check @ git+https://github.com/Thush099/jinja2-check.git"
```

Or clone it and install in editable mode:

```bash
git clone https://github.com/Thush099/jinja2-check.git
cd jinja2-check
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Usage

Lint a single file:

```bash
jinja2-check templates/index.html
```

Lint a directory (finds `.j2`, `.jinja2`, `.html`):

```bash
jinja2-check templates/
```

Read from stdin (pipe a template):

```bash
cat template.html | jinja2-check --stdin
```

### Output

Every finding is prefixed with `file:line`, so a directory scan tells you which
template to open:

```
templates/posts.html:1: ERROR [unclosed-tag] Tag `{% for %}` opened at line 1 is never closed.
templates/_meta.html:1: WARNING [deprecated-string-filter] The |string filter is deprecated in Jinja2 3.x — use explicit str() or |e for escaping.
```

Stdin findings are labelled `<stdin>`. The `--json` output carries the same location as
`"path"` and `"line"`.

JSON output for CI:

```bash
jinja2-check templates/ --json
```

Show only errors (suppress warnings/info):

```bash
jinja2-check templates/ --severity error
```

### Exit codes

- `0` — no errors (warnings/info are OK)
- `1` — one or more errors found

### CI integration

```yaml
# .github/workflows/lint-templates.yml
- name: Lint Jinja2 templates
  run: pip install "jinja2-check @ git+https://github.com/Thush099/jinja2-check.git" && jinja2-check templates/
```

## How it works

- Uses Jinja2's own parser (`Environment.parse()`) so syntax checking matches the real runtime.
- Recognizes Jinja2's built-in optional tags: `trans`/`pluralize` (i18n), `do`, `break`/`continue` (loop controls), and `debug`.
- Pattern checks run on a copy with `{% raw %}` blocks, comments, and string literals inside Jinja tags blanked out, so literal text is never reported as a defect.
- Empty `if`/`for` blocks are paired across the whole template, so a block whose body spans several lines is still checked; only comments count as absent content, since raw blocks and quoted text render real output.
- Block tags are read through Jinja's lexer, so tags inside strings, comments, or raw blocks are ignored.
- Non-template files are ignored; directories are scanned for common template extensions.

## Development

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

## License

MIT
