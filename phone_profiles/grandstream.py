# SPDX-License-Identifier: MIT
"""Verify the reviewed Grandstream first-line parameter maps without copying vendor files."""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from hashlib import sha256
from pathlib import Path

ARCHIVE = "https://www.grandstream.com/hubfs/Support%20Tools/config-template-12152026.zip"
ARCHIVE_HASH = "d0870f59584fb8893c8ee5498c2f7059aba15ae7718542486a31b4da09d2448f"
SOURCES = (
    "https://www.grandstream.com/support/tools",
    "https://documentation.grandstream.com/knowledge-base/zero-config-guide/",
    "https://documentation.grandstream.com/wp-content/uploads/2026/03/SIP-Device-Provisioning-Guide.pdf",
)

# Map each reviewed model to the actual parameter table. Family names are
# explicit manual profiles. They do not match arbitrary suffixes at runtime.
TABLES = {
    "gac2500_config_1.0.3.51.txt": ("phone", "gac2500"),
    "gac2570_config_1.0.3.38.txt": ("phone", "gac2570"),
    "ghp6xx_config_1.0.1.101.txt": (
        "phone",
        "ghp610 ghp610w ghp611 ghp611w ghp620 ghp620w ghp621 ghp621w ghp6xx",
    ),
    "ghp63x_config_1.0.1.52.txt": ("phone", "ghp630 ghp630w ghp631 ghp631w"),
    "grp260x_config_1.0.7.74.txt": (
        "phone",
        "grp2601 grp2601p grp2601w grp2602 grp2602p grp2602w grp2602g grp2603 grp2603p grp2604 grp2604p",
    ),
    "grp26xx_config_1.0.15.23.txt": (
        "phone",
        "grp2610 grp2611g grp2612p grp2612g grp2613w grp2624 grp2634 grp2636 grp2650 grp2670 grp261x grp26xx",
    ),
    "gxp110x_config_1.0.8.6.txt": ("phone", "gxp1100 gxp1105 gxp110x"),
    "gxp116x_config_1.0.8.9.txt": ("phone", "gxp1160 gxp1165"),
    "gxp140x_config_1.0.8.9.txt": ("phone", "gxp1400 gxp1405 gxp140x"),
    "gxp1450_config_1.0.8.9.txt": ("phone", "gxp1450"),
    "gxp16xx_config_1.0.9.4.txt": (
        "phone",
        "gxp1610 gxp1610p gxp1615 gxp1620 gxp1625 gxp1628 gxp1630 gxp16xx",
    ),
    "gxp17xx_config_1.0.1.133.txt": ("phone", "gxp1760 gxp1760w gxp1780 gxp1782"),
    "gxp21xx_config_1.0.8.6.txt": ("phone", "gxp2110 gxp2120"),
    "gxv3240_config_1.0.3.227.txt": ("phone", "gxv3240"),
    "gxv3275_config_1.0.3.227.txt": ("phone", "gxv3275"),
    "gxv33xx_config.txt": ("phone", "gxv3350 gxv3370 gxv3380"),
    "gxv34x0_config_1.0.5.47.txt": ("phone", "gxv3450 gxv3470 gxv3480"),
    "ht502_config_1.0.16.2.txt": ("fxs", "ht502"),
    "ht503_config_1.0.16.3.txt": ("fxs", "ht503"),
    "ht701_ht702_config_1.0.10.3.txt": ("fxs", "ht701 ht702"),
    "ht704_config_1.0.10.3.txt": ("shared", "ht704"),
    "ht80x_config_1.0.65.5.txt": ("fxs", "ht801 ht802"),
    "ht80x_v2_config_1.0.15.7.txt": ("fxs", "ht801-v2 ht802-v2"),
    "ht813_config_1.0.19.6.txt": ("fxs", "ht813"),
    "ht81x_config_1.0.65.5.txt": ("shared", "ht812 ht814"),
    "ht818_config_1.0.65.5.txt": ("shared", "ht818"),
    "ht81x_v2_config_1.0.15.7.txt": ("shared", "ht812-v2 ht814-v2 ht818-v2"),
    "wp810_822_825_config_1.0.11.86.txt": ("phone", "wp822 wp825"),
    "wp8x6_config_1.0.3.44.txt": ("phone", "wp816 wp826 wp836 wp8x6"),
    "dp715_config_1.0.0.33.txt": ("shared", "dp715"),
    "dp75x_config_1.0.21.33.txt": ("shared", "dp750 dp752"),
    "dp755_config_1.0.3.27.txt": ("phone", "dp755"),
    "gsc3516_config_1.0.5.24.txt": ("phone", "gsc3516"),
    "gsc3518hs_config_1.0.1.17.txt": ("phone", "gsc3518hs"),
}
MODELS = {
    model: (table, layout)
    for table, (layout, devices) in TABLES.items()
    for model in devices.split()
}


def parameter_ids(layout: str) -> set[int]:
    shared = {271, 31, 47, 130}
    if layout == "shared":
        return shared | {4060, 4090, 4120, 4150, 4180, 4595}
    if layout == "phone":
        return shared | {270, 35, 36, 34, 3}
    if layout == "fxs":
        return shared | {35, 36, 34, 3}
    raise ValueError(f"Unknown Grandstream layout {layout}")


def parameters(archive: Path) -> dict:
    """Keep member digests and line numbers only. Never unpack or execute an asset."""
    if sha256(archive.read_bytes()).hexdigest() != ARCHIVE_HASH:
        raise ValueError("Unexpected configuration template archive")
    tables = {}
    with zipfile.ZipFile(archive) as source:
        for name, (layout, _) in TABLES.items():
            raw = source.read("config-template/" + name)
            text = raw.decode("utf-8-sig", errors="replace")
            wanted = parameter_ids(layout)
            rows = {}
            lines = text.splitlines()
            for number, line in enumerate(lines, start=1):
                if (field := re.match(r"\s*P(\d+)\s*=", line)) and int(field[1]) in wanted:
                    rows["P" + field[1]] = number
            if len(rows) != len(wanted):
                raise ValueError(f"Missing first-line parameters in {name}")
            # Verify the meaning of the shared fields as well as their presence.
            for field, pattern in {
                "P271": r"(account|profile) activ(e|ation)",
                "P31": r"SIP registration",
                "P47": r"SIP server",
                "P130": r"0\s*[-=]\s*UDP.*1\s*[-=]\s*TCP.*2\s*[-=]\s*TLS",
            }.items():
                index = rows[field] - 1
                context = " ".join(lines[max(0, index - 9) : index])
                if not re.search(pattern, context, re.IGNORECASE):
                    raise ValueError(f"Unexpected {field} mapping in {name}")
            tables[name] = {"sha256": sha256(raw).hexdigest(), "lines": rows}
    return {"archive": ARCHIVE, "sha256": ARCHIVE_HASH, "templates": tables}


def evidence(root: Path, model: str) -> dict:
    table, layout = MODELS[model]
    data = json.loads((root / "provenance/grandstream-parameters.json").read_text())
    source = data["templates"][table]
    if (
        data["sha256"] != ARCHIVE_HASH
        or data["archive"] != ARCHIVE
        or set(source["lines"]) != {f"P{i}" for i in parameter_ids(layout)}
    ):
        raise ValueError(f"Incomplete source for Grandstream {model}")
    return {"archive": ARCHIVE, "archive_sha256": ARCHIVE_HASH, "file": table, **source}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Local copy of the documented template package")
    args = parser.parse_args()
    inventory = Path(__file__).resolve().parents[1] / "provenance/grandstream-parameters.json"
    facts = parameters(args.archive)
    if facts != json.loads(inventory.read_text()):
        raise SystemExit("Grandstream parameter inventory differs")
    print(f"Verified {len(facts['templates'])} manufacturer templates")
