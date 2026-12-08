# M-Layer Source Data Tools

This repository contains versioned M-Layer source data and standalone tools for extracting, auditing, and comparing
M-Layer reference data.

The repository supports a controlled source-data update workflow:

1. Create an issue describing the proposed source-data update.
2. Create a corresponding branch.
3. Update the source data:
   - run the JSON extractor when updating from the M-Layer API; and/or
   - replace the SQL dump at `source/sqldump/m_layer.dmp`.
4. Run the source auditor to compare JSON and SQL data.
5. Review the generated audit summary.
6. If the changes are expected, merge the branch.
7. Create a release tag and include the audit summary in the release notes.

The tools are intentionally standalone. They do not depend on the application database, Flask, SQLAlchemy, SQLite,
or the M-Layer ORM.

Consumers (e.g. measurand-flask-app) pin a release tag and verify the files listed in `source/json/manifest.json`
by sha256, so the layout `source/json/` and `source/sqldump/m_layer.dmp` is part of the release contract.

---

## Setup

Requires [uv](https://docs.astral.sh/uv/) (Python 3.12+). Run all commands from the repository root.

```bash
uv sync --frozen        # create .venv from uv.lock (add --all-groups for pytest/ruff)
```

---

## Source-data update process

### 1. Create an issue

Describe:

- the source being updated (M-Layer API JSON and/or SQL dump) and its upstream version;
- the reason for the update;
- any known expected differences;
- the target release, if known.

### 2. Create a branch

Branch naming pattern: `source/update-mlayer-data-<issue-number>-<slug>`

```bash
git checkout -b source/update-mlayer-data-123-short-description
```

### 3. Update JSON source data

```bash
uv run python extract_mlayer_json.py --output-dir ./source/json --log-level INFO
```

Review and commit:

```bash
git status
git diff --stat -- source/json
git add source/json
git commit -m "Update M-Layer JSON source data"
```

### 4. Update SQL source data

Copy the upstream PostgreSQL plain-text dump (e.g. `m_layer_v5.114.dmp`) over `source/sqldump/m_layer.dmp`. The
filename stays stable so Git history and consumer pins keep working.

```bash
git add source/sqldump
git commit -m "Update M-Layer SQL source data to v<version>"
```

### 5. Run the auditor locally

```bash
uv run python summarize_mlayer_sources.py \
  --dump ./source/sqldump/m_layer.dmp \
  --json-dir ./source/json \
  --filter-sql-conversion-cast \
  --json-report ./reports/mlayer_source_audit.json \
  --show-null-counts \
  --show-distinct-counts \
  --show-samples
```

`reports/` is git-ignored. The auditor exits with code 1 when it reports warnings or differences.

### 6. Open the pull request

The GitHub Actions workflow runs the auditor and uploads the report artifacts. The pull request should summarize:

- files changed;
- source of the update;
- whether auditor warnings are expected;
- any differences that require reviewer attention.

### 7. Merge and tag

Releases use semantic versioning (`vMAJOR.MINOR.PATCH`). Bump MAJOR when a collection or file is removed or its
shape changes incompatibly, MINOR when collections are added, PATCH for data-only refreshes.

```bash
git checkout main
git pull
git tag -a vX.Y.Z -m "<summary>"
git push origin vX.Y.Z
```

---

## Repository layout

```text
.
├── extract_mlayer_json.py        # CLI: API → source/json
├── summarize_mlayer_sources.py   # CLI: audit SQL dump vs JSON
├── tools/
│   ├── mlayer_api_extractor.py
│   └── mlayer_source_auditor.py
├── source/
│   ├── json/                     # one file per API collection + manifest.json
│   └── sqldump/
│       └── m_layer.dmp
├── pyproject.toml / uv.lock
└── .github/workflows/
    └── mlayer-source-audit.yml
```

### `source/json`

Collections retrieved from the API at api.mlayer.org, plus `manifest.json` (endpoint, row count and sha256 per
collection):

- `systems.json`
- `dimensions.json`
- `functions.json`
- `aspects.json`
- `units.json`
- `scales.json`
- `scaletypes.json`
- `conversions.json`
- `casts.json`
- `references.json`
- `aspectscales.json`
- `prefixes.json` (no longer extracted)

### `source/sqldump`

Contains a PostgreSQL plain-text `pg_dump`. The auditor reads `COPY ... FROM stdin;` blocks and extracts table rows
from the dump. It ignores DDL and does not require a running database.

---

## Tools

### JSON API extractor

```bash
uv run python extract_mlayer_json.py                       # writes ./source/json
uv run python extract_mlayer_json.py --dry-run             # fetch and summarize, write nothing
uv run python extract_mlayer_json.py --rewrite-unchanged   # rewrite files even if unchanged
```

Options:

```text
--base-url URL             Base URL for the M-Layer API.
                           Default: https://api.mlayer.org

--output-dir PATH          Directory where JSON files will be written.
                           Default: ./source/json

--manifest PATH            Path to manifest JSON.
                           Defaults to <output-dir>/manifest.json.

--token TOKEN              Optional bearer token.
                           If omitted, MLAYER_API_TOKEN is used if set.

--timeout SECONDS          HTTP request timeout. Default: 30

--retries COUNT            Number of retries for transient HTTP errors. Default: 3

--dry-run                  Fetch and summarize data, but do not write files.

--no-sort                  Do not sort rows before writing JSON.

--rewrite-unchanged        Rewrite JSON files even when content is unchanged.

--no-overwrite             Fail if an output file already exists.

--log-level LEVEL          Logging level, e.g. DEBUG, INFO, WARNING.
```

Rows are sorted and written deterministically, so the Git diff of `source/json` is the review artefact.

### Data source auditor

```bash
uv run python summarize_mlayer_sources.py --dump ./source/sqldump/m_layer.dmp --json-dir ./source/json
```

The auditor compares the SQL dump with the JSON source data and produces:

- an SQL dump summary;
- a JSON source summary;
- a high-level count comparison;
- an entity key comparison;
- a conversion/cast semantic comparison;
- an optional machine-readable JSON report (`--json-report PATH`).

Options:

```text
--dump PATH                PostgreSQL plain-text pg_dump file to audit.

--json-dir PATH            Directory containing JSON source files.

--json-report PATH         Optional machine-readable JSON report output path.

--sample-limit COUNT       Number of sample rows or keys to include. Default: 5

--log-level LEVEL          Logging level. Default: WARNING

--show-null-counts         Show null/empty counts by column.

--show-distinct-counts     Show distinct counts by column.

--show-samples             Show sample rows and key samples.

--hide-columns             Hide column lists in the text report.

--strict-dump-parser       Fail on malformed dump rows instead of logging and skipping them.

--filter-sql-conversion-cast
                           Also compare JSON against SQL after removing conversion_cast rows that
                           reference aspect AS1 or scale SC1018.
```

#### SQL conversion/cast filter

With `--filter-sql-conversion-cast` the report contains both the raw SQL-vs-JSON comparison and a filtered one,
plus a filter summary (original and filtered `conversion_cast` row counts, removed rows, removal reasons and
optional samples). The filter removes rows where `aspect_id = AS1` or a scale id is `SC1018`.

---

## Development

```bash
uv sync --frozen --all-groups
uv run ruff check --select E9,F63,F7,F82,F811 .    # the error-only lint CI runs
```
