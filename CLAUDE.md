# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Versioned M-Layer reference data (measurement systems, dimensions, aspects, units, scales, conversions, casts, …)
plus standalone tools to refresh it from the M-Layer API (`https://api.mlayer.org`) and audit it against a
PostgreSQL `pg_dump`. The tools must stay standalone: no Flask, SQLAlchemy, SQLite or M-Layer ORM dependency
(`tools/mlayer_api_extractor.py` is also vendored into `miiflask`, hence its alternate import in the docstring).
Only third-party dependency is `requests` (extractor); there is no requirements file, test suite or linter config.

## Commands

Run from the repo root; the entry points import `tools.*` as a package, so they must be run from here.

```bash
# Refresh JSON from the API (writes collection files + manifest.json; default --output-dir is ./data/json, so pass it)
python extract_mlayer_json.py --output-dir ./source/json --log-level INFO
python extract_mlayer_json.py --output-dir ./source/json --dry-run

# Audit SQL dump vs JSON (same args CI uses); exit code 1 means warnings/differences, not a crash
mkdir -p reports
python summarize_mlayer_sources.py \
  --dump ./source/sqldump/m_layer.dmp \
  --json-dir ./source/json \
  --json-report ./reports/mlayer_source_audit.json \
  --filter-sql-conversion-cast --show-null-counts --show-distinct-counts --show-samples
```

`MLAYER_API_TOKEN` is used as a bearer token if `--token` is omitted.

### README vs. actual layout

The README is partly stale; trust the tree:
- Entry points `extract_mlayer_json.py` and `summarize_mlayer_sources.py` are at the **root**, not in `tools/`.
- The SQL dump lives at `source/sqldump/m_layer.dmp` (README says `source/sqldata/m_layer_current.dmp`). The CI
  workflow's default (`DEFAULT_SQL_DUMP_PATH`) matches the real path; its `workflow_dispatch` default does not.
- `source/json` also contains `scaletypes.json`, `references.json` and `aspectscales.json`; `prefixes` is currently
  commented out of the extractor's collection list.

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

Source-data updates follow an issue → branch (`source/update-mlayer-data-<issue>`) → update `source/json` or the SQL
dump → run auditor → PR → merge → date tag `vYYYY.MM.DD` flow. The GitHub Actions workflow
(`.github/workflows/mlayer-source-audit.yml`, Python 3.12) runs the auditor on changes to `source/**`/`tools/**`,
never fails on audit differences (only on missing report files), and uploads the text/JSON/Markdown reports; the
Markdown summary goes into release notes.

New Python files carry the header used in existing files (copyright line plus the NRC AI Zone assistance disclosure).
