# SPDX-License-Identifier: MIT
"""Guide-based first identities use the same fields as the corresponding desk series."""

from xml.etree import ElementTree as ET

import pytest
from test_catalog import load_bundle

from phone_profiles import desks
from phone_profiles.build import fixture_context
from phone_profiles.render import render


@pytest.mark.parametrize("vendor,models", [("snom", desks.SNOM), ("yealink", desks.YEALINK)])
@pytest.mark.parametrize("transport,code", [("udp", 0), ("tcp", 1), ("tls", 2)])
def test_first_identity_only(vendor, models, transport, code):
    for model in models:
        profile, templates = load_bundle(vendor + "/" + model)
        caps = profile["capabilities"]
        assert caps["max_lines"] == 1 and not caps["key_slots"] and not caps.get("resync")
        ctx = fixture_context()
        ctx["keys"] = []
        ctx["lines"][0].update(
            server="pbx.example.org",
            port=5072,
            transport=transport,
            username="desk01",
            display_name="Test & Phone",
            outbound_proxy="",
        )
        url = "https://example.org/devices/" + ctx["physical"]["mac"] + ".xml"
        if vendor == "snom":
            ctx["provisioning"] = {"url": url}
        files = render(profile, templates, ctx)
        mac = ctx["physical"]["mac"]
        if vendor == "snom":
            body = ET.fromstring(files[mac + ".xml"]).find("phone-settings")
            assert body.findtext("user_name") == "desk01"
            assert body.findtext("user_realname") == "Test & Phone"
            assert body.findtext("user_host") == "pbx.example.org:5072"
            assert body.findtext("user_outbound") == f"pbx.example.org:5072;transport={transport}"
            assert body.findtext("setting_server") == url
            assert all(item.get("idx") == "1" for item in body if item.tag != "setting_server")
        else:
            data = files[mac + ".cfg"].decode().splitlines()
            assert data[0] == "#!version:1.0.0.1"
            fields = dict(line.split(" = ", 1) for line in data if " = " in line)
            assert all(name.startswith("account.1.") for name in fields)
            assert fields["account.1.sip_server.1.address"] == "pbx.example.org"
            assert fields["account.1.sip_server.1.port"] == "5072"
            assert fields["account.1.sip_server.1.transport_type"] == str(code)
            assert fields["account.1.user_name"] == "desk01"
