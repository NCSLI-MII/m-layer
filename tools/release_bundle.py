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
Release artefacts: release notes and a reproducible data bundle.

Used by .github/workflows/release.yml (publish) and ci.yml (dry run on every PR).
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import shutil
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

JSON_MANIFEST = Path("source/json/manifest.json")
SQLDUMP_MANIFEST = Path("source/sqldump/manifest.json")

# GitHub limits a release body to 125000 characters; the full report is attached separately.
MAX_AUDIT_CHARS = 100_000


@dataclass
class ReleaseArtefacts:
    bundle: Path
    checksum: Path
    notes: Path
    manifests: list[Path]

    def assets(self) -> list[Path]:
        return [self.bundle, self.checksum, self.notes, *self.manifests]


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_notes(
    tag: str,
    root: Path,
    *,
    audit_text: str | None,
    audit_exit_code: str | None,
) -> str:
    dump = load(root / SQLDUMP_MANIFEST)
    api = load(root / JSON_MANIFEST)
    dump_source = dump["source"]
    dump_item = dump["collections"]["m_layer"]
    code = audit_exit_code if audit_exit_code not in (None, "") else "unknown"

    lines = [
        f"# M-Layer source data {tag}",
        "",
        "## Sources",
        "",
        f"- SQL dump: upstream M-Layer **v{dump_source.get('upstream_version')}** "
        f"(`{dump_source.get('source_filename')}`), sha256 `{dump_item['sha256']}`",
        f"- API JSON: `{api['source']['base_url']}`, extracted {api['generated_at_utc']}, "
        f"{api['summary']['collection_count']} collections, {api['summary']['total_rows']} rows",
        "",
        "## Collections",
        "",
        "| API collection | rows | | SQL table | rows |",
        "|---|---|---|---|---|",
    ]
    api_rows = [(n, c["row_count"]) for n, c in sorted(api["collections"].items())]
    sql_rows = list(dump_item["tables"].items())
    for i in range(max(len(api_rows), len(sql_rows))):
        a = api_rows[i] if i < len(api_rows) else ("", "")
        s = sql_rows[i] if i < len(sql_rows) else ("", "")
        lines.append(f"| {a[0]} | {a[1]} | | {s[0]} | {s[1]} |")

    lines += ["", "## Audit", ""]
    if code == "0":
        lines.append("Auditor exit code: `0` (no warnings).")
    else:
        lines.append(
            f"Auditor exit code: `{code}` (warnings or differences: see the attached report)."
        )
    if audit_text:
        lines += [
            "",
            "<details><summary>Auditor output</summary>",
            "",
            "```text",
            audit_text[:MAX_AUDIT_CHARS].rstrip(),
            "```",
            "</details>",
        ]
    lines += [
        "",
        "## Consumers",
        "",
        "Pin the tag's source tarball and verify `source/json/manifest.json` and "
        "`source/sqldump/manifest.json` (e.g. measurand-flask-app: "
        f"`python scripts/fetch_resources.py update m-layer {tag}`).",
    ]
    return "\n".join(lines) + "\n"


def write_bundle(
    target: Path,
    root: Path,
    prefix: str,
    members: list[Path],
    mtime: int,
) -> None:
    """Deterministic .tar.gz: sorted entries, fixed owner/mode/mtime, no gzip timestamp."""
    # (archive name, file); relative members keep their path, absolute ones go in by directory name.
    entries: list[tuple[str, Path]] = []
    for member in members:
        path = member if member.is_absolute() else root / member
        arc_base = Path(member.name) if member.is_absolute() else member
        if path.is_dir():
            entries += [
                ((arc_base / f.relative_to(path)).as_posix(), f)
                for f in path.rglob("*")
                if f.is_file()
            ]
        elif path.is_file():
            entries.append((arc_base.as_posix(), path))

    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for arcname, path in sorted(entries):
            info = tarfile.TarInfo(f"{prefix}/{arcname}")
            info.size = path.stat().st_size
            info.mtime = mtime
            info.mode = 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            with path.open("rb") as fh:
                tar.addfile(info, fh)

    with target.open("wb") as out, gzip.GzipFile(
        filename="", mode="wb", fileobj=out, mtime=0
    ) as gz:
        gz.write(raw.getvalue())


def build_release(
    tag: str,
    *,
    root: Path = Path("."),
    dist: Path = Path("dist"),
    reports: Path = Path("reports"),
    audit_exit_code: str | None = None,
    mtime: int = 0,
) -> ReleaseArtefacts:
    dist.mkdir(parents=True, exist_ok=True)
    name = f"m-layer-data-{tag}"

    reports = reports if reports.is_absolute() else root / reports
    audit_txt = reports / "mlayer_source_audit.txt"
    notes = dist / "release_notes.md"
    notes.write_text(
        build_notes(
            tag,
            root,
            audit_text=audit_txt.read_text(encoding="utf-8") if audit_txt.is_file() else None,
            audit_exit_code=audit_exit_code,
        ),
        encoding="utf-8",
    )

    bundle = dist / f"{name}.tar.gz"
    write_bundle(bundle, root, name, [Path("source"), reports], mtime)
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
    checksum = dist / f"{name}.tar.gz.sha256"
    checksum.write_text(f"{digest}  {bundle.name}\n", encoding="utf-8")

    manifests = []
    for src, dst in ((JSON_MANIFEST, "json-manifest.json"), (SQLDUMP_MANIFEST, "sqldump-manifest.json")):
        shutil.copyfile(root / src, dist / dst)
        manifests.append(dist / dst)
    audit_json = reports / "mlayer_source_audit.json"
    if audit_json.is_file():
        shutil.copyfile(audit_json, dist / audit_json.name)
        manifests.append(dist / audit_json.name)

    return ReleaseArtefacts(bundle=bundle, checksum=checksum, notes=notes, manifests=manifests)
