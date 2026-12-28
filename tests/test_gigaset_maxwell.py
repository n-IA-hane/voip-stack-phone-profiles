# SPDX-License-Identifier: MIT
"""Check the first SIP account and the one phone-wide transport setting on Maxwell desks."""

from xml.etree import ElementTree as ET

import pytest
from jinja2 import UndefinedError
from test_catalog import load_bundle

from phone_profiles import gigaset
from phone_profiles.build import fixture_context
from phone_profiles.render import render
from phone_profiles.yeastar import read_inventory

SCOPES = {
    "maxwell-basic-pro": "MaxwellBasic",
    "maxwell-2-pro": "Maxwell2",
    "maxwell-3-pro": "Maxwell3",
    "maxwell-4-pro": "Maxwell4",
}


def test_only_documented_maxwell_scopes_are_accepted():
    reviewed = {
        device.model.lower().replace(" ", "-")
        for device in read_inventory()
        if device.vendor == "Gigaset" and device.model.startswith("Maxwell ")
    }
    assert reviewed == gigaset.MODELS == SCOPES.keys()
    for model in ("a540-ip", "n610-ip-pro", "maxwell", "maxwell-3", "maxwell-3-pro-extra"):
        with pytest.raises(ValueError):
            gigaset.evidence(model)


def _document(profile, templates, context):
    files = render(profile, templates, context)
    assert list(files) == [context["physical"]["mac"] + ".xml"]
    root = ET.fromstring(next(iter(files.values())))
    assert root.tag == "provisioning" and root.attrib == {"version": "1.1"}
    (nvm,) = root
    assert nvm.tag == "nvm" and not nvm.attrib
    assert all(
        item.tag == "param" and set(item.attrib) == {"name", "value"} and not len(item)
        for item in nvm
    )
    fields = {item.attrib["name"]: item.attrib["value"] for item in nvm}
    assert len(fields) == len(nvm)
    return fields


@pytest.mark.parametrize("model", sorted(SCOPES))
def test_exact_scope_delivery_and_sparse_account_controls(model):
    profile, templates = load_bundle("gigaset/" + model)
    caps = profile["capabilities"]
    assert caps["capability_basis"] == "vendor_documentation"
    assert caps["evidence"] == gigaset.evidence(model)
    assert caps["evidence"][0].endswith(f"scopes/gigaset-{SCOPES[model]}.ini#L3-L9")
    assert caps["delivery"] == dict.fromkeys(("manual", "dhcp", "pnp"), "{mac}.xml")
    assert caps["accept_uppercase_mac"] is True
    assert profile["managed_sections"] == ["sip_accounts"]
    assert caps["max_lines"] == 1 and caps["functions"] == ["sip_account"]
    assert not caps["key_slots"] and not caps["disable_lines"] and not caps["clear_keys"]
    assert not {"apply", "resync"} & caps.keys()
    assert not profile["qualification"]["physical"]
    context = fixture_context()
    with pytest.raises(ValueError):
        render(profile, templates, context)
    context["keys"] = []
    context["lines"][0]["slot"] = 2
    with pytest.raises(ValueError):
        render(profile, templates, context)
    context["lines"] = []
    assert _document(profile, templates, context) == {}
    context["retired"] = {"lines": ["1"]}
    with pytest.raises(ValueError):
        render(profile, templates, context)


@pytest.mark.parametrize("model", sorted(SCOPES))
@pytest.mark.parametrize("transport,code", [("udp", "1"), ("tcp", "2")])
def test_sip_transport_is_global_but_only_account_zero_is_configured(model, transport, code):
    profile, templates = load_bundle("gigaset/" + model)
    context = fixture_context()
    context["physical"]["mac"] = "02fabcef7788"
    context["keys"] = []
    context["lines"][0].update(
        transport=transport,
        username="desk01",
        auth_username="operator",
        password='fixture<&"sparse>',
        display_name='Test & "Café"',
        server="pbx.invalid",
        port=5075,
    )
    # Gigaset Maxwell 3 / Basic partner guide, pages 23 and 49. The global
    # network protocol can affect other accounts. Do not select a default line.
    assert _document(profile, templates, context) == {
        "SIP.TransportProtocol": code,
        "SIP.Account.0.Active": "1",
        "SIP.Account.0.AccountName": "desk01",
        "SIP.Account.0.Username": "desk01",
        "SIP.Account.0.AuthName": "operator",
        "SIP.Account.0.AuthPassword": 'fixture<&"sparse>',
        "SIP.Account.0.DisplayName": 'Test & "Café"',
        "SIP.Account.0.Domain": "pbx.invalid",
        "SIP.Account.0.ProxyServer.Address": "pbx.invalid",
        "SIP.Account.0.ProxyServer.Port": "5075",
        "SIP.Account.0.RegistrationServer.Address": "pbx.invalid",
        "SIP.Account.0.RegistrationServer.Port": "5075",
    }


@pytest.mark.parametrize("model", sorted(SCOPES))
def test_maxwell_uses_normalized_defaults_and_rejects_unmapped_tls(model):
    profile, templates = load_bundle("gigaset/" + model)
    context = fixture_context()
    context["keys"] = []
    params = _document(profile, templates, context)
    assert params["SIP.Account.0.AuthName"] == context["lines"][0]["username"]
    assert params["SIP.Account.0.DisplayName"] == context["physical"]["name"]
    context["lines"][0]["transport"] = "tls"
    with pytest.raises(UndefinedError):
        render(profile, templates, context)
