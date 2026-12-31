# SPDX-License-Identifier: MIT
"""Compare the public Yeastar Appliance phone PnP inventory with local profiles."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent
INVENTORY = ROOT / "provenance" / "yeastar-pnp.csv"
SOURCE = (
    "https://help.yeastar.com/en/p-series-appliance-edition/"
    "administrator-guide/auto-provisioning-supported-devices.html"
)


class Device(NamedTuple):
    vendor: str
    model: str
    phone_firmware: str
    pbx_firmware: str

    def variants(self) -> list[str]:
        """Expand alternative models and named kits without assigning a base's profile."""
        return [s.strip() for s in re.split(r"[/(),]", self.model) if s.strip()]


def _version(text: str) -> str:
    version = text.removesuffix(" or later")
    if not re.fullmatch(r"[a-zA-Z0-9./-]+", version) or not re.search(r"\d", version):
        raise ValueError(f"Unrecognized firmware requirement {text!r}")
    return version if text == version else ">=" + version


class _PhoneTables(HTMLParser):
    """Keep the phone headings, device facts and explicit PnP method only."""

    def __init__(self) -> None:
        super().__init__()
        self.devices: list[Device] = []
        self.vendor = ""
        self.cell = ""
        self.parts: list[str] = []
        self.row: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in {"h2", "td"}:
            self.cell = tag
            self.parts = []
        elif tag == "tr":
            self.row = []

    def handle_data(self, data):
        if self.cell:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == self.cell:
            value = " ".join(" ".join(self.parts).split())
            self.cell = ""
            if tag == "h2":
                self.vendor = value.removesuffix(" phones") if value.endswith(" phones") else ""
            else:
                self.row.append(value)
        elif tag == "section":
            self.vendor = ""
        elif tag == "tr" and self.vendor and self.row:
            model, phone, pbx, methods = self.row
            if "PnP" in methods.split():
                self.devices.append(Device(self.vendor, model, _version(phone), _version(pbx)))


def parse_devices(html: str) -> list[Device]:
    parser = _PhoneTables()
    parser.feed(html)
    parser.close()
    if not parser.devices:
        raise ValueError("No phone PnP records found")
    return parser.devices


def read_inventory() -> list[Device]:
    with INVENTORY.open(encoding="utf-8", newline="") as stream:
        return [Device(**row) for row in csv.DictReader(stream)]


def _key(vendor: str, model: str) -> tuple[str, str]:
    vendor, model = vendor.casefold(), model.casefold()
    if vendor == "yealink":
        model = model.removeprefix("sip-")
    if vendor == "snom" and model == "pa1+":
        model = "pa1plus"
    return vendor, re.sub(r"[- _]", "", model)


def coverage(devices: list[Device], profiles: list[dict]):
    """Match exact catalog model names. Never infer support from a family or a prefix."""
    catalog = {}
    for profile in profiles:
        key = _key(profile["vendor"], profile["model"])
        if key in catalog:
            raise ValueError(f"Ambiguous catalog model {key}")
        catalog[key] = profile
    seen = set()
    for device in devices:
        for variant in device.variants():
            key = _key(device.vendor, variant)
            if key in seen:
                raise ValueError(f"Duplicate phone model {key}")
            seen.add(key)
            profile = catalog.get(key)
            if profile is None:
                yield device, variant, "missing", ""
            else:
                bundle = profile.get("bundle")
                ready = (
                    profile["status"] != "imported" and bundle and (ROOT / bundle["path"]).is_file()
                )
                yield device, variant, "installable" if ready else "imported", profile["id"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--refresh", action="store_true", help="Download and update the phone list")
    source.add_argument("--html", type=Path, help="Update from a saved public page offline")
    parser.add_argument("--csv", action="store_true", help="Print coverage for every variant")
    args = parser.parse_args()
    if args.refresh:
        with urlopen(SOURCE, timeout=30) as response:
            devices = parse_devices(response.read().decode("utf-8"))
    elif args.html:
        devices = parse_devices(args.html.read_text(encoding="utf-8"))
    else:
        devices = read_inventory()
    if args.refresh or args.html:
        # A vendor joins the list after a review, not because the page added it.
        reviewed = {device.vendor for device in read_inventory()}
        if unlisted := sorted({device.vendor for device in devices} - reviewed):
            print("Not in the reviewed list: " + ", ".join(unlisted), file=sys.stderr)
        devices = [device for device in devices if device.vendor in reviewed]
    profiles = json.loads((ROOT / "manifest.json").read_text())["profiles"]
    matches = list(coverage(devices, profiles))
    if args.refresh or args.html:
        with INVENTORY.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(Device._fields)
            writer.writerows(devices)
    if args.csv:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow((*Device._fields, "variant", "coverage", "profile"))
        for device, variant, state, profile in matches:
            writer.writerow((*device, variant, state, profile))
    else:
        print(
            f"{len(devices)} rows, {len({d.vendor for d in devices})} vendors, {len(matches)} variants"
        )
        print(json.dumps(Counter(row[2] for row in matches), sort_keys=True))


if __name__ == "__main__":
    main()
