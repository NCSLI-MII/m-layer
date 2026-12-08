"""Unit tests for the SQL dump parser and association comparisons."""

from __future__ import annotations

from pathlib import Path

from tools.mlayer_source_auditor import MlayerSourceAuditor, PgDumpCopyParser

DUMP = """\
-- Dumped from database version 17.4
-- Dumped by pg_dump version 17.4
CREATE TABLE public.quantity (id character varying(100) NOT NULL);
COPY public.quantity (id, ml_name, name, symbol, sources, alternative_names, alternative_symbols) FROM stdin;
QU1\tqu_energy\tenergy\t\\N\t{https://si-digital-framework.org/quantities/ENGY}\t{}\t{}
QU2\tqu_work\twork\t\\N\t{}\t{}\t{}
\\.
COPY public.aspect_quantity (aspect_id, quantity_id) FROM stdin;
AS16\tQU1
AS16\tQU2
\\.
COPY public.prefix (id, ml_name, name, symbol, numerator, denominator, sources) FROM stdin;
\\.
"""


def write_dump(tmp_path: Path) -> Path:
    path = tmp_path / "m_layer.dmp"
    path.write_text(DUMP, encoding="utf-8")
    return path


def test_parser_reads_copy_blocks(tmp_path: Path) -> None:
    tables = PgDumpCopyParser(tolerant=False).parse(write_dump(tmp_path))
    assert len(tables["quantity"]) == 2
    assert tables["quantity"][0]["symbol"] is None
    assert tables["aspect_quantity"] == [
        {"aspect_id": "AS16", "quantity_id": "QU1"},
        {"aspect_id": "AS16", "quantity_id": "QU2"},
    ]
    assert tables["prefix"] == []


def test_association_comparison(tmp_path: Path) -> None:
    auditor = MlayerSourceAuditor()
    sql = PgDumpCopyParser(tolerant=False).parse(write_dump(tmp_path))
    json_collections = {
        "aspectquantities": [
            {"aspect_id": "AS16", "quantity_id": "QU1"},
            {"aspect_id": "AS17", "quantity_id": "QU9"},
        ],
        "aspectscales": [],
    }
    by_name = {
        c.name: c
        for c in auditor.compare_association_keys_for_sources(
            sql_tables=sql, json_collections=json_collections
        )
    }
    aq = by_name["keys:aspect_quantity~aspectquantities"]
    assert (aq.sql_count, aq.json_count, aq.common_count) == (2, 2, 1)
    assert aq.only_sql_count == 1 and aq.only_json_count == 1
    assert "keys:aspect_scale~aspectscales" in by_name
