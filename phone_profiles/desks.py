# SPDX-License-Identifier: MIT
"""Verified model names that use the existing indexed desk phone settings."""

_SNOM_ROOT = (
    "https://github.com/nethesis/ns8-nethvoice/blob/"
    "c9ae4ad7836ed9fb456f80ae4444c945495e125d/tancredi/app/data/"
)
_SNOM_GUIDE = (
    "https://www.cisco.com/c/dam/en/us/td/docs/voice_ip_comm/broadworks/Config/All/"
    "Snom/Snom-IP-Phones-10-1-51-12/PartnerConfigGuide_Snom_IP_Phones.pdf#page=62"
)
# XML field names, filename and model scope only. No third-party template content.
SNOM = {
    **dict.fromkeys(("D140", "D150", "D335", "D710", "D713"), "snom.tmpl"),
    **dict.fromkeys(("D810", "D892", "D895", "SP800"), "snomD8XX.tmpl"),
}
_CISCO = (
    "https://www.cisco.com/c/dam/en/us/td/docs/voice_ip_comm/broadworks/Config/All/Yealink/Yealink-"
)
YEALINK = {
    **dict.fromkeys(
        ("t19p-e2", "t21-e2", "t21p-e2"),
        _CISCO + "T2XX/PartnerConfiguration_Guide_Yealink_T2XX_Series.pdf",
    ),
    **dict.fromkeys(
        ("t30", "t30p", "t31", "t31p", "t33p"),
        _CISCO + "T3XX/PartnerConfigGuide_Yealink_T3X_Series.pdf",
    ),
    "t41u": _CISCO + "T4XX/PartnerConfigurationGuide_Yealink_T4XX_Series.pdf",
    "t44u": "https://support.yealink.com/docs/sip-t44w/manage-configuration-files/470c62f9fe4c47b3af969dafdb965973",
    "cp935w": _CISCO + "CP/PartnerConfigurationGuide_Yealink_CP_Series.pdf",
}


def references(vendor: str, model: str) -> list[str]:
    if vendor == "snom":
        return [
            _SNOM_GUIDE,
            _SNOM_ROOT + f"scopes/snom-{model}.ini",
            _SNOM_ROOT + "templates/" + SNOM[model],
        ]
    return [
        YEALINK[model],
        "https://support.yealink.com/docs/faq/sip-account-configuration/7da55209fa774e3f996e439fdc9833f8",
        "https://support.yealink.com/docs/sip-t73u/server-redundancy/a7a19f9b09aa49f4b6bdaa6481aa6abc",
    ]
