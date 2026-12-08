"""
Release checks: the manifests must describe exactly the files they ship with.

measurand-flask-app's scripts/fetch_resources.py verifies every
``collections.<name>.file`` / ``.sha256`` entry of each pinned manifest; a
mismatch here would break its re-pin, so it fails here first.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from tools.mlayer_api_extractor import MLayerApiExtractConfig
from tools.mlayer_source_auditor import JsonSourceParser
from tools.sqldump_manifest import build_manifest, render

ROOT = Path(__file__).resolve().parent.parent
JSON_DIR = ROOT / "source" / "json"
SQLDUMP_DIR = ROOT / "source" / "sqldump"
MANIFESTS = [JSON_DIR / "manifest.json", SQLDUMP_DIR / "manifest.json"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("manifest_path", MANIFESTS, ids=lambda p: str(p.relative_to(ROOT)))
def test_manifest_files_match_sha256(manifest_path: Path) -> None:
    """Same check as fetch_resources.verify_tree in measurand-flask-app."""
    assert manifest_path.is_file(), f"missing {manifest_path.relative_to(ROOT)}"
    collections = load(manifest_path).get("collections", {})
    assert collections, "manifest lists no collections"
    for name, item in collections.items():
        path = manifest_path.parent / item["file"]
        assert path.is_file(), f"{name}: missing {path.relative_to(ROOT)}"
        assert sha256(path) == item["sha256"], f"{name}: sha256 mismatch for {item['file']}"


def test_json_dir_has_no_unlisted_files() -> None:
    listed = {item["file"] for item in load(JSON_DIR / "manifest.json")["collections"].values()}
    present = {p.name for p in JSON_DIR.glob("*.json")} - {"manifest.json"}
    assert present == listed, f"unlisted: {sorted(present - listed)}, missing: {sorted(listed - present)}"


def test_collection_lists_agree() -> None:
    """Extractor, auditor and the committed JSON manifest name the same collections."""
    extractor = {c.name: c.output_file for c in MLayerApiExtractConfig().collection_configs}
    auditor = dict(JsonSourceParser.DEFAULT_COLLECTION_FILES)
    manifest = {
        name: item["file"]
        for name, item in load(JSON_DIR / "manifest.json")["collections"].items()
    }
    assert extractor == auditor
    assert extractor == manifest
    assert "prefixes" not in extractor


def test_sqldump_manifest_is_current() -> None:
    """Regenerating the dump manifest must be a no-op (run write_sqldump_manifest.py)."""
    manifest_path = SQLDUMP_DIR / "manifest.json"
    current = load(manifest_path)
    rebuilt = build_manifest(SQLDUMP_DIR / "m_layer.dmp", previous=current)
    assert render(rebuilt) == manifest_path.read_text(encoding="utf-8")
    assert current["source"]["upstream_version"], "upstream_version not recorded"
