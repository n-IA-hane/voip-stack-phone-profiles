# SPDX-License-Identifier: MIT
"""Gigaset Maxwell first-line profiles backed by exact model-to-template references."""

# Each model's scope selects the same MAC filename and Maxwell XML dialect.
# The shared template omits productID, which older Basic/3 examples set to mx3b.
_SCOPES = {
    "maxwell-basic-pro": "MaxwellBasic",
    "maxwell-2-pro": "Maxwell2",
    "maxwell-3-pro": "Maxwell3",
    "maxwell-4-pro": "Maxwell4",
}
MODELS = frozenset(_SCOPES)

_NETHVOICE = (
    "https://github.com/nethesis/ns8-nethvoice/blob/"
    "c9ae4ad7836ed9fb456f80ae4444c945495e125d/tancredi/app/data/"
)
_GUIDE = (
    "https://www.cisco.com/c/dam/en/us/td/docs/voice_ip_comm/broadworks/Config/All/"
    "Gigaset/Gigaset-Maxwell-3-Basic-2-11-8/PartnerConfigGuide_Gigaset_Maxwell_3_Basic.pdf"
)
_DELIVERY = (
    "https://pro-wiki.gigaset.com/bin/view/GPPPO/Documentation/Whitepapers/"
    "Provisioning%20step%20by%20step/Direct%20link%20to%20xml%20file/"
)


def evidence(model: str) -> list[str]:
    """Identify the exact device, XML structure, transport codes and first account."""
    if model not in _SCOPES:
        raise ValueError(f"No Maxwell provisioning reference for {model}")
    return [
        _NETHVOICE + f"scopes/gigaset-{_SCOPES[model]}.ini#L3-L9",
        _NETHVOICE + "templates/gigaset-Maxwell.tmpl#L1-L11",
        _NETHVOICE + "templates/gigaset-Maxwell.tmpl#L38-L69",
        _GUIDE + "#page=23",
        _GUIDE + "#page=49",
        _DELIVERY,
    ]
