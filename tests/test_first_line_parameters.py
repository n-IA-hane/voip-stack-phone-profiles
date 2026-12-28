# SPDX-License-Identifier: MIT
"""Verify phone registration, device-specific settings and sparse PnP delivery."""

import json
import re
import xml.etree.ElementTree as ET
import zipfile
from hashlib import sha256

import pytest
from jinja2 import UndefinedError
from test_catalog import catalog, load_bundle, only_output, original_fragment

from phone_profiles.build import ROOT, UPSTREAM, fixture_context
from phone_profiles.grandstream import MODELS, TABLES
from phone_profiles.render import render

DIRECT_FXS = {"ht502", "ht503", "ht701", "ht702", "ht801", "ht802", "ht813", "ht801-v2", "ht802-v2"}
PROFILE_PORTS = {
    "ht704",
    "ht812",
    "ht814",
    "ht818",
    "ht812-v2",
    "ht814-v2",
    "ht818-v2",
    "dp715",
    "dp750",
    "dp752",
}


def test_pinned_grandstream_parameters_and_model_provenance():
    path = ROOT / "provenance/grandstream-parameters.json"
    assert (
        sha256(path.read_bytes()).hexdigest()
        == "2fc16e72a0db3b8e6e1db6083f858e1dea44d86c45118c66d051a95d22fd9d22"
    )
    evidence = json.loads(path.read_bytes())
    assert set(evidence["templates"]) == set(TABLES)
    assert sum(len(names.split()) for _, names in TABLES.values()) == len(MODELS) == 97
    for model, (table, _) in MODELS.items():
        with zipfile.ZipFile(ROOT / "bundles/grandstream" / (model + ".zip")) as bundle:
            facts = json.loads(bundle.read("provenance.json"))["parameters"]
        assert facts["archive_sha256"] == evidence["sha256"]
        assert facts["file"] == table
        assert facts["sha256"] == evidence["templates"][table]["sha256"]
        assert facts["lines"] == evidence["templates"][table]["lines"]
        assert all(isinstance(index, int) and index > 0 for index in facts["lines"].values())


@pytest.mark.parametrize("model", sorted(MODELS))
def test_grandstream_minimum_first_line_uses_only_the_right_parameters(model):
    profile, templates = load_bundle("grandstream/" + model)
    caps = profile["capabilities"]
    assert caps["max_lines"] == 1 and caps["key_slots"] == []
    assert caps["functions"] == ["sip_account"] and profile["managed_sections"] == ["sip_accounts"]
    assert not caps["disable_lines"] and not caps["clear_keys"]
    assert "apply" not in caps and "resync" not in caps
    context = fixture_context()
    context["keys"] = []
    first = context["lines"][0]
    first.update(
        auth_username="desk-login",
        password="fixture<&>",
        server="sip.invalid",
        port=5080,
        display_name="Desk & Café",
    )
    for code, mode in enumerate(("udp", "tcp", "tls")):
        first["transport"] = mode
        xml = ET.fromstring(only_output(profile, templates, context))
        assert xml.tag == "gs_provision" and xml.findtext("mac") == context["physical"]["mac"]
        fields = xml.find("config")
        assert fields.get("version") == "1"
        # Grandstream P-value table, first SIP registration only. On multi-port
        # devices P4150 selects the first profile and P4595 enables the first port.
        expected = {"P271": "1", "P31": "1", "P47": "sip.invalid:5080", "P130": str(code)}
        if model in PROFILE_PORTS:
            expected.update(
                P4060="fixture480",
                P4090="desk-login",
                P4120="fixture<&>",
                P4180="Desk & Café",
                P4150="0",
                P4595="1",
            )
        else:
            expected.update(P35="fixture480", P36="desk-login", P34="fixture<&>", P3="Desk & Café")
            if model not in DIRECT_FXS:
                expected["P270"] = "Desk & Café"
        assert len(fields) == len(expected)
        assert {field.tag: field.text for field in fields} == expected
    context["lines"] = []
    assert len(ET.fromstring(only_output(profile, templates, context)).find("config")) == 0


def test_every_grandstream_device_preserves_its_direct_file_and_uses_the_boot_url_for_pnp():
    context = fixture_context()
    context["keys"] = []
    mac = context["physical"]["mac"]
    for row in catalog()["profiles"]:
        if row["vendor"] != "grandstream" or not row.get("bundle"):
            continue
        profile, templates = load_bundle(row["id"])
        files = render(profile, templates, context)
        if row["model"] == "gswave":
            assert list(files) == [mac + ".xml"]
            continue
        assert profile["capabilities"]["delivery"] == {"pnp": "cfg{mac}.xml"}
        assert files["cfg" + mac + ".xml"] == files[mac + ".xml"]
        assert ET.fromstring(files[mac + ".xml"]).find(".//P183") is None


@pytest.mark.parametrize("model", ["gxp20xx", "gxv300x", "wp810", "gxp2100", "gxp17xx"])
def test_p130_is_transport_and_p183_is_never_written(model):
    profile, templates = load_bundle("grandstream/" + model)
    context = fixture_context()
    context["keys"] = []
    legacy = model in {"gxp20xx", "gxv300x"}
    for mode, value in (("udp", 0), ("tcp", 1), ("tls", 2)):
        context["lines"][0]["transport"] = mode
        if mode == "tls" and legacy:
            with pytest.raises(UndefinedError):
                render(profile, templates, context)
            continue
        root = ET.fromstring(only_output(profile, templates, context))
        assert root.findtext("./config/P130") == str(value + int(legacy))
        assert root.find("./config/P183") is None


@pytest.mark.parametrize("transport", ["udp", "tcp", "tls"])
def test_m100_kle_xml_account_matches_the_supported_base_fields(transport):
    profile, templates = load_bundle("snom/M100KLE")
    source = (UPSTREAM / "snom/M100KLE/{$mac}.xml").read_text()
    context = fixture_context()
    context["keys"] = []
    line = context["lines"][0]
    line.update(display_name="Lobby & Office", port=5075, transport=transport, expires=300)
    row = dict(
        user_id=line["username"],
        display_name=line["display_name"],
        password=line["password"],
        sip_transport=transport,
        sip_port=5075,
        register_expires=300,
        server_address=line["server"],
        enabled=True,
    )
    assert profile["capabilities"]["delivery"]["pnp"] == "{mac}.xml"
    xml = ET.fromstring(only_output(profile, templates, context))
    (account,) = xml.findall("./sip_account/idx")
    assert account.attrib == {"id": "1"}
    for item in account:
        expr = re.search(rf"<{item.tag}>(.*?)</{item.tag}>", source)[1]
        assert item.text == original_fragment(expr, {"row": row})


@pytest.mark.parametrize("transport", ["udp", "tcp", "tls"])
def test_vp59_single_server_source_fields(transport):
    profile, templates = load_bundle("yealink/vp59")
    source = (UPSTREAM / "yealink/vp59/{$mac}.cfg").read_text()
    context = fixture_context()
    context["keys"] = []
    line = context["lines"][0]
    line.update(
        display_name="Lobby", auth_username="operator", port=5075, transport=transport, expires=300
    )
    values = {
        "row": dict(
            user_id=line["username"],
            display_name="Lobby",
            label="Lobby",
            auth_id="operator",
            password=line["password"],
            line_number=1,
            sip_transport=transport,
            sip_port=5075,
            register_expires=300,
            server_address=line["server"],
        )
    }
    data = only_output(profile, templates, context)
    settings = dict(
        tuple(v.strip() for v in s.split("=", 1)) for s in data.splitlines() if "=" in s
    )
    assert settings["account.1.enable"] == "1"
    for field in (
        "user_name",
        "auth_name",
        "password",
        "display_name",
        "label",
        "sip_server.1.address",
        "sip_server.1.port",
        "sip_server.1.expires",
    ):
        prefix = "account.{$row.line_number}." + field
        expr = [s for s in source.splitlines() if s.split("=", 1)[0].strip() == prefix][-1]
        assert (
            settings["account.1." + field]
            == original_fragment(expr, values).split("=", 1)[1].strip()
        )
    mode = "\n".join(
        s
        for s in source.splitlines()
        if "}account.{$row.line_number}.sip_server.1.transport_type" in s
    )
    assert (
        settings["account.1.sip_server.1.transport_type"]
        == original_fragment(mode, values).split("=")[1].strip()
    )
