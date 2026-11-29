# jinja2-check

Static linter for Jinja2 templates — catch errors at dev time, not runtime.

Jinja2 powers Flask, Ansible, SaltStack, MkDocs, Pelican, and Cookiecutter. Template bugs (unclosed tags, assignment typos, deprecated syntax) typically surface at runtime — in production. `jinja2-check` uses Jinja2's own parser for accuracy and flags issues before they ship.

## What it checks

| Severity | Rule | What it catches |
|---|---|---|
| ERROR | `syntax-error` | Broken Jinja2 syntax (parse failure) |
| ERROR | `assignment-in-condition` | `{% if x = 5 %}` — should be `==` |
| ERROR | `unclosed-tag` | `{% if %}` without `{% endif %}` |
| ERROR | `mismatched-closing-tag` | `{% endfor %}` closing an `{% if %}` |
| WARNING | `deprecated-string-filter` | `\|string` deprecated in Jinja2 3.x |
| WARNING | `deprecated-include-with` | `{% include ... with %}` without `context` |
| INFO | `empty-if-block` | `{% if %}{% endif %}` with no content |
| INFO | `empty-for-block` | `{% for %}{% endfor %}` with no content |
| INFO | `safe-filter` | `\|safe` usage (XSS risk if untrusted) |
| INFO | `inconsistent-whitespace` | Mix of `{%-` and `{%` whitespace control |

## Install

```bash
pip install jinja2-check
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
  run: pip install jinja2-check && jinja2-check templates/
```

## How it works

- Uses Jinja2's own parser (`Environment.parse()`) so syntax checking matches the real runtime.
- Additional static checks run on the raw source for patterns the parser doesn't flag.
- Non-template files are ignored; directories are scanned for common template extensions.

## Development

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

## License

MIT
