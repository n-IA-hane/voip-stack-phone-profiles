# SPDX-License-Identifier: MIT
"""Verify sparse SIP fields against the retained, model-specific source expressions."""

import re
import xml.etree.ElementTree as ET

import pytest
from test_catalog import load_bundle, only_output, original_fragment

from phone_profiles.build import UPSTREAM, fixture_context

SNOM = (
    "D120 D315 D345 D375 D385 D712 D715 D717 D725 D735 D745 D765 D785 D812 D815 D862 "
    "D865 PA1 PA1plus"
).split()
YEALINK = (
    "ax83h ax86r cp920 cp925 cp960 cp965 t31w t34w t44w t48u t54w t58v t58w t73u t73w "
    "t74u t74w t77u t85w t87w t88v t88w"
).split()


@pytest.fixture(params=["udp", "tcp", "tls"])
def line(request):
    context = fixture_context()
    context["keys"] = []
    current = context["lines"][0]
    current.update(display_name="Desk & Lobby", port=5075, transport=request.param, expires=300)
    row = {
        "enabled": True,
        "user_id": current["username"],
        "auth_id": current["username"],
        "display_name": current["display_name"],
        "label": current["display_name"],
        "password": current["password"],
        "server_address": current["server"],
        "sip_port": current["port"],
        "sip_transport": request.param,
        "register_expires": current["expires"],
        "line_number": 1,
        "outbound_proxy": "",
        "outbound_proxy_primary": "",
        "outbound_proxy_secondary": "",
    }
    return context, {"row": row, "account": {1: row}}


@pytest.mark.parametrize("model", SNOM)
def test_snom_first_identity_and_settings_file_preserve_other_keys(line, model):
    context, source_values = line
    identity = "snom/" + model
    extension = "cfg" if model.startswith("PA") else "xml"
    source = (UPSTREAM / identity / ("{$mac}." + extension)).read_text()
    profile, templates = load_bundle(identity)
    path = "{mac}." + extension
    url = "https://pbx.invalid/" + path.format(mac=context["physical"]["mac"])
    context["provisioning"] = {"url": url}
    assert profile["capabilities"]["delivery"]["pnp"] == path
    assert profile["capabilities"]["key_slots"] == []
    xml = ET.fromstring(only_output(profile, templates, context))
    assert xml.find("functionKeys") is None
    settings = xml.find("phone-settings")
    assert settings.findtext("setting_server") == url
    for field in ("active", "realname", "name", "pass", "host", "expiry", "outbound"):
        tag = "user_" + field
        fragment = re.search(rf"<{tag} [^>]+>(.*?)</{tag}>", source)[1]
        # The upstream desktop template separates two servers with a comma.
        expected = original_fragment(fragment, source_values).rstrip(",")
        (actual,) = settings.findall(tag)
        assert actual.get("idx") == "1" and actual.text == expected


@pytest.mark.parametrize("model", YEALINK)
def test_yealink_account_index_and_registrar_port_match_the_selected_model(line, model):
    context, values = line
    identity = "yealink/" + model
    source = (UPSTREAM / identity / "{$mac}.cfg").read_text()
    profile, templates = load_bundle(identity)
    output = only_output(profile, templates, context)
    config = dict(
        tuple(v.strip() for v in s.split("=", 1)) for s in output.splitlines() if "=" in s
    )
    port = "sip_server_port" if model in {"t44w", "t48u"} else "sip_server.1.port"
    for field in (
        "auth_name",
        "password",
        "display_name",
        "user_name",
        "sip_server.1.address",
        port,
        "sip_server.1.expires",
    ):
        prefix = "account.{$row.line_number}." + field
        # No secondary registrar in this fixture. Use the single-server branch.
        original = [s for s in source.splitlines() if s.split("=", 1)[0].strip() == prefix][-1]
        key, value = original_fragment(original, values).split("=", 1)
        assert config[key.strip()] == value.strip()
    indexed = "\n".join(
        s
        for s in source.splitlines()
        if "account.{$row.line_number}.sip_server.1.transport_type" in s
    )
    key, value = original_fragment(indexed, values).split("=")
    assert config[key.strip()] == value.strip()
    assert "account.2." not in output


@pytest.mark.parametrize("model", ["t19p", "t20p", "t22p", "t26p", "t28p"])
def test_yealink_first_line_uses_original_flat_registrar_fields(line, model):
    context, values = line
    identity = "yealink/" + model
    source = (UPSTREAM / identity / "{$mac}.cfg").read_text()
    profile, templates = load_bundle(identity)
    assert profile["capabilities"]["key_slots"] == []
    output = only_output(profile, templates, context)
    config = dict(
        tuple(v.strip() for v in s.split("=", 1)) for s in output.splitlines() if "=" in s
    )
    for field in (
        "user_name",
        "auth_name",
        "password",
        "sip_server_host",
        "sip_server_port",
        "expires",
    ):
        key = "account.1." + field
        original = [s for s in source.splitlines() if s.split("=", 1)[0].strip() == key][-1]
        assert config[key] == original_fragment(original, values).split("=", 1)[1].strip()
    conditions = "\n".join(s for s in source.splitlines() if "}account.1.transport =" in s)
    assert (
        config["account.1.transport"] == original_fragment(conditions, values).split("=")[1].strip()
    )
    assert "account.2." not in output
