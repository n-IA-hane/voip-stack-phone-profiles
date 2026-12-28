# SPDX-License-Identifier: MIT
"""First-line Fanvil projections with explicit per-model sources."""

from __future__ import annotations

import re
from pathlib import Path

from .smarty import UnsupportedSmarty

# These templates have a per-model SIP section in the pinned FusionPBX archive.
CLASSIC = frozenset({"h5", "i30", "x2p", "x3g", "x3sp", "x4", "x4g"})
SYSCONF = frozenset({"w611w", "x7c"})
IMPORTED = CLASSIC | SYSCONF

# Only exact models named in each partner guide and in the reviewed PnP inventory.
# A suffix can select a different generation even on phones with the same base name.
ISPEC = frozenset({"h3", "i12", "i20s", "x2", "x3s"})
XH = frozenset({"h2u", "h3w", "h5w", "h6w", "v66", "x210i"})
# Exact model names from the public interoperability matrix and device mappings.
# These are references to field layouts, never a source of executable templates.
_TEXT_MODELS = {
    "i60": "i60",
    "i61": "i61",
    "i62": "i62",
    "i63": "i63",
    "i64": "i64",
    "v50g": "V50G",
    "v61g": "V61",
    "v61w": "V61",
    "v62g": "V62",
    "v62w": "V62",
    "w610w": "W610W",
    "w620w": "W620W",
    "x301": "X301",
    "x301g": "X301",
    "x301w": "X301",
    "x303": "X303",
    "x303g": "X303",
    "x303w": "X303",
    "x3sg-pro": "X3SG-PRO",
}
TEXT = ISPEC | frozenset(_TEXT_MODELS)
DOCUMENTED = TEXT | XH
FIRST_LINE = IMPORTED | DOCUMENTED

_CISCO = "https://www.cisco.com/c/dam/en/us/td/docs/voice_ip_comm/broadworks/Config/All/Fanvil/"
_ISPEC = _CISCO + "Fanvil-ISPEC/PartnerConfigGuide_Fanvil_ISPEC_Series.pdf"
_XH = (
    _CISCO + "Fanvil-X-H-MiddleJ-EVVSXSXTXUXW-XV-Series/"
    "Partner_Configuartion_Guide-Fanvil-X-H-MiddleJ-EVVSXSXTXUXW-XV-Series.pdf"
)
_AUTOP = "https://www.fanvil.com/upload/files/20220908/14236fj0z8.pdf"
_TEXT_FORMAT = (
    "https://download.fanvil.com/HowTo/FAQ_cn/"
    "%E9%85%8D%E7%BD%AE%E6%96%87%E4%BB%B6%E4%BF%AE%E6%94%B9.pdf"
)
_DEVICE_MATRIX = (
    "https://docs.nethvoice.com/docs/administrator-manual/provisioning/supported_phones#fanvil"
)
_FIELD_REFERENCE = (
    "https://github.com/nethesis/ns8-nethvoice/blob/"
    "c9ae4ad7836ed9fb456f80ae4444c945495e125d/tancredi/app/data/"
)


def specifications(model: str) -> list[str]:
    if model in ISPEC:
        return [
            _ISPEC + "#page=7",
            _ISPEC + "#page=20",
            _ISPEC + "#page=50",
            _AUTOP + "#page=7",
            _TEXT_FORMAT + "#page=4",
        ]
    if model in XH:
        return [_XH + "#page=7", _XH + "#page=27", _XH + "#page=60", _XH + "#page=61"]
    if model in _TEXT_MODELS:
        scope = _TEXT_MODELS[model]
        if scope.startswith("i"):
            layout = "fanvil-i6x.tmpl#L48-L66"
        elif scope == "X3SG-PRO":
            layout = "fanvil-X3.tmpl#L216-L290"
        else:
            layout = "fanvil-X5.tmpl#L108-L185"
        return [
            _AUTOP + "#page=8",
            _FIELD_REFERENCE + f"scopes/fanvil-{scope}.ini#L3-L12",
            _FIELD_REFERENCE + "templates/" + layout,
            _DEVICE_MATRIX,
        ]
    raise ValueError(f"No manufacturer mapping for {model}")


def first_line_source(model: str, source: str) -> str:
    """Extract one complete SIP stanza. Compile it independently of unrelated UI logic."""
    if model in CLASSIC:
        start, end = "<SIP_Line_List_Entry>", "</SIP_Line_List_Entry>"
        required = (
            "<ID>SIP1</ID>",
            "<Phone_Number>",
            "<Register_Addr>",
            "<Register_User>",
            "<Register_Pswd>",
            "<Register_Port>",
            "<Register_TTL>",
            "<Enable_Reg>",
        )
    elif model in SYSCONF:
        start = '<line index="{$row.line_number}">' if model == "w611w" else '<line index="1">'
        end = "</line>"
        required = (
            "<PhoneNumber>",
            "<RegisterAddr>",
            "<RegisterUser>",
            "<RegisterPswd>",
            "<RegisterPort>",
            "<RegisterTTL>",
            "<EnableReg>",
        )
    else:
        raise UnsupportedSmarty("No pinned first-line mapping for this model")
    _, opened, rest = source.partition(start)
    stanza, closed, _ = rest.partition(end)
    if not opened or not closed or not all(tag in stanza for tag in (*required, "<Transport>")):
        raise UnsupportedSmarty("Incomplete Fanvil SIP line")
    return start + stanza + end


def _text_layout(model: str) -> tuple[str, int, int]:
    """Version, byte offset of the field separator and TLS transport code."""
    if model in ISPEC:
        return "2.0002", 19, 2
    if model == "x3sg-pro":
        return "2.0002", 19, 3
    if model in _TEXT_MODELS:
        return "2.0000000000", 24, 3
    raise ValueError(f"No Fanvil text layout for {model}")


def template(root: Path, model: str) -> str:
    if model in TEXT:
        text = (root / "templates" / "fanvil-ispec.cfg.jinja2").read_text()
        if model in ISPEC:
            return text
        # Reuse our own SIP1 projection. Fanvil requires a 64-byte header including CRLF.
        version, width, tls = _text_layout(model)
        header = f"<<VOIP CONFIG FILE>>Version:{version}"
        text = text.replace("Fanvil ISPEC text", "Fanvil text").replace("'tls':2", f"'tls':{tls}")
        text = re.sub(
            r"^<<VOIP CONFIG FILE>>.*$",
            header + "{{ ' ' * " + str(62 - len(header)) + " }}{{ nl -}}",
            text,
            flags=re.MULTILINE,
        )
        return re.sub(r"^SIP1 [^:\n]+(?=:)", lambda m: m[0].ljust(width), text, flags=re.MULTILINE)
    if model in CLASSIC | XH:
        path = "fanvil-classic.xml.jinja2"
    elif model in SYSCONF:
        path = "fanvil-first-line.xml.jinja2"
    else:
        raise UnsupportedSmarty("No documented Fanvil first-line format")
    text = (root / "templates" / path).read_text()
    if model == "i30":
        # i30 uses the account ID in both fields in its retained SIP1 stanza.
        text = text.replace(
            "<Phone_Number>{{ line.username }}",
            "<Phone_Number>{{ line.auth_username or line.username }}",
        )
    elif model == "w611w":
        text = text.replace(
            "<RegisterUser>{{ line.auth_username or line.username }}",
            "<RegisterUser>{{ line.username }}",
        )
    return text


def validate_ispec(data: bytes, assigned: bool) -> None:
    """Validate the original ISPEC format."""
    _validate_text(data, assigned, "2.0002", 19, 2)


def validate_text(data: bytes, assigned: bool, model: str) -> None:
    """Validate the selected model, including its transport code and field width."""
    _validate_text(data, assigned, *_text_layout(model))


def _validate_text(data: bytes, assigned: bool, version: str, width: int, tls: int) -> None:
    header = f"<<VOIP CONFIG FILE>>Version:{version}".encode().ljust(62)
    lines = data.split(b"\r\n")
    if lines[:1] != [header] or lines[-2:] != [b"<<END OF FILE>>", b""]:
        raise ValueError("Invalid Fanvil framing")
    body = lines[1:-2]
    if not assigned and not body:
        return
    if not assigned or body[:2] != [b"<SIP CONFIG MODULE>", b"--SIP Line List--  :"]:
        raise ValueError("Invalid Fanvil SIP section")
    expected = {
        b"Phone Number",
        b"Display Name",
        b"Register Addr",
        b"Register Port",
        b"Register User",
        b"Register Pswd",
        b"Register TTL",
        b"Enable Reg",
        b"Transport",
    }
    seen = set()
    for row in body[2:]:
        if (
            not row.startswith(b"SIP1 ")
            or row[width : width + 1] != b":"
            or not re.fullmatch(rb"[^\r\n]+", row[width + 1 :])
        ):
            raise ValueError("Invalid Fanvil SIP field")
        name = row[5:width].rstrip(b" ")
        if name == b"Transport" and row[width + 1 :] not in (b"0", b"1", str(tls).encode()):
            raise ValueError("Invalid Fanvil transport")
        if name in seen:
            raise ValueError("Duplicate Fanvil SIP field")
        seen.add(name)
    if seen - {b"Proxy Addr"} != expected:
        raise ValueError("Unexpected Fanvil SIP line fields")
