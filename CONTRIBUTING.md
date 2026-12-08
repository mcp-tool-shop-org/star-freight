# Contributing to Star Freight

Thank you for contributing to **Star Freight** (`star-freight`).

## Development Setup

Star Freight uses [uv](https://docs.astral.sh/uv/) with a committed `uv.lock` for deterministic Python 3.11+ environments:

```bash
git clone https://github.com/mcp-tool-shop-org/star-freight.git
cd star-freight
uv sync --frozen --extra dev --extra tui
```

For the Astro/Starlight landing and documentation site under `site/` (Node.js 22+):

```bash
cd site
npm ci
npm run build
```

## Running Tests

Run the test suite with warnings treated as errors, plus the maritime vocabulary guardrail:

```bash
uv run --frozen pytest tests/ -W error --ignore=tests/test_tui_voyage_legacy.py
uv run --frozen pytest tests/test_maritime_guard.py -v -W error
```

## Linting, Dependency Audits, and Repository Map

Run Ruff and OSV dependency audits before opening a pull request:

```bash
uv run --frozen ruff check src/ tests/ dogfood/ fuzz/
uv run --frozen pip-audit -s osv --skip-editable
```

Whenever tracked directories or top-level files are added, renamed, or removed, update and verify the committed Atlas repository map:

```bash
npx --yes @dogfood-lab/atlas@1.28.0 map
npx --yes @dogfood-lab/atlas@1.28.0 check
```

## Fuzzing

An Atheris fuzz harness lives at `fuzz/fuzz_star_freight.py`, exercising save-file deserialization and migration (`portlight.engine.save`), JSON-RPC 2.0 request parsing and stdio dispatch (`portlight.rpc`), dogfood scenario manifest loading (`portlight.engine.dogfood_runner`), custom captain validation (`portlight.engine.custom_captain`), and trade receipt hashing (`portlight.receipts.core`).

A deterministic seed, malformed-input, and pseudo-random byte corpus runs under `pytest` on all platforms without requiring a native `libFuzzer` wheel:

```bash
uv run --frozen pytest tests/test_fuzz_corpus.py -W error
```

On Linux with `atheris` installed, run continuous coverage-guided fuzzing directly:

```bash
python fuzz/fuzz_star_freight.py -max_total_time=60
```

## Pull Request Workflow

1. Create a focused branch from `main`.
2. Add or update tests alongside any engine, parser, or CLI change.
3. Ensure `ruff check`, `pytest -W error`, `test_maritime_guard.py`, and `atlas check` all exit `0`.
4. Open a pull request against `main` with a clear summary of what changed and why.

For security vulnerabilities, do **not** open a public issue; follow the private disclosure instructions in [SECURITY.md](SECURITY.md).
