# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.
Cross-repo decisions, the dependency map and status live in the prismet-meta hub (`../docs/`); its CLAUDE.md also loads when Claude starts here from the hub checkout.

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

# After replacing the SQL dump: regenerate its provenance manifest (idempotent for an unchanged dump)
uv run python write_sqldump_manifest.py --source-filename m_layer_v5.114.dmp

uv run pytest -q                                  # all tests
uv run pytest -q tests/test_manifests.py          # release checks only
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
    summaries, count and entity-key comparisons via `SQL_TO_JSON_COUNT_MAP` / `SQL_TO_JSON_ENTITY_KEY_MAP`,
    association tables (aspect_scale, aspect_quantity) by natural key via `SQL_TO_JSON_ASSOCIATION_KEY_MAP`, and
    conversion/cast semantic keys), and `ReportPrinter` renders text.
  - `tools/sqldump_manifest.py` (`write_sqldump_manifest.py`): `source/sqldump/manifest.json` with upstream version,
    pg_dump header, sha256 and per-table row counts, in the same `collections.<name>.file/.sha256` shape as the JSON
    manifest.
- **Adding/removing a collection** touches the extractor's `collection_configs` (+ `sort_key` for id-less rows), the
  auditor's `DEFAULT_COLLECTION_FILES` and SQL maps; `tests/test_manifests.py` asserts the extractor, auditor and
  committed JSON manifest list the same collections and that no unlisted file sits in `source/json`.
- **Data model (M-Layer v5.114):** `quantity` (named kinds of quantity with alternative names/symbols and SI Digital
  Framework sources) linked many-to-many to `aspect` via `aspect_quantity`; `aspect_scale` links aspects to scales;
  `prefix` and `scale.prefix_id` no longer exist. The API endpoint list is in api.mlayer.org's `openapi.yml`.
- **SQL conversion/cast filter** (`--filter-sql-conversion-cast`): drops SQL `conversion_cast` rows referencing
  aspect `AS1` or scale `SC1018` (`sql_conversion_cast_filter_reasons`), then reports raw *and* filtered comparisons
  side by side. SQL keeps conversions and casts in one table; JSON splits them into `conversions.json` and `casts.json`.
- `mlayer-collections/mlayer_collections.py` is an older API loader (`MLayerCollections`) with a load-order transform
  map; it is not used by the current tools.

## Workflow

Source-data updates follow an issue → branch (`source/update-mlayer-data-<issue>-<slug>`) → update `source/json`
and/or the SQL dump → run auditor → PR → merge → semver tag (`vMAJOR.MINOR.PATCH`; MAJOR when a collection/file is
removed or reshaped) flow. Workflows (all uv): `ci.yml` on every PR/main push (jobs: lint incl. `uv lock --check`,
pytest, release dry run that builds but does not publish); `mlayer-source-audit.yml` on PRs/main touching data or
tools, never fails on audit differences (only on missing report files), uploads text/JSON/Markdown reports;
`release.yml` on `v*` tags: pytest must pass, then audit, `build_release.py` (`tools/release_bundle.py`:
reproducible `m-layer-data-<tag>.tar.gz` + sha256, notes from both manifests + audit output) and
`gh release create` (tags with a `-suffix` become pre-releases).

**Consumer contract.** measurand-flask-app pins a tag's GitHub source tarball in its `resources.lock.json` and its
`scripts/fetch_resources.py` verifies pinned files plus every `collections.<name>.file`/`.sha256` entry of each listed
manifest. Keep `source/json/`, `source/sqldump/m_layer.dmp` and the manifest shape stable; a manifest that does not
match its files breaks the consumer's re-pin.

New Python files carry the header used in existing files (copyright line plus the NRC AI Zone assistance disclosure).
