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
DOCUMENTED = ISPEC | XH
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


def template(root: Path, model: str) -> str:
    if model in ISPEC:
        path = "fanvil-ispec.cfg.jinja2"
    elif model in CLASSIC | XH:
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
    """Fanvil's text format has a 64-byte header and a fixed separator column."""
    header = b"<<VOIP CONFIG FILE>>Version:2.0002".ljust(62)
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
        if not row.startswith(b"SIP1 ") or not re.fullmatch(rb".{19}:[^\r\n]+", row):
            raise ValueError("Invalid Fanvil SIP field")
        name = row[5:19].rstrip()
        if name in seen:
            raise ValueError("Duplicate Fanvil SIP field")
        seen.add(name)
    if seen - {b"Proxy Addr"} != expected:
        raise ValueError("Unexpected Fanvil SIP line fields")
