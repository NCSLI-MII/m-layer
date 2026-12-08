# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Versioned M-Layer reference data (measurement systems, dimensions, aspects, units, scales, conversions, casts, …)
plus standalone tools to refresh it from the M-Layer API (`https://api.mlayer.org`) and audit it against a
PostgreSQL `pg_dump`. The tools must stay standalone: no Flask, SQLAlchemy, SQLite or M-Layer ORM dependency.
The only third-party runtime dependency is `requests` (extractor); the auditor is stdlib-only.

## Commands

uv-managed (`pyproject.toml`, `uv.lock`, Python 3.12+); not an installable package (`[tool.uv] package = false`).
Run from the repo root: the root entry points import `tools.*`.

```bash
uv sync --frozen --all-groups

# Refresh JSON from the API (writes collection files + manifest.json into ./source/json)
uv run python extract_mlayer_json.py --log-level INFO
uv run python extract_mlayer_json.py --output-dir /tmp/mlayer --dry-run

# Audit SQL dump vs JSON (same args CI uses); exit code 1 means warnings/differences, not a crash
uv run python summarize_mlayer_sources.py \
  --dump ./source/sqldump/m_layer.dmp \
  --json-dir ./source/json \
  --json-report ./reports/mlayer_source_audit.json \
  --filter-sql-conversion-cast --show-null-counts --show-distinct-counts --show-samples

uv run ruff check --select E9,F63,F7,F82,F811 .   # error-only lint, as in CI
```

`MLAYER_API_TOKEN` is used as a bearer token if `--token` is omitted. `reports/` is git-ignored.

## Architecture

- **Thin CLIs over library classes.** Root scripts parse args and delegate to `tools/`:
  - `tools/mlayer_api_extractor.py`: `MLayerApiExtractConfig` (incl. the `collection_configs` list of endpoint →
    filename; add new collections here) → `MLayerApiClient` (requests session with retry) →
    `StableJsonDatasetWriter`. Output is deliberately **diff-stable**: rows sorted, deterministic JSON, sha256
    per file, unchanged files are not rewritten, and `manifest.json` records endpoint/row_count/sha256/changed per
    collection. Preserve this when changing output; the Git diff of `source/json` is the review artefact.
  - `tools/mlayer_source_auditor.py`: `PgDumpCopyParser` reads only `COPY … FROM stdin;` blocks from a plain-text
    dump (no database needed; tolerant by default, `--strict-dump-parser` to fail), `JsonSourceParser` loads
    collections (`DEFAULT_COLLECTION_FILES`), `MlayerSourceAuditor.run()` builds a `SourceAuditReport` (table
    summaries, count and entity-key comparisons via `SQL_TO_JSON_ENTITY_KEY_MAP`, conversion/cast and aspect-scale
    semantic-key comparisons), and `ReportPrinter` renders text. Adding a collection to the audit means updating
    both maps.
- **SQL conversion/cast filter** (`--filter-sql-conversion-cast`): drops SQL `conversion_cast` rows referencing
  aspect `AS1` or scale `SC1018` (`sql_conversion_cast_filter_reasons`), then reports raw *and* filtered comparisons
  side by side. SQL keeps conversions and casts in one table; JSON splits them into `conversions.json` and `casts.json`.
- `mlayer-collections/mlayer_collections.py` is an older API loader (`MLayerCollections`) with a load-order transform
  map; it is not used by the current tools.

## Workflow

Source-data updates follow an issue → branch (`source/update-mlayer-data-<issue>-<slug>`) → update `source/json`
and/or the SQL dump → run auditor → PR → merge → semver tag (`vMAJOR.MINOR.PATCH`; MAJOR when a collection/file is
removed or reshaped) flow. The GitHub Actions workflow (`.github/workflows/mlayer-source-audit.yml`, uv) lints, runs
the auditor on changes to sources/tools, never fails on audit differences (only on missing report files), and uploads
the text/JSON/Markdown reports; the Markdown summary goes into release notes.

**Consumer contract.** measurand-flask-app pins a tag's GitHub source tarball in its `resources.lock.json` and its
`scripts/fetch_resources.py` verifies pinned files plus every `collections.<name>.file`/`.sha256` entry of each listed
manifest. Keep `source/json/`, `source/sqldump/m_layer.dmp` and the manifest shape stable; a manifest that does not
match its files breaks the consumer's re-pin.

New Python files carry the header used in existing files (copyright line plus the NRC AI Zone assistance disclosure).
