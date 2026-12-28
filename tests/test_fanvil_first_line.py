# SPDX-License-Identifier: MIT
"""First-line oracles from Fanvil field tables and the pinned model-specific stanzas."""

import json
import re
import xml.etree.ElementTree as ET
import zipfile

import pytest
from test_catalog import catalog, load_bundle, original_fragment

from phone_profiles.build import ROOT, UPSTREAM, fixture_context
from phone_profiles.fanvil import first_line_source, validate_ispec
from phone_profiles.render import render
from phone_profiles.smarty import UnsupportedSmarty

ISPEC = {"h3", "i12", "i20s", "x2", "x3s"}
XH = {"h2u", "h3w", "h5w", "h6w", "v66", "x210i"}
LEGACY = {"h5", "i30", "x2p", "x3g", "x3sp", "x4", "x4g"}
MODERN = {"x7c", "w611w"}
MODELS = sorted(ISPEC | XH | LEGACY | MODERN)


def test_guide_models_have_their_own_evidence_and_no_fake_upstream():
    extra = {
        p["model"]: p
        for p in catalog()["profiles"]
        if p["vendor"] == "fanvil" and "source_commit" not in p
    }
    assert set(extra) == ISPEC | XH
    for model, item in extra.items():
        sources = item["capabilities"]["evidence"]
        assert item["capabilities"]["capability_basis"] == "vendor_documentation"
        assert all(url.startswith("https://") for url in sources)
        assert sources[0].endswith("#page=7")
        if model in ISPEC:
            assert "Fanvil-ISPEC" in sources[0]
            assert any("fanvil.com/" in url for url in sources)
        else:
            assert "Fanvil-X-H" in sources[0]
            assert any(url.endswith("#page=61") for url in sources)


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("transport", ["udp", "tcp", "tls"])
def test_fanvil_sip1_only(model, transport):
    profile, templates = load_bundle("fanvil/" + model)
    caps = profile["capabilities"]
    assert profile["managed_sections"] == ["sip_accounts"]
    assert not profile["qualification"]["physical"]
    assert caps["functions"] == ["sip_account"] and caps["max_lines"] == 1
    assert not caps["key_slots"] and not caps["clear_keys"] and not caps["disable_lines"]
    assert not {"apply", "resync", "line_mailbox"} & caps.keys()
    context = fixture_context()
    context["keys"] = []
    line = context["lines"][0]
    line.update(
        auth_username="operator",
        display_name="Test & Café",
        server="pbx.invalid",
        port=5075,
        expires=300,
        transport=transport,
        password="synthetic <&> value",
    )
    outputs = render(profile, templates, context)
    data = outputs["020000000001.cfg"]
    if model == "w611w":
        assert outputs["020000000001.xml"] == data
    else:
        assert len(outputs) == 1
    code = {"udp": "0", "tcp": "1", "tls": "3" if model in MODERN else "2"}[transport]
    wanted = {
        "Phone Number": "operator" if model == "i30" else "fixture480",
        "Display Name": "Test & Café",
        "Register Addr": "pbx.invalid",
        "Register Port": "5075",
        "Register User": "fixture480" if model == "w611w" else "operator",
        "Register Pswd": "synthetic <&> value",
        "Register TTL": "300",
        "Enable Reg": "1",
        "Transport": code,
    }
    if model in ISPEC:
        assert data[:64] == b"<<VOIP CONFIG FILE>>Version:2.0002" + b" " * 28 + b"\r\n"
        rows = data.decode().split("\r\n")
        assert rows[1:3] == ["<SIP CONFIG MODULE>", "--SIP Line List--  :"]
        assert rows[-2:] == ["<<END OF FILE>>", ""]
        assert rows[3:-2] == [f"SIP1 {field:<14}:{value}" for field, value in wanted.items()]
        return
    root = ET.fromstring(data)
    if model in MODERN:
        assert root.tag == "sysConf" and root.findtext("Version") == "2.0000000000"
        (node,) = root.findall("./sip/line")
        assert node.attrib == {"index": "1"}
        expected = {key.replace(" ", ""): value for key, value in wanted.items()}
    else:
        assert root.tag == "VOIP_CONFIG_FILE" and root.findtext("version") == "2.0002"
        (node,) = root.findall("./SIP_CONFIG_MODULE/SIP_Line_List/SIP_Line_List_Entry")
        expected = {key.replace(" ", "_"): value for key, value in wanted.items()}
        expected["ID"] = "SIP1"
    assert len(node) == len(expected)
    assert {item.tag: item.text for item in node} == expected


@pytest.mark.parametrize("model", sorted(LEGACY | MODERN))
def test_retained_fanvil_registration_matches_model_expressions(model):
    identity = "fanvil/" + model
    profile, templates = load_bundle(identity)
    (path,) = (UPSTREAM / identity).glob("{$mac}.*")
    source = path.read_text()
    stanza = first_line_source(model, source)
    with zipfile.ZipFile(ROOT / "bundles" / (identity + ".zip")) as bundle:
        assert json.loads(bundle.read("provenance.json"))["source_scope"] == "first_sip_line"
        assert "source/first-line.jinja2" in bundle.namelist()
        assert "source/full-conversion.jinja2" not in bundle.namelist()
    context = fixture_context()
    context["keys"] = []
    line = context["lines"][0]
    line.update(auth_username="fixture-auth", display_name="Reception", port=5090, expires=300)
    legacy = dict(
        user_id=line["username"],
        display_name=line["display_name"],
        auth_id=line["auth_username"],
        password=line["password"],
        server_address=line["server"],
        sip_port=5090,
        register_expires=300,
        enabled="true",
        line_number=1,
        sip_transport="udp",
    )
    values = {"account": {1: legacy}, "row": legacy, "user_password_1": line["password"]}
    values.update({key + "_1": value for key, value in legacy.items()})
    root = ET.fromstring(render(profile, templates, context)["020000000001.cfg"])
    node = root.find(
        "./sip/line" if model in MODERN else "./SIP_CONFIG_MODULE/SIP_Line_List/SIP_Line_List_Entry"
    )
    for field in node:
        if field.tag == "Transport":
            continue
        expr = re.search(rf"<{field.tag}>(.*?)</{field.tag}>", stanza)[1]
        assert field.text == original_fragment(expr, values)
    transport_lines = "\n".join(line for line in stanza.splitlines() if "<Transport>" in line)
    for mode in ("udp", "tcp", "tls"):
        line["transport"] = legacy["sip_transport"] = mode
        expected = ET.fromstring(original_fragment(transport_lines, values)).text
        current = ET.fromstring(render(profile, templates, context)["020000000001.cfg"])
        assert current.findtext(".//Transport") == expected
    with pytest.raises(UnsupportedSmarty):
        first_line_source(model, stanza.replace("<Transport>", ""))


@pytest.mark.parametrize("model", MODELS)
def test_unassigned_fanvil_and_unsupported_edits(model):
    profile, templates = load_bundle("fanvil/" + model)
    context = fixture_context()
    with pytest.raises(ValueError):
        render(profile, templates, context)
    context["keys"] = []
    context["lines"].append(dict(context["lines"][0], slot=2))
    with pytest.raises(ValueError):
        render(profile, templates, context)
    context["lines"] = []
    data = render(profile, templates, context)["020000000001.cfg"]
    assert b"SIP1 " not in data and b"Register" not in data and b"fixture" not in data
    if model in ISPEC:
        with pytest.raises(ValueError):
            validate_ispec(data.replace(b"\r\n", b"\n"), False)
