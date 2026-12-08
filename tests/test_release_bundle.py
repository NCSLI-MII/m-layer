"""The release artefacts build from the committed data and are reproducible."""

from __future__ import annotations

import tarfile
from pathlib import Path

from tools.release_bundle import build_release

ROOT = Path(__file__).resolve().parent.parent


def test_release_bundle(tmp_path: Path) -> None:
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "mlayer_source_audit.txt").write_text("audit output\n", encoding="utf-8")

    first = build_release(
        "v0.0.0-test", root=ROOT, dist=tmp_path / "a", reports=reports, audit_exit_code="1", mtime=1
    )
    second = build_release(
        "v0.0.0-test", root=ROOT, dist=tmp_path / "b", reports=reports, audit_exit_code="1", mtime=1
    )
    assert first.bundle.read_bytes() == second.bundle.read_bytes(), "bundle is not reproducible"

    with tarfile.open(first.bundle) as tar:
        names = set(tar.getnames())
    prefix = "m-layer-data-v0.0.0-test"
    for member in (
        "source/json/manifest.json",
        "source/json/quantities.json",
        "source/sqldump/m_layer.dmp",
        "source/sqldump/manifest.json",
    ):
        assert f"{prefix}/{member}" in names

    notes = first.notes.read_text(encoding="utf-8")
    assert "# M-Layer source data v0.0.0-test" in notes
    assert "upstream M-Layer **v" in notes
    assert "audit output" in notes
    assert {p.name for p in first.assets()} >= {
        f"{prefix}.tar.gz",
        f"{prefix}.tar.gz.sha256",
        "release_notes.md",
        "json-manifest.json",
        "sqldump-manifest.json",
    }
