# SPDX-License-Identifier: MIT
"""Reproduce the published PnP coverage comparison without fetching vendor pages."""

from collections import Counter
from hashlib import sha256

import pytest
from test_catalog import catalog

from phone_profiles.yeastar import INVENTORY, Device, coverage, parse_devices, read_inventory


def test_extract_only_explicit_pnp_phone_rows():
    page = """
    <section><h2>Example phones</h2><table>
    <tr><th>Model</th><th>Phone</th><th>PBX</th><th>Methods</th></tr>
    <tr><td><p>E1 / E1W</p></td><td>1.0 or later</td><td>2.0</td>
    <td><ul><li>PnP</li><li>DHCP</li></ul></td></tr>
    <tr><td>E2</td><td>1.2</td><td>2.0</td><td>UPnP</td></tr>
    <tr><td>PnP</td><td>1.3</td><td>2.0</td><td>DHCP</td></tr>
    </table></section>
    <section><h2>Example gateways</h2><table>
    <tr><td>FXS</td><td>2.0</td><td>3.0</td><td>PnP</td></tr>
    </table></section>
    """
    assert parse_devices(page) == [Device("Example", "E1 / E1W", ">=1.0", "2.0")]
    with pytest.raises(ValueError):
        parse_devices("<html>Site unavailable</html>")


def test_reviewed_appliance_phone_inventory():
    assert sha256(INVENTORY.read_bytes()).hexdigest() == (
        "82e5d8b0647ca2a8abd021bc60df1664326e3f8b18f2daba6a493f28eda04081"
    )
    devices = read_inventory()
    assert len(devices) == 462
    assert Counter(row.vendor for row in devices) == {
        "Yealink": 73,
        "Fanvil": 147,
        "Grandstream": 51,
        "Htek": 23,
        "Gigaset": 13,
        "Snom": 41,
        "Flyingvoice": 37,
        "Alcatel-Lucent Enterprise": 15,
        "Atcom": 25,
        "Tiptel": 4,
        "Dinstar": 10,
        "VTech": 6,
        "Akuvox": 8,
        "Wildix": 2,
        "Flat-Phone": 3,
        "Intelbras": 4,
    }


def test_compare_every_model_variant_with_the_local_catalog():
    rows = list(coverage(read_inventory(), catalog()["profiles"]))
    index = {(device.vendor, variant): (state, profile) for device, variant, state, profile in rows}
    assert len(index) == len(rows) == 481
    assert Counter(row[2] for row in rows) == {"installable": 207, "missing": 274}
    grandstream = [status for row, _, status, _ in rows if row.vendor == "Grandstream"]
    assert grandstream == ["installable"] * 51
    assert index["Yealink", "VP59"] == ("installable", "yealink/vp59")
    assert index["Snom", "M100 KLE"] == ("installable", "snom/M100KLE")
    by_row = {
        row: {index[row.vendor, model][0] for model in row.variants()} for row in read_inventory()
    }
    assert len(by_row) == 462
    assert sum(states == {"installable"} for states in by_row.values()) == 199
    assert {
        row.variants()[0]
        for row, states in by_row.items()
        if "installable" in states and len(states) > 1
    } == {"W60B", "W70B", "D892"}
    assert index["Fanvil", "X1S"] == ("installable", "fanvil/x1s")
    assert index["Fanvil", "X1SP"] == ("installable", "fanvil/x1sp")
    assert index["Fanvil", "X3SP"] == ("installable", "fanvil/x3sp")
    assert index["Fanvil", "V66"] == ("installable", "fanvil/v66")
    assert index["Fanvil", "V66 Pro"] == ("missing", "")
    assert index["Fanvil", "X3SP Lite"] == ("missing", "")
    assert index["Yealink", "SIP-T21P_E2"] == ("installable", "yealink/t21p-e2")
    assert index["Yealink", "SIP-T19P_E2"] == ("installable", "yealink/t19p-e2")
    assert index["Yealink", "SIP-T20P"] == ("installable", "yealink/t20p")
    assert index["Yealink", "W70B"] == ("installable", "yealink/w70b")
    assert index["Yealink", "W76P"] == ("missing", "")
    assert index["Snom", "D892"] == ("installable", "snom/D892")
    assert index["Snom", "D892M"] == ("missing", "")
    assert index["Gigaset", "Maxwell 3 PRO"] == ("installable", "gigaset/maxwell-3-pro")
    assert index["Fanvil", "V62G"] == ("installable", "fanvil/v62g")
    assert index["Fanvil", "V62G-V3"] == ("missing", "")
    assert index["Snom", "D720"] == ("missing", "")
    assert index["Snom", "PA1+"] == ("installable", "snom/PA1plus")
    assert index["Snom", "D715"] == ("installable", "snom/D715")
    assert index["Yealink", "SIP-T54W"] == ("installable", "yealink/t54w")
    assert ("Gigaset", "A540 IP") not in index
    assert ("Gigaset", "P825 IP PRO") in index
    assert ("Snom", "HD30L") in index
