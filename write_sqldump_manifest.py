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
Command-line entry point: write source/sqldump/manifest.json for the SQL dump.

Typical use after copying a new upstream dump into place:

    uv run python write_sqldump_manifest.py --source-filename m_layer_v5.114.dmp
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tools.sqldump_manifest import write_manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument(
        "--dump", type=Path, default=Path("./source/sqldump/m_layer.dmp"),
        help="SQL dump to describe. Default: ./source/sqldump/m_layer.dmp",
    )
    parser.add_argument(
        "--manifest", type=Path, default=None,
        help="Manifest path. Default: <dump dir>/manifest.json",
    )
    parser.add_argument(
        "--source-filename", default=None,
        help="Upstream file name of the dump (e.g. m_layer_v5.114.dmp); the upstream "
             "version is parsed from it. Kept from the existing manifest if the dump is unchanged.",
    )
    parser.add_argument(
        "--upstream-version", default=None,
        help="Upstream M-Layer version, if it cannot be parsed from --source-filename.",
    )
    args = parser.parse_args(argv)

    manifest_path = args.manifest or args.dump.parent / "manifest.json"
    manifest, changed = write_manifest(
        args.dump,
        manifest_path,
        source_filename=args.source_filename,
        upstream_version=args.upstream_version,
    )
    item = manifest["collections"]["m_layer"]
    print(f"{'wrote' if changed else 'unchanged'} {manifest_path}")
    print(json.dumps({"source": manifest["source"], "sha256": item["sha256"],
                      "tables": item["tables"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
