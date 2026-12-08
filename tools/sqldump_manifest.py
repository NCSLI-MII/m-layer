#! /usr/bin/env python3
# vim:fenc=utf-8
#
# Copyright © 2026 Ryan Mackenzie White <ryan.white4@canada.ca>
#
# Distributed under terms of the Copyright © Her Majesty the Queen in Right of Canada, as represented by the Minister of Statistics Canada, 2019. license.
#
# AI Zone assistance disclosure:
#
# Portions of this file were generated or refined with the assistance of
# NRC's AI Zone, using user-provided requirements, existing project code,
# and supporting context.
#
# AI-generated suggestions have been reviewed and adapted by the responsible
# developer/team. The responsible developer/team remains accountable for
# validating correctness, security, privacy, accessibility, licensing,
# maintainability, and compliance with applicable NRC and Government of Canada
# policies, standards, and procedures before deployment or operational use.
"""
Provenance manifest for the SQL dump in source/sqldump.

The manifest uses the same ``collections.<name>.file`` / ``.sha256`` shape as
source/json/manifest.json, so consumers (measurand-flask-app's
scripts/fetch_resources.py) can verify the dump the same way they verify the
JSON collections.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.mlayer_source_auditor import PgDumpCopyParser

MANIFEST_TOOL_VERSION = "1.0.0"
COLLECTION_NAME = "m_layer"

UPSTREAM_VERSION_RE = re.compile(r"v(?P<version>\d+(?:\.\d+)+)")
PG_HEADER_RE = {
    "dumped_from_database_version": re.compile(r"^-- Dumped from database version (\S+)"),
    "pg_dump_version": re.compile(r"^-- Dumped by pg_dump version (\S+)"),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_pg_header(dump_path: Path, max_lines: int = 50) -> dict[str, str]:
    found: dict[str, str] = {}
    with dump_path.open("r", encoding="utf-8") as fh:
        for _, line in zip(range(max_lines), fh):
            for key, pattern in PG_HEADER_RE.items():
                match = pattern.match(line)
                if match:
                    found[key] = match.group(1)
    return found


def upstream_version_from(source_filename: str | None) -> str | None:
    if not source_filename:
        return None
    match = UPSTREAM_VERSION_RE.search(source_filename)
    return match.group("version") if match else None


def build_manifest(
    dump_path: Path,
    *,
    source_filename: str | None = None,
    upstream_version: str | None = None,
    previous: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build the manifest for dump_path.

    Values not given explicitly (source filename, upstream version) and the
    generation timestamp are carried over from ``previous`` when the dump is
    unchanged, so regenerating the manifest for the same dump is idempotent.
    """
    sha256 = sha256_file(dump_path)
    tables = PgDumpCopyParser(tolerant=False).parse(dump_path)
    table_counts = {name: len(rows) for name, rows in sorted(tables.items())}

    previous = previous or {}
    previous_source = previous.get("source", {})
    previous_item = previous.get("collections", {}).get(COLLECTION_NAME, {})
    unchanged = previous_item.get("sha256") == sha256

    if source_filename is None and unchanged:
        source_filename = previous_source.get("source_filename")
    if upstream_version is None:
        upstream_version = upstream_version_from(source_filename)
    if upstream_version is None and unchanged:
        upstream_version = previous_source.get("upstream_version")

    if unchanged and previous.get("generated_at_utc"):
        generated_at = previous["generated_at_utc"]
    else:
        generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    return {
        "dataset_name": "mlayer",
        "generated_at_utc": generated_at,
        "source": {
            "type": "sqldump",
            "upstream_version": upstream_version,
            "source_filename": source_filename,
            **read_pg_header(dump_path),
        },
        "tool": {"name": "mlayer-sqldump-manifest", "version": MANIFEST_TOOL_VERSION},
        "collections": {
            COLLECTION_NAME: {
                "file": dump_path.name,
                "sha256": sha256,
                "row_count": sum(table_counts.values()),
                "tables": table_counts,
            }
        },
    }


def render(manifest: dict[str, Any]) -> str:
    return json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"


def write_manifest(
    dump_path: Path,
    manifest_path: Path,
    *,
    source_filename: str | None = None,
    upstream_version: str | None = None,
) -> tuple[dict[str, Any], bool]:
    """Write the manifest; return (manifest, changed)."""
    previous = None
    old_text = None
    if manifest_path.exists():
        old_text = manifest_path.read_text(encoding="utf-8")
        previous = json.loads(old_text)

    manifest = build_manifest(
        dump_path,
        source_filename=source_filename,
        upstream_version=upstream_version,
        previous=previous,
    )
    new_text = render(manifest)
    changed = new_text != old_text
    if changed:
        manifest_path.write_text(new_text, encoding="utf-8")
    return manifest, changed
