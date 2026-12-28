# From https://github.com/n-IA-hane/voip-stack-phone-profiles
# If my work has helped you, please consider a donation.
# Your support helps me maintain this project and build new ones.
# https://github.com/sponsors/n-IA-hane

# SPDX-License-Identifier: MIT
"""Build deterministic, sparse bundles from pinned local upstream sources."""

from __future__ import annotations

import json
import re
import zipfile
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from jinja2 import Environment, StrictUndefined, TemplateSyntaxError

from . import desks, fanvil, gigaset, grandstream
from .render import render
from .smarty import UnsupportedSmarty, compile_template

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = ROOT / "upstream" / "fusionpbx"
SOURCE_COMMIT = "07f0d76acd044e8a07d2f87aeb50bf59f856393b"
FUNCTIONS = ["line", "speed_dial", "blf", "queue_login", "queue_pause", "park"]
_SNOM_KEY_TYPES = "https://service.snom.com/spaces/wiki/pages/234340338/Function+Key+Types"
_SNOM_3XX = "https://service.snom.com/download/attachments/234332150/UM_snom3xx_V2.2_en.pdf"
_SNOM_IDENTITY_ONLY = {
    "D120",
    "D315",
    "D345",
    "D375",
    "D385",
    "D712",
    "D715",
    "D717",
    "D725",
    "D735",
    "D745",
    "D765",
    "D785",
    "D812",
    "D815",
    "D862",
    "D865",
    "PA1",
    "PA1plus",
}
_SNOM_KEYS = {
    "300": (6, _SNOM_3XX),
    "320": (12, _SNOM_3XX),
    "720": (18, "https://service.snom.com/download/attachments/234332150/UM_D725_720_en.pdf"),
    "820": (4, "https://service.snom.com/download/attachments/234332150/UM_snom820_v104_en.pdf"),
}
# Verified consecutive internal memory pages only. X4SG and X7A have
# inconsistent offsets after the indicated pages in the retained sources.
_FANVIL_PAGES = {
    "x210": (3, 32),
    "x4sg": (1, 6),
    "x4u": (5, 6),
    "x5s": (5, 8),
    "x5u": (5, 6),
    "x6": (5, 12),
    "x6u": (5, 12),
    "x7": (4, 29),
    "x7a": (3, 28),
}
_SNOM_RETIREMENT_EVIDENCE = [
    _SNOM_KEY_TYPES,
    "https://service.snom.com/spaces/wiki/pages/234343563/user_active",
]
_YEALINK_RETIREMENT_EVIDENCE = [
    "https://support.yealink.com/docs/sip-t42u/dss-keys/711335ef674b43e39937b51d22f7ae2d",
    "https://support.yealink.com/docs/sip-t46u/account-registration/f81ad0a1c8b04d9b943a1fd504239f67",
    "https://support-cdn.yealink.com/attachment/upload/attachment/2015-3-11/3/84f5d504-7f97-4b90-bbb2-8f0ab01dda61/Yealink_SIP-T2_Series_T4_Series_IP_Phones_Auto_Provisioning_Guide_V73_40.pdf",
]
# Only linekey.X slots. A page-switch key, programmable keys and expansion
# modules are outside this namespace. Touch screens have no inferred grid.
_YEALINK_DSS = _YEALINK_RETIREMENT_EVIDENCE[0]
_YEALINK_LEGACY = "https://www.yealink.com/upfiles/products/201709/1505282668324.pdf#page=171"
_YEALINK_KEYS = {
    model: (count, width)
    for count, width, models in (
        (2, None, "t31g"),
        (3, None, "t23g t23p t40g t40p"),
        (12, 3, "t33g"),
        (15, 5, "t41p t41s t42g t42s t42u"),
        (21, 7, "t27g t27p t43u t52s t53 t53w"),
        (27, 9, "t29g t46g t46s t46u t54s"),
        (27, None, "t56a t58a"),
        (29, None, "t48g t48s t57w"),
    )
    for model in models.split()
}
# These older models have documented slot ranges, but do not appear in
# the current DSS line key table. Leave their retirement support unchanged.
_YEALINK_RANGE_ONLY = {"t27p", "t52s", "t54s", "t56a"}
_YEALINK_FLAT = {"t19p", "t20p", "t22p", "t26p", "t28p"}
_YEALINK_FLAT_FIELDS = {
    "sip_server.1.address": "sip_server_host",
    "sip_server.1.port": "sip_server_port",
    "sip_server.1.transport_type": "transport",
    "sip_server.1.expires": "expires",
}
_YEALINK_PAGE_EVIDENCE = {
    3: "https://support.yealink.com/docs/sip-t33p-g/yealink-sip-t33g-datasheet/469b3c31217a48d1b17f5f52e6c2844a",
    5: "https://support.yealink.com/docs/sip-t42u/yealink-sip-t42u-datasheet/4fdfd06284854caab73f5259d794e6f5",
    7: "https://support.yealink.com/docs/sip-t53w/yealink-sip-t53w-datasheet/e6a51152ef524e6b9503dcc81d377eb5",
    9: "https://support.yealink.com/docs/sip-t46u/yealink-sip-t46u-datasheet/16aa3e79e97649ccb8c7b0ff0f0c0a53",
}
GRANDSTREAM_WIDTH = {
    "grp2612": 4,
    "grp2612w": 4,
    "grp2613": 6,
    "grp2614": 4,
    "grp2615": 10,
    "grp2616": 6,
    "gxp2130": 3,
    "gxp2135": 8,
    "gxp2140": 4,
    "gxp2160": 6,
    "gxp2170": 12,
}
RETIREMENT_EVIDENCE = {
    "fanvil/x3u-pro": [
        "https://www.fanvil.com/upload/files/20220518/134146j8vz.pdf",
        "https://github.com/fusionpbx/fusionpbx/blob/07f0d76acd044e8a07d2f87aeb50bf59f856393b/resources/templates/provision/fanvil/x3u-pro/%7B%24mac%7D.cfg",
    ],
    **{f"snom/{model}": _SNOM_RETIREMENT_EVIDENCE for model in ("360", "720", "7xx")},
    **{
        f"yealink/{model}": _YEALINK_RETIREMENT_EVIDENCE
        for model in ("t42u", "t43u", "t46g", "t46s", "t46u")
    },
}
NOTICE = """FusionPBX-derived phone configuration templates, Mozilla Public License 1.1.
Original Code: FusionPBX. Its project notice identifies Mark J Crane as Initial Developer.
Upstream commit: 07f0d76acd044e8a07d2f87aeb50bf59f856393b.
Original per-file license notices were absent; project-level license notice is retained.
Modifications by n-IA-hane contributors, 2026-11-11: offline Smarty conversion,
normalized context, sparse parameter projection, explicit capability limits.
Original sources, converted source and modification details are in source/ and
provenance.json in this same bundle. These templates remain under MPL 1.1.
The original tools in phone_profiles/ are separately MIT licensed.
No physical qualification of provisioning or partial-merge behavior is claimed.
"""


def canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def fixture_context() -> dict:
    """Synthetic, non-device fixture, never sent to a phone."""
    return {
        "physical": {"name": "Software fixture", "mac": "020000000001", "language": ""},
        "lines": [
            {
                "slot": 1,
                "username": "fixture480",
                "password": "fixture-not-a-device-secret",
                "server": "192.0.2.10",
                "port": 5060,
                "transport": "udp",
            }
        ],
        "keys": [{"slot": "1", "function": "blf", "dial_target": "430", "line": 1, "label": "P4"}],
    }


def _paged_fanvil(text: str, pages: int, width: int) -> str:
    """Reuse the sparse key encodings, emitting only pages with owned positions."""
    start = '<internal index="1">'
    before, _, remaining = text.partition(start)
    fields, _, after = remaining.partition("</internal>")
    if not fields or not after:
        raise ValueError("Fanvil internal key template missing")
    fields = (
        fields.strip()
        .replace("for key in keys %}", "for key in keys if offset < key.slot|int <= limit %}")
        .replace(
            "for slot in retired['keys'] %}",
            "for slot in retired['keys'] if offset < slot|int <= limit %}",
        )
        .replace("{{ key.slot }}", "{{ key.slot|int - offset }}")
        .replace("{{ slot }}", "{{ slot|int - offset }}")
    )
    return (
        before
        + "{% for page in "
        + str(list(range(1, pages + 1)))
        + " %}"
        + "{% set limit = page * "
        + str(width)
        + " %}"
        + "{% set offset = limit - "
        + str(width)
        + " %}"
        + "{% set entries %}"
        + fields
        + "{% endset %}"
        + '{% if entries %}<internal index="{{ page }}">{{ entries }}</internal>{% endif %}'
        + "{% endfor %}"
        + after
    )


def projection(vendor: str, model: str, source: str, related: str = "") -> tuple[str, dict, str]:
    """Select a family mapping only if its required parameter names exist upstream."""
    keys = False
    functions = ["sip_account"]
    languages = {}
    if vendor == "fanvil" and model in fanvil.FIRST_LINE:
        if model in fanvil.IMPORTED:
            fanvil.first_line_source(model, source)
        text = fanvil.template(ROOT, model)
    elif vendor == "fanvil":
        required = ["<sysConf", "<PhoneNumber>", "<RegisterAddr>", "<RegisterPswd>", "<Transport>"]
        if not all(x in source for x in required):
            raise UnsupportedSmarty("Fanvil sparse XML account mapping unavailable")
        name = "fanvil.xml.jinja2"
        text = (ROOT / "templates" / name).read_text()
        parent = "timePlan" if "<timePlan>" in source else "phone"
        if f"<{parent}>" not in source:
            raise UnsupportedSmarty("Fanvil phone settings parent unavailable")
        if model == "x3u-pro":
            # X3U Pro 2.12 uses the phone settings parent shared by X3U/X4U.
            # Preserve its original FusionPBX timePlan source as provenance.
            parent = "phone"
            text = text.replace('<internal index="1">', '<dssSide index="1">').replace(
                "</internal>", "</dssSide>"
            )
            # X3U Pro 2.12.20 constructs the XML name from the property at boot.
            # Import-only fields are missing from the exported settings.
            text = text.replace(
                "<sysConf>",
                "<sysConf>{% if directory.ldap.host %}\n"
                "<prop><SupportContactImage>1</SupportContactImage></prop>{% endif %}",
                1,
            )
            # These are per-directory switches. A profile without LDAP
            # must leave the handset's other address books alone.
            text = text.replace(
                '<ldap index="1">',
                '<ldap index="1">\n<InCallSearch>1</InCallSearch><OutCallSearch>1</OutCallSearch>',
            )
            text = text.replace(
                "directory.ldap.display_attribute|default('displayName')",
                "'cn' if directory.ldap.display_attribute == 'displayName' else directory.ldap.display_attribute",
            )
            text = text.replace(
                "{% if physical.language or directory.ldap.host %}",
                "{% if physical.language or directory.ldap.host or clock|default({}) %}",
            )
            text = text.replace(
                "<__PHONE_PARENT__>",
                "<__PHONE_PARENT__>" + (ROOT / "templates/fanvil-clock.xml.jinja2").read_text(),
            )
            # Native X3U Pro 2.12.20 GUI/export encodes the separate Pickup
            # Number immediately after the BLF subtype in Fkey/Value.
            text = text.replace(
                "{% endif %}</Value>\n<Title>{{ key.label }}</Title>",
                "{% endif %}{{ key.pickup_target }}</Value>\n<Title>{{ key.label }}</Title>",
            )
            text = text.replace(
                "<EnableReg>1</EnableReg>",
                "<EnableReg>1</EnableReg>{% if dnd_sync|default(false) %}<FeatureSync>1</FeatureSync>{% endif %}",
            )
        text = text.replace("__PHONE_PARENT__", parent)
        keys = "<Fkey index=" in source and '<internal index="1">' in source
        if keys:
            functions.extend(FUNCTIONS)
            functions.append("park_call")
        if '<ldap index="1">' in source:
            functions.append("ldap")
        if "<DefaultLanguage>en</DefaultLanguage>" in source:
            languages = {"en": "en", "it": "it"}
            functions.append("language")
        if "<FlashServerIP>" in source:
            functions.append("provision")
    elif vendor == "yealink":
        flat = model in _YEALINK_FLAT
        required = [".auth_name", ".user_name", ".password"]
        if flat:
            required.extend("account.1." + field for field in _YEALINK_FLAT_FIELDS.values())
        else:
            required.append(".sip_server.")
        if model not in desks.YEALINK and not all(x in source for x in required):
            raise UnsupportedSmarty("Yealink sparse account mapping unavailable")
        name = "yealink.cfg.jinja2"
        text = (ROOT / "templates" / name).read_text()
        if flat:
            for indexed, field in _YEALINK_FLAT_FIELDS.items():
                text = text.replace(f".{indexed} =", f".{field} =")
        elif model in {"t44w", "t48u"}:
            if ".sip_server_port = {$row.sip_port}" not in source:
                raise UnsupportedSmarty("Yealink registrar port mapping unavailable")
            text = text.replace(".sip_server.1.port =", ".sip_server_port =")
        # Modern Yealink splits account and DSS settings between MAC and
        # model-common CFG files. Only already-converted related sources count.
        keys = (
            not flat
            and model != "vp59"
            and bool(
                re.search(
                    r"^linekey\..+\.(?:type|value)\s*=", source + "\n" + related, re.MULTILINE
                )
            )
        )
        if keys:
            functions.extend(FUNCTIONS)
    elif (vendor, model) == ("snom", "M100KLE"):
        required = (
            "<sip_account>",
            "<sip_account_enable>",
            "<user_id>",
            "<authentication_name>",
            "<authentication_access_password>",
            "<primary_registration_server_address>",
            "<primary_registration_server_port>",
            "<transport_mode>",
        )
        if not all(field in source for field in required):
            raise UnsupportedSmarty("M100 KLE SIP account mapping incomplete")
        text = (ROOT / "templates/snom-m100.xml.jinja2").read_text()
    elif vendor == "snom" and model in desks.SNOM:
        text = (ROOT / "templates/snom-identity.xml.jinja2").read_text()
        functions.append("provision")
    elif vendor == "snom":
        if not all(x in source for x in ("<user_name", "<user_pass", "<user_host")):
            raise UnsupportedSmarty("Snom sparse identity mapping unavailable")
        identity_only = model in _SNOM_IDENTITY_ONLY
        if identity_only and not all(
            tag in source
            for tag in (
                "<user_active ",
                "<user_realname ",
                "<user_expiry ",
                "<user_outbound ",
                "{$row.server_address}:{$row.sip_port}</user_host>",
                ";transport=",
                "<setting_server ",
            )
        ):
            raise UnsupportedSmarty("Snom registrar and transport mapping incomplete")
        name = "snom-identity.xml.jinja2" if identity_only else "snom.xml.jinja2"
        text = (ROOT / "templates" / name).read_text()
        if "<setting_server " in source:
            functions.append("provision")
            if model == "360":
                text = text.replace(
                    "</setting_server>",
                    '</setting_server>\n<settings_refresh_timer perm="RW">3600</settings_refresh_timer>',
                )
        # D and PA sources offset additional keys by the number of registered lines.
        # No fixed position is safe to manage until that offset is modeled.
        keys = not identity_only and "<fkey " in source
        if keys:
            functions.extend(FUNCTIONS)
    elif vendor == "gigaset" and model in gigaset.MODELS:
        text = (ROOT / "templates/gigaset-maxwell.xml.jinja2").read_text()
    elif vendor == "grandstream" and model in grandstream.MODELS:
        _, layout = grandstream.MODELS[model]
        text = (ROOT / "templates/grandstream-first-line.xml.jinja2").read_text()
        text = text.replace("__LAYOUT__", layout)
    elif vendor == "grandstream":
        if '.sip.subscriber.password"' in source:
            name = "grandstream.xml.jinja2"
            required = [
                ".sip.userid",
                ".sip.subscriber.userid",
                ".sip.subscriber.name",
                ".sip.transport",
            ]
            if not all(x in source for x in required):
                raise UnsupportedSmarty("Grandstream named account mapping incomplete")
            keys = all(
                x in source for x in ("pks.vpk.", ".keyMode", ".account", ".description", ".value")
            )
            if keys:
                functions.extend([f for f in FUNCTIONS if f != "line"])
        elif all(f"<P{p}>" in source for p in (271, 270, 47, 35, 36, 34, 3)) and re.search(
            r"<P130>|\bP130\s*=", source
        ):
            name = "grandstream-pvalues.xml.jinja2"
        else:
            raise UnsupportedSmarty("Grandstream sparse account mapping unavailable")
        text = (ROOT / "templates" / name).read_text()
        if model in {"gxp20xx", "gxv300x"}:
            # Older firmware encodes UDP and TCP as 1 and 2, with no TLS option.
            text = text.replace("{'udp':0,'tcp':1,'tls':2}", "{'udp':1,'tcp':2}")
    else:
        raise UnsupportedSmarty("unknown vendor family")
    # Limits describe what this projection emits, not the physical hardware maximum.
    identity = (vendor, model)
    capacities = {("fanvil", "x3u-pro"): (6, 3), ("snom", "360"): (12, 12)}
    max_lines, max_keys = capacities.get(identity, (1, 1))
    vpk = GRANDSTREAM_WIDTH.get(model) if vendor == "grandstream" and keys else None
    if vpk:
        if "None (-1)" not in source or "Skipping one" not in source:
            raise UnsupportedSmarty("Unverified VPK reset or sequencing")
        max_keys = 4 * vpk
        text = text.replace("__FIXED__", str(vpk)).replace("__TOTAL__", str(max_keys))
    yealink_keys = _YEALINK_KEYS.get(model) if vendor == "yealink" and keys else None
    fanvil_pages = _FANVIL_PAGES.get(model) if vendor == "fanvil" and keys else None
    snom_keys = _SNOM_KEYS.get(model) if vendor == "snom" and keys else None
    if yealink_keys:
        max_keys, _ = yealink_keys
    elif fanvil_pages:
        pages, width = fanvil_pages
        max_keys = pages * width
        text = _paged_fanvil(text, pages, width)
    elif snom_keys:
        max_keys, _ = snom_keys
    caps = {
        "max_lines": max_lines,
        "key_slots": [
            {
                "slot": str(i),
                "max_value_bytes": 31 if vendor == "fanvil" else 64,
                "max_label_bytes": 16,
                "functions": [f for f in functions if f in [*FUNCTIONS, "park_call"]],
            }
            for i in range(1, max_keys + 1)
            if keys
        ],
        "functions": functions,
        "languages": languages,
        "capability_basis": "vendor_documentation_and_local_UI_limits"
        if identity in capacities
        else "upstream_template_subset",
        "limit_semantics": "maximum_generated_by_this_projection_not_hardware_maximum",
        "separate_subscription_target": False,
        "separate_pickup_target": vendor == "yealink",
        "projection_qualification": "software_only",
        "partial_merge_qualification": "not_physically_verified",
        "clear_keys": bool(keys and f"{vendor}/{model}" in RETIREMENT_EVIDENCE),
        "disable_lines": f"{vendor}/{model}" in RETIREMENT_EVIDENCE,
        "retirement_qualification": (
            "source_documented_candidate"
            if (vendor, model) == ("fanvil", "x3u-pro")
            else "vendor_documented"
            if f"{vendor}/{model}" in RETIREMENT_EVIDENCE
            else "unsupported"
        ),
        "retirement_evidence": RETIREMENT_EVIDENCE.get(f"{vendor}/{model}", []),
    }
    if yealink_keys:
        count, width = yealink_keys
        current = model not in _YEALINK_RANGE_ONLY
        evidence = [_YEALINK_DSS if current else _YEALINK_LEGACY]
        if width:
            evidence.append(_YEALINK_PAGE_EVIDENCE[width])
        caps.update(
            hardware_key_count=count,
            capability_basis="vendor_documentation",
            evidence=evidence,
        )
        # Clearing an owned key does not authorize disabling a SIP line.
        if current and not caps["clear_keys"]:
            caps.update(
                clear_keys=True,
                retirement_qualification="vendor_documented",
                retirement_evidence=[_YEALINK_DSS, _YEALINK_RETIREMENT_EVIDENCE[2]],
            )
    if fanvil_pages:
        evidence = [
            f"https://github.com/fusionpbx/fusionpbx/blob/{SOURCE_COMMIT}/resources/templates/provision/fanvil/{model}/%7B%24mac%7D.cfg"
        ]
        caps.update(
            clear_keys=True,
            evidence=evidence,
            retirement_qualification="source_documented_candidate",
            retirement_evidence=evidence,
        )
    if snom_keys:
        caps.update(
            hardware_key_count=max_keys,
            capability_basis="vendor_documentation",
            evidence=[snom_keys[1]],
        )
        if not caps["clear_keys"]:
            caps.update(
                clear_keys=True,
                retirement_qualification="vendor_documented",
                retirement_evidence=[_SNOM_KEY_TYPES, snom_keys[1]],
            )
    width = (fanvil_pages or yealink_keys or (None, None))[1]
    if width:
        for index, slot in enumerate(caps["key_slots"]):
            page, position = divmod(index, width)
            slot.update(page=page + 1, position=position + 1)
    if vendor == "fanvil" and model in fanvil.DOCUMENTED:
        caps.update(capability_basis="vendor_documentation", evidence=fanvil.specifications(model))
    if vendor == "grandstream" and model in grandstream.MODELS:
        caps.update(capability_basis="vendor_documentation", evidence=list(grandstream.SOURCES))
    if (
        vendor == "fanvil"
        and model not in fanvil.FIRST_LINE
        and all(tag in source for tag in ("<Subscribe>", "<SubExpire>", "<MWINum>"))
    ):
        caps["line_mailbox"] = True
    if vpk:
        reference = (
            "grp26xx-" if model.startswith("grp") else ""
        ) + "vpk-virtual-multi-purpose-keys-guide"
        guide = "https://documentation.grandstream.com/knowledge-base/" + reference + "/"
        caps.update(
            hardware_key_count=max_keys,
            capability_basis="vendor_documentation",
            evidence=[guide],
            clear_keys=True,
            retirement_qualification="source_documented_candidate",
            retirement_evidence=[guide, f"upstream/fusionpbx/grandstream/{model}/{{$mac}}.xml"],
            complete_key_range_start=vpk + 1,
        )
        for i, slot in enumerate(caps["key_slots"]):
            slot.update(page=i // vpk + 1, position=i % vpk + 1)
    if identity == ("snom", "360"):
        caps.update(
            hardware_max_lines=12,
            hardware_key_count=12,
            evidence=[
                "https://service.snom.com/download/attachments/234332150/UM_snom3xx_V2.2_en.pdf",
                "Snom 360 firmware 8.7.3.25.9: identities 1-12 and built-in keys P1-P12 in the phone web interface.",
            ],
        )
    if "ldap" in functions:
        # Imported mappings contain plain LDAP fields only. A TLS listener
        # needs a separate, source-verified mode mapping before use.
        caps["ldap_modes"] = ["plain"]
    if identity == ("fanvil", "x3u-pro"):
        caps.update(
            dnd_sync=True,
            separate_pickup_target=True,
            pickup_target_evidence=[
                "https://www.fanvil.com/upload/files/20220518/13428ft422.pdf",
                "X3U Pro 2.12.20 native GUI/export, 2026-11-21: Fkey/Value Casa@1/bc becomes Casa@1/bc*8Casa; exact export restored.",
            ],
            apply={
                "method": "fanvil_native_http",
                "qualified": True,
                "model": "X3U Pro",
                "firmwares": ["2.12.20"],
                "scheme": "http",
                "port": 80,
                "qualification": "native_http_request_download_and_readback_verified_2026_11_14",
            },
            time_zones={
                "Europe/Rome": {"code": 4, "name": "UTC+1", "dst_type": 1, "dst_location": 13},
                "UTC": {"code": 0, "name": "UTC", "dst_type": 0, "dst_location": 0},
                "Etc/UTC": {"code": 0, "name": "UTC", "dst_type": 0, "dst_location": 0},
            },
            hardware_max_lines=6,
            hardware_key_count=3,
            evidence=[
                "https://www.fanvil.com/upload/files/20220518/13428ft422.pdf",
                "Local X3U Pro 2.12.20 DSS value input maxlength=31, 2026-11-11",
            ],
        )
    cfg = vendor == "yealink" or (vendor == "fanvil" and model in fanvil.TEXT)
    return text, caps, "cfg" if cfg else "xml"


def deterministic_zip(files: dict[str, bytes]) -> bytes:
    buffer = BytesIO()
    # Stored members are byte-reproducible across Python/zlib versions. A model
    # bundle remains bounded (the current largest is below 2 MiB), fetched once.
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for path, data in sorted(files.items()):
            info = zipfile.ZipInfo(path, date_time=(2026, 11, 11, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return buffer.getvalue()


def _write_bundle(profile: dict, template: str, files: dict[str, bytes]) -> None:
    context = fixture_context()
    if not profile["capabilities"]["key_slots"]:
        context["keys"] = []
    render(profile, {"templates/config.jinja2": template}, context)
    profile["status"] = "software_validated"
    profile["qualification"]["software"] = True
    files["profile.json"] = canonical(profile)
    files["templates/config.jinja2"] = template.encode()
    blob = deterministic_zip(files)
    path = "bundles/" + profile["id"] + ".zip"
    out = ROOT / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(blob)
    profile["bundle"] = {"path": path, "sha256": sha256(blob).hexdigest(), "size": len(blob)}


def _grandstream_delivery(profile: dict) -> None:
    """Keep the original direct link and use the exact MAC file in SIP NOTIFY."""
    filename = "cfg{mac}.xml"
    profile["outputs"].append({**profile["outputs"][0], "path": filename})
    profile["capabilities"]["delivery"] = {"pnp": filename}


def _documented_phone(vendor: str, model: str, license_text: bytes) -> dict:
    """Package a guide-based first-line template without inventing a FusionPBX source."""
    template, caps, fmt = projection(vendor, model, "")
    filename = "{mac}.xml" if vendor in {"gigaset", "grandstream", "snom"} else "{mac}.cfg"
    if vendor in {"snom", "yealink"}:
        caps.update(
            capability_basis="vendor_documentation", evidence=desks.references(vendor, model)
        )
    if vendor == "gigaset":
        caps.update(
            capability_basis="vendor_documentation",
            evidence=gigaset.evidence(model),
            accept_uppercase_mac=True,
        )
    if vendor in {"snom", "gigaset"}:
        caps["delivery"] = dict.fromkeys(("manual", "dhcp", "pnp"), filename)
    profile = {
        "schema_version": 1,
        "id": f"{vendor}/{model}",
        "vendor": vendor,
        "family": vendor,
        "model": model,
        "capabilities": caps,
        "managed_sections": ["sip_accounts"]
        + (["provision"] if "provision" in caps["functions"] else []),
        "outputs": [{"path": filename, "template": "templates/config.jinja2", "format": fmt}],
        "qualification": {"physical": False, "partial_merge": "not_physically_verified"},
        "merge_verification": "not_physically_verified",
    }
    provenance = {
        "schema_version": 1,
        "model": model,
        "evidence": caps["evidence"],
        "template_sha256": sha256(template.encode()).hexdigest(),
        "date": "2026-12-28",
    }
    if vendor == "grandstream":
        _grandstream_delivery(profile)
        provenance["parameters"] = grandstream.evidence(ROOT, model)
    _write_bundle(
        profile,
        template,
        {
            "LICENSES/MPL-1.1.txt": license_text,
            "NOTICE": (
                f"{vendor.title()} SIP configuration template by n-IA-hane contributors, 2026-12-28.\n"
                "The template is distributed under MPL 1.1. Technical references and model "
                "scope are in provenance.json. No hardware qualification is claimed.\n"
            ).encode(),
            "provenance.json": canonical(provenance),
        },
    )
    return profile


def build() -> dict:
    provenance = json.loads((ROOT / "provenance" / "fusionpbx.json").read_text())
    notices = (ROOT / "provenance" / "upstream-project-notice.txt").read_bytes()
    license_text = (ROOT / "LICENSES" / "MPL-1.1.txt").read_bytes()
    env = Environment(undefined=StrictUndefined, extensions=["jinja2.ext.loopcontrols"])
    profiles = []
    conversion_report = []
    converted = {}
    for source in sorted(UPSTREAM.rglob("*")):
        if not source.is_file():
            continue
        rel = source.relative_to(UPSTREAM).as_posix()
        raw = source.read_bytes()
        if not any(
            r["path"].endswith("/" + rel) and r["sha256"] == sha256(raw).hexdigest()
            for r in provenance["files"]
        ):
            raise ValueError(f"upstream hash mismatch: {rel}")
        try:
            jinja = compile_template(raw.decode("utf-8-sig"))
            env.parse(jinja)
            converted[rel] = jinja
            out = ROOT / "converted" / (rel + ".jinja2")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(
                "{# SPDX-License-Identifier: MPL-1.1; see NOTICE and provenance.json #}\n" + jinja
            )
            conversion_report.append({"path": rel, "status": "converted"})
        except (UnsupportedSmarty, TemplateSyntaxError) as exc:
            # Report only source syntax, not rendered credentials.
            conversion_report.append({"path": rel, "status": "imported", "reason": str(exc)[:180]})
    # Each directory is one model/family profile; aliases and auxiliary files are source only.
    parents = sorted({p.parent for p in UPSTREAM.rglob("*") if p.is_file() and "{$mac}" in p.name})
    for parent in parents:
        rel_parent = parent.relative_to(UPSTREAM).as_posix()
        vendor, model = rel_parent.split("/", 1)
        candidates = sorted(
            [p for p in parent.iterdir() if p.is_file() and "{$mac}" in p.name],
            key=lambda p: (not p.name.startswith("{$mac}"), p.suffix != ".cfg", p.name),
        )
        source = candidates[0]
        rel = source.relative_to(UPSTREAM).as_posix()
        profile = {
            "schema_version": 1,
            "id": rel_parent,
            "vendor": vendor,
            "family": vendor,
            "model": model,
            "status": "imported",
            "capabilities": {
                "max_lines": 0,
                "key_slots": [],
                "functions": [],
                "languages": {},
                "capability_basis": "not_validated",
                "clear_keys": False,
                "disable_lines": False,
            },
            "source_commit": SOURCE_COMMIT,
            "qualification": {
                "software": False,
                "physical": False,
                "partial_merge": "not_physically_verified",
            },
        }
        try:
            source_text = source.read_text(encoding="utf-8-sig")
            first_line = vendor == "fanvil" and model in fanvil.IMPORTED
            manufacturer = vendor == "grandstream" and model in grandstream.MODELS
            vp59 = rel_parent == "yealink/vp59"
            if manufacturer:
                # The manufacturer's P-value table is the source of the sparse profile.
                # Keep the independent full-template conversion result in the report.
                used = converted.get(rel)
            elif vp59:
                # The source wraps the required password in an extra Smarty output tag.
                # A line without a password is rejected by both renderers.
                guard = "{if isset({$row.password})}"
                if source_text.count(guard) != 1:
                    raise UnsupportedSmarty("Unrecognized VP59 account guard")
                used = compile_template(source_text.replace(guard, "{if isset($row.password)}"))
                env.parse(used)
            elif first_line:
                used = compile_template(fanvil.first_line_source(model, source_text))
                env.parse(used)
            elif rel not in converted:
                reason = next(r["reason"] for r in conversion_report if r["path"] == rel)
                raise UnsupportedSmarty(reason)
            else:
                used = converted[rel]
            related = "\n".join(
                converted[p.relative_to(UPSTREAM).as_posix()]
                for p in parent.iterdir()
                if p.is_file() and p.relative_to(UPSTREAM).as_posix() in converted and p != source
            )
            indexed_account = vendor == "yealink" and "$account.{$row.line_number}" in source_text
            flat_account = vendor == "yealink" and model in _YEALINK_FLAT
            snom_identity = vendor == "snom" and model in _SNOM_IDENTITY_ONLY
            template, caps, fmt = projection(vendor, model, source_text, related)
            profile["capabilities"] = caps
            filename = source.name.replace("{$mac}", "{mac}")
            profile["outputs"] = [
                {"path": filename, "template": "templates/config.jinja2", "format": fmt}
            ]
            if first_line and model == "w611w":
                # Retain the source's XML filename alongside Fanvil's MAC.cfg boot request.
                profile["outputs"].insert(0, {**profile["outputs"][0], "path": "{mac}.cfg"})
            if vendor == "snom":
                caps["delivery"] = dict.fromkeys(("manual", "dhcp", "pnp"), filename)
                if model == "360":
                    caps["settings_refresh_seconds"] = 3600
                    caps["resync"] = {
                        "method": "snom_check_sync",
                        "firmwares": ["8.7.3.25.9"],
                        "qualification": "documented_request",
                    }
            if vendor == "grandstream" and model != "gswave":
                _grandstream_delivery(profile)
            profile["managed_sections"] = ["sip_accounts", "keys"] + [
                f for f in ("language", "ldap", "provision") if f in caps["functions"]
            ]
            if (
                snom_identity
                or indexed_account
                or flat_account
                or first_line
                or manufacturer
                or vp59
                or rel_parent == "snom/M100KLE"
            ) and not caps["key_slots"]:
                profile["managed_sections"].remove("keys")
            if caps.get("time_zones"):
                profile["managed_sections"].append("clock")
            profile["merge_verification"] = "not_physically_verified"
            conversion = "first-line" if first_line else "full-conversion"
            if vp59:
                conversion = "normalized-account-guard"
            files = {
                "LICENSES/MPL-1.1.txt": license_text,
                "NOTICE": NOTICE.encode(),
                "source/upstream-project-notice.txt": notices,
            }
            if used is not None:
                files[f"source/{conversion}.jinja2"] = used.encode()
            else:
                files["NOTICE"] = NOTICE.replace(
                    "Original sources, converted source and modification details are in source/ and",
                    "The original template has no full conversion. See source/ and",
                ).encode()
            file_provenance = []
            for p in sorted(parent.rglob("*")):
                if not p.is_file():
                    continue
                relative = p.relative_to(UPSTREAM).as_posix()
                data = p.read_bytes()
                files["source/original/" + p.relative_to(parent).as_posix()] = data
                row = next(r for r in provenance["files"] if r["path"].endswith("/" + relative))
                file_provenance.append(row)
            profile_provenance = {
                "schema_version": 1,
                "upstream_repository": "fusionpbx/fusionpbx",
                "upstream_commit": SOURCE_COMMIT,
                "files": file_provenance,
                "modifications": [
                    {
                        "date": "2026-11-11",
                        "author": "n-IA-hane contributors",
                        "description": "Offline Smarty conversion and sparse normalized-context projection; unrelated vendor defaults omitted.",
                    }
                ],
            }
            profile_provenance["modifications"].append(
                {
                    "date": "2026-11-13",
                    "author": "n-IA-hane contributors",
                    "description": "Add bounded owned-slot retirement capabilities and documented clear/disable commands; place Snom fkeys in functionKeys with explicit identity context. Unsupported models remain non-destructive.",
                }
            )
            if snom_identity:
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-12-28",
                        "author": "n-IA-hane contributors",
                        "description": "Compile zero-based loop indices. Project one identity, "
                        "the first outbound server with its transport and the settings URL. "
                        "Leave line-dependent function keys untouched.",
                    }
                )
            if indexed_account:
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-12-28",
                        "author": "n-IA-hane contributors",
                        "description": "Compile nested account indices. Use the source model's "
                        "registrar port field and expose the first line and any mapped first key.",
                    }
                )
            if flat_account:
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-12-28",
                        "author": "n-IA-hane contributors",
                        "description": "Use first-line registrar host, port, transport and expiry "
                        "from the original account fields. Leave all keys untouched.",
                    }
                )
            if (vendor == "fanvil" and model in _FANVIL_PAGES) or (
                vendor == "snom" and model in _SNOM_KEYS
            ):
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-12-26",
                        "author": "n-IA-hane contributors",
                        "description": "Map supported function keys and explicit owned key retirement. "
                        "Keep existing SIP identity limits and omit untouched pages and positions.",
                        "evidence": caps["evidence"],
                    }
                )
            if caps.get("line_mailbox"):
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-12-26",
                        "author": "n-IA-hane contributors",
                        "description": "Set per-line MWI subscription and the local own-mailbox destination.",
                    }
                )
            if vendor == "grandstream" and caps.get("complete_key_range_start"):
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-12-26",
                        "author": "n-IA-hane contributors",
                        "description": "Map four VPK pages, reject incomplete dynamic blocks and clear owned keys with None.",
                        "evidence": caps["retirement_evidence"],
                    }
                )
            if vendor == "yealink" and "hardware_key_count" in caps:
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-12-26",
                        "author": "n-IA-hane contributors",
                        "description": "Expose documented line key slots and page coordinates. "
                        "Keep SIP line limits and account retirement permissions unchanged.",
                        "evidence": caps["evidence"],
                    }
                )
            if "delivery" in caps and not manufacturer and rel_parent != "snom/M100KLE":
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-11-18",
                        "author": "n-IA-hane contributors",
                        "description": (
                            "Declare the exact settings-file URL for deskphone provisioning. "
                            "Emit setting_server only for projections with that setting in the pinned source."
                            if vendor == "snom"
                            else "Expose the hardware boot filename cfgMAC.xml alongside the original direct "
                            "file. GRP26xx PnP delivers a file URL; DHCP and Config Server Path use the directory."
                        ),
                        "evidence": (
                            [
                                "https://service.snom.com/spaces/wiki/pages/234343569/setting_server",
                                "https://service.snom.com/plugins/viewsource/viewpagesrc.action?pageId=234336488",
                            ]
                            if vendor == "snom"
                            else [
                                "https://documentation.grandstream.com/knowledge-base/sip-device-provisioning-guide/",
                                "https://documentation.grandstream.com/knowledge-base/grp26xx-auto-configuration-plug-and-play-guide/",
                            ]
                        ),
                    }
                )
            if "settings_refresh_seconds" in caps:
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-11-18",
                        "author": "n-IA-hane contributors",
                        "description": (
                            "Request an hourly settings refresh only when an explicit settings file is "
                            "supplied. The 360 8.7.3.25.9 firmware's update form binds its refresh field "
                            "to settings_refresh_timer. Distribution image SHA256 "
                            "d9507376ba9036277f26b0dc0588e891f0c604de37501c5aeae168ed4ed107d0."
                        ),
                        "evidence": [
                            "https://www.3cx.com/docs/phone-firmware-v18/",
                            "https://support.yeastar.com/hc/en-us/articles/218033337-Compatible-SIP-Terminals-Part-1-SIP-IP-Phone",
                        ],
                    }
                )
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-11-18",
                        "author": "n-IA-hane contributors",
                        "description": (
                            "Declare Snom's documented SIP check-sync request with reboot=false "
                            "for the selected 360 firmware. A historical 360 report observed a fetch "
                            "without reboot on unspecified firmware. Device application and uptime "
                            "on 8.7.3.25.9 require independent verification."
                        ),
                        "evidence": [
                            "https://github.com/asterisk/asterisk/blob/22/configs/samples/pjsip_notify.conf.sample",
                            "https://lists.digium.com/pipermail/asterisk-dev/2007-March/026665.html",
                        ],
                    }
                )
            if first_line:
                profile_provenance["source_scope"] = "first_sip_line"
                profile_provenance["modifications"] = [
                    {
                        "date": "2026-12-28",
                        "author": "n-IA-hane contributors",
                        "description": "Compile the complete first SIP line and map registration "
                        "fields only. Omit all other modules including key and display settings.",
                    }
                ]
            elif vendor == "fanvil":
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-11-13",
                        "author": "n-IA-hane contributors",
                        "description": "Serialize BLF New Call as target@line/bc and speed dial as target@line/f, from Fanvil vendor function definitions in FusionPBX app/devices/app_config.php at the pinned upstream commit. Native web UI enum90 is not a configuration suffix; line keys remain Type2/SIP.",
                    }
                )
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-11-13",
                        "author": "n-IA-hane contributors",
                        "description": "Preserve park as BLF New Call monitor/retrieve. Add explicit park_call action using vendor call_park suffixc from pinned Fusion app/devices/app_config.php; no automatic target URI changes or physical keypress claim.",
                    }
                )
            if (vendor, model) == ("fanvil", "x3u-pro"):
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-11-14",
                        "author": "n-IA-hane contributors",
                        "description": "Qualify the native HTTP application method only for X3U Pro firmware 2.12.20: one native request, matching phone download, continuous uptime and selected SIP/DSS/language/clock/quiet readback. DND synchronization independently passed both directions. A request acknowledgement alone still does not prove application, and automatic recovery of subscriptions after a PBX restart remains unqualified.",
                    }
                )
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-11-13",
                        "author": "n-IA-hane contributors",
                        "description": "Enable per-line FeatureSync for DND only on this qualified source subset. Element retained from pinned X3U Pro SIP line source; server uses authenticated BroadSoft as-feature-event and canonical DND. Physical synchronization remains pending independent device qualification.",
                    }
                )
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-11-12",
                        "author": "n-IA-hane contributors",
                        "description": "Use phone rather than timePlan for X3U Pro 2.12 language and LDAP settings; retain the original upstream source unchanged.",
                    }
                )
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-11-12",
                        "author": "n-IA-hane contributors",
                        "description": "Map the canonical LDAP displayName default to the original X3U Pro cn display attribute; preserve explicit cn/sn settings.",
                    }
                )
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-11-13",
                        "author": "n-IA-hane contributors",
                        "description": "Candidate X3U Pro 2.12 side-key projection uses dssSide index1 instead of internal, following the retained Fanvil W611W container. Active and retired inner fields are unchanged; physical qualification remains separate.",
                    }
                )
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-11-13",
                        "author": "n-IA-hane contributors",
                        "description": "Add optional IANA clock mappings only for Europe/Rome and UTC aliases. Emit TimeZone/TimeZoneName/DSTType/DSTLocation under phone/date; no NTP or manual DST rules. Quarter-hour offsets follow Cisco/Fanvil ISPEC Appendix B; automatic mode follows X3U Pro manual Table29. Rome locality13 follows read-only X3U Pro 2.12.20 options, pending independent provisioning readback. Empty time_zone preserves legacy output.",
                        "evidence": [
                            "https://www.fanvil.com/upload/files/20220518/134146j8vz.pdf",
                            "https://www.cisco.com/c/dam/en/us/td/docs/voice_ip_comm/broadworks/Config/All/Fanvil/Fanvil-ISPEC/PartnerConfigGuide_Fanvil_ISPEC_Series.pdf",
                        ],
                    }
                )
            if manufacturer:
                profile_provenance["source_scope"] = "manufacturer_parameters"
                profile_provenance["parameters"] = grandstream.evidence(ROOT, model)
                profile_provenance["modifications"] = [
                    {
                        "date": "2026-12-28",
                        "author": "n-IA-hane contributors",
                        "description": "Use the documented first SIP registration and MAC-specific XML filename.",
                        "evidence": caps["evidence"],
                    }
                ]
            elif vendor == "grandstream" and not model.startswith("grp26"):
                changes = []
                if "<P130>" in template:
                    changes.append("Use P130 for SIP transport and preserve SRTP.")
                if "delivery" in caps:
                    changes.append("Send the complete XML file URL for SIP provisioning.")
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-12-28",
                        "author": "n-IA-hane contributors",
                        "description": " ".join(changes),
                        "evidence": list(grandstream.SOURCES),
                    }
                )
            elif vp59 or rel_parent == "snom/M100KLE":
                profile_provenance["modifications"].append(
                    {
                        "date": "2026-12-28",
                        "author": "n-IA-hane contributors",
                        "description": (
                            "Normalize the required password guard and project the first VP59 account."
                            if vp59
                            else "Use the first XML SIP account of the M100 KLE base."
                        ),
                    }
                )
            files["provenance.json"] = canonical(profile_provenance)
            _write_bundle(profile, template, files)
        except UnsupportedSmarty as exc:
            profile["status"] = "imported"
            profile["qualification"]["software"] = False
            profile["reason"] = str(exc)[:180]
            profile.pop("bundle", None)
        profiles.append(profile)
    for vendor, models in (
        ("fanvil", fanvil.DOCUMENTED),
        ("yealink", desks.YEALINK),
        ("snom", desks.SNOM),
        ("gigaset", gigaset.MODELS),
    ):
        for model in sorted(models):
            if (UPSTREAM / vendor / model).exists():
                raise ValueError(f"Review the new model-specific source for {vendor}/{model}")
            profiles.append(_documented_phone(vendor, model, license_text))
    # Some upstream entries are a single family marker rather than a model
    # directory containing a MAC template. Only a built profile claims an ID.
    imported = {row["model"] for row in profiles if row["vendor"] == "grandstream"}
    for model in sorted(grandstream.MODELS.keys() - imported):
        profiles.append(_documented_phone("grandstream", model, license_text))
    profiles.sort(key=lambda item: item["id"])
    manifest = {
        "schema_version": 1,
        "upstream": {"repository": "fusionpbx/fusionpbx", "commit": SOURCE_COMMIT},
        "profiles": profiles,
    }
    manifest["catalog_revision"] = sha256(canonical(manifest)).hexdigest()
    (ROOT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    report = {
        "source_files": len(conversion_report),
        "conversion": dict(Counter(r["status"] for r in conversion_report)),
        "profiles": dict(Counter(p["status"] for p in profiles)),
        "files": conversion_report,
    }
    (ROOT / "provenance" / "conversion-report.json").write_text(json.dumps(report, indent=2) + "\n")
    return {k: v for k, v in report.items() if k != "files"}


if __name__ == "__main__":
    print(json.dumps(build(), sort_keys=True), flush=True)
