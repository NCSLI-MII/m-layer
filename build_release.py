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
Command-line entry point: build release notes and the data bundle into dist/.

Run the auditor first so reports/ holds the audit output, then e.g.:

    uv run python build_release.py --tag v2.0.0-rc1 --audit-exit-code 1

Prints one asset path per line (for gh release create).
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from tools.release_bundle import build_release


def last_commit_epoch() -> int:
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%ct"], capture_output=True, text=True, check=True
        )
        return int(out.stdout.strip())
    except (OSError, subprocess.CalledProcessError, ValueError):
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--tag", required=True, help="Release tag, e.g. v2.0.0")
    parser.add_argument("--dist", type=Path, default=Path("dist"))
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    parser.add_argument("--audit-exit-code", default=None)
    args = parser.parse_args(argv)

    artefacts = build_release(
        args.tag,
        dist=args.dist,
        reports=args.reports,
        audit_exit_code=args.audit_exit_code,
        mtime=last_commit_epoch(),
    )
    for path in artefacts.assets():
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
