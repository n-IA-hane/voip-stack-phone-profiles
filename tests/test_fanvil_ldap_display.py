# SPDX-License-Identifier: MIT
"""The X3U Pro projection uses its supported LDAP display attributes."""

import re
import xml.etree.ElementTree as ET

import pytest
from test_catalog import load_bundle, only_output

from phone_profiles.build import UPSTREAM, fixture_context
from phone_profiles.render import normalized_context


def test_retained_x3upro_source_uses_cn_for_ldap_display():
    source = (UPSTREAM / "fanvil/x3u-pro/{$mac}.cfg").read_text(encoding="utf-8-sig")
    assert re.findall(r"<Displayname>(.*?)</Displayname>", source) == ["cn"] * 5


def test_x3upro_receives_the_connected_name_independently_of_ldap_or_portraits():
    profile, _ = load_bundle("fanvil/x3u-pro")
    assert profile["capabilities"]["connected_pai"] is True
    assert not profile["capabilities"].get("caller_image_png_96")


@pytest.mark.parametrize(
    "requested,expected,label",
    [
        (None, "cn", "P4"),
        ("displayName", "cn", "P4"),
        ("cn", "cn", "P4"),
        ("sn", "sn", "Patio"),
    ],
)
def test_x3upro_normalized_ldap_name_default_is_usable_by_native_parser(requested, expected, label):
    profile, templates = load_bundle("fanvil/x3u-pro")
    context = fixture_context()
    context["directory"] = {
        "ldap": {
            "host": "192.0.2.10",
            "port": 1389,
            "name_attributes": "cn sn" if requested == "sn" else "cn",
            "number_attributes": "telephonenumber mobile",
        }
    }
    if requested is not None:
        context["directory"]["ldap"]["display_attribute"] = requested
    context = normalized_context(context)
    assert context["directory"]["ldap"]["display_attribute"] == (requested or "displayName")
    root = ET.fromstring(only_output(profile, templates, context))
    attribute = root.find("./phone/ldap/Displayname").text
    assert attribute == expected
    assert (
        root.find("./phone/ldap/NameAttr").text == context["directory"]["ldap"]["name_attributes"]
    )
    assert root.find("./phone/ldap/port").text == "1389"
    directory_entry = {"cn": "P4", "sn": "Patio", "telephonenumber": "430"}
    assert directory_entry[attribute] == label
    assert directory_entry["telephonenumber"] == "430"


def test_x3u_uses_its_configured_ldap_for_lookup_in_both_call_directions():
    source = (UPSTREAM / "fanvil/x3u-pro/{$mac}.cfg").read_text(encoding="utf-8-sig")
    ldap_source = source.partition('<ldap index="1">')[2].partition("</ldap>")[0]
    profile, templates = load_bundle("fanvil/x3u-pro")
    context = fixture_context()
    context["directory"] = {"ldap": {"host": "192.0.2.10", "port": 1389}}
    root = ET.fromstring(only_output(profile, templates, context))
    for field in ("InCallSearch", "OutCallSearch"):
        assert f"<{field}>0</{field}>" in ldap_source
        assert root.findtext(f"./phone/ldap/{field}") == "1"
    assert len(root.findall("./phone/ldap")) == 1
    # Phone-wide contact image storage did not affect the native caller icon.
    assert root.find(".//SupportContactImage") is None
    assert root.find("./prop") is None
    context["directory"] = {}
    root = ET.fromstring(only_output(profile, templates, context))
    assert root.find(".//ldap") is None
