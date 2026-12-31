# VoIP Stack phone profiles

Optional, versioned phone provisioning assets for VoIP Stack. The integration
fetches this catalog from its own repository only when the feature is enabled,
then downloads just the selected model bundle at an immutable repository commit.
No templates or bundles are required by the integration while the feature is off.

This repository is prepared for the `dev` branch. A local build is not a
publication, Home Assistant deployment, or phone provisioning action.

## Catalog and evidence

The four imported families are Fanvil, Yealink, Snom and Grandstream, from
FusionPBX commit `07f0d76acd044e8a07d2f87aeb50bf59f856393b`.
The complete retained inventory has 612 UTF-8 files with per-file SHA256 and
Git blob SHA1 in [provenance/fusionpbx.json](provenance/fusionpbx.json).

Two upstream files are deliberately absent:

- Grandstream GDS3710's MAC XML contains a static TLS private key.
- GXP2160's OpenDocument label template is not a text provisioning asset.

No firmware, logos, sounds or fonts are imported. URLs or vendor fields in an
original source do not authorize fetching those other assets or writing those
settings. The sparse output templates omit network/DNS, administrator passwords,
volume, codecs and firmware settings entirely.

[manifest.json](manifest.json) lists every imported model/family profile.
`imported` profiles are visible with a reason but have no downloadable bundle.
`software_validated` profiles passed normalized-input rendering, output-format
and sparse-parameter tests. The builder compiles the retained Smarty portions
used by a projection or checks the documented manufacturer parameter map.
Unsupported full-template conversions remain visible in the conversion report.
Physical provisioning and partial-merge behavior require device tests.

Generic profiles deliberately expose a conservative first-line/first-key
projection where the source demonstrates the mapping. These are software
projection limits, not a claim about hardware capacity. X3U Pro declares six
lines and three physical keys from its official datasheet, with a 31-byte target
limit from the observed firmware UI. It is the first intended physical test
target, not the only model users may select. The Snom 360 profile covers the
twelve built-in P1-P12 keys and the twelve SIP identities exposed by firmware
8.7.3.25.9. Each key can use the same line or a different configured line.

The [Fanvil and Snom key ranges](CONTRACT.md#fanvil-memory-keys-and-snom-function-keys)
cover paged memory keys on selected Fanvil models and built-in Snom
function keys. Only positions explicitly requested are written.

The [Yealink line key table](CONTRACT.md#yealink-built-in-line-keys) lists
supported positions, page layouts and removal permissions by model. For
example, you can configure a T42U shortcut on page 3 without rewriting
the keys on pages 1 and 2.

The [Fanvil first-line profiles](CONTRACT.md#fanvil-first-line-formats)
add 39 models with a single SIP identity. Nine use each model's retained
SIP section. The remaining 30 have model-specific references in the
bundle metadata. These profiles omit unrelated settings and expose no key
management or remote application commands.

The [Grandstream first-line profiles](CONTRACT.md#grandstream-first-line-parameters)
use the manufacturer's parameter tables for phones, conference devices,
DECT bases and analog adapters. The [parameter inventory](provenance/grandstream-parameters.json)
records the checksums and parameter locations in 34 versioned templates.
The [model list](phone_profiles/grandstream.py) assigns each profile to its
reference file. All 51 Grandstream phones and adapters in the reviewed
Yeastar PnP tables have an exact profile.

## SIP Plug and Play coverage

The [offline device list](provenance/yeastar-pnp.csv) records the model names
and firmware requirements from the [Yeastar P-Series Appliance Edition
matrix](https://help.yeastar.com/en/p-series-appliance-edition/administrator-guide/auto-provisioning-supported-devices.html)
reviewed on 2026-12-28. It keeps 460 of its PnP phone rows, from 15 vendors,
and excludes the separate gateway section. A `>=` prefix marks a minimum
version. Other fields retain the specified version or model qualifier.
The PBX version refers to Yeastar.

The comparison expands slash-separated models and parenthesized variants or
kits, keeping each original row. A kit can be missing even if its base has a
profile. Case, spaces, underscores and hyphens are normalized within each
vendor. Yealink's `SIP-` prefix and Snom's `PA1+` spelling are recognized.
Suffixes such as E2, Pro and V2 remain significant. A family template
alone does not establish support for an individual model.

| Vendor | PnP rows | Variants | Installable | Source only | No exact profile |
| --- | ---: | ---: | ---: | ---: | ---: |
| Yealink | 73 | 80 | 66 | 0 | 14 |
| Fanvil | 147 | 155 | 61 | 0 | 94 |
| Grandstream | 51 | 51 | 51 | 0 | 0 |
| Snom | 41 | 43 | 25 | 0 | 18 |
| Gigaset | 13 | 15 | 4 | 0 | 11 |
| Other 10 vendors | 135 | 135 | 0 | 0 | 135 |
| **Total** | **460** | **479** | **207** | **0** | **272** |

Of these 460 rows, 199 have a bundle for every named model. Three
have partial coverage (W60B, W70B and D892). The remaining 258 have no
exact profile.

Across the full catalog, 306 of 325 profiles have installable bundles.
The inventory includes 202 profiles with pinned FusionPBX sources. The other
123 use published documentation and model-specific references for Fanvil
(30), Grandstream (69), Snom (9), Yealink (11) and Gigaset (4).
See [first-line settings and limitations](CONTRACT.md#indexed-account-templates),
including the phone-wide transport setting on Maxwell desks.
Matching a bundle to the Yeastar list proves a model name match and local
software coverage. The phone's PnP announcement, download, application and
registration each require separate verification.

Print the comparison offline with either command.

```sh
python -m phone_profiles.yeastar
python -m phone_profiles.yeastar --csv
```

Only an explicit refresh reads the public site. A saved HTML page also
supports a fully offline update. Vendors outside the reviewed list are named
and left out. Review the inventory diff, counts and snapshot digest in
`tests/test_yeastar.py` before accepting a new snapshot.

```sh
python -m phone_profiles.yeastar --refresh
python -m phone_profiles.yeastar --html saved-appliance-matrix.html
```

To check the Grandstream table references independently, download the
[reviewed configuration template package](https://www.grandstream.com/hubfs/Support%20Tools/config-template-12152026.zip)
from [Grandstream Tools](https://www.grandstream.com/support/tools).
Run the following command against the local archive. It verifies the
package and member hashes, SIP field meanings and parameter line numbers
in memory. The ordinary build and tests require no vendor download.

```sh
python -m phone_profiles.grandstream config-template-12152026.zip
```

**Gigaset A540 IP.** This base is outside the Yeastar PnP list. The
[Gigaset manual](https://gse.gigaset.com/fileadmin/legacy-assets/CustomerCare/Manuals/A5x/A540IP/A31008-M2607-R601-1-TE19_en_GR.pdf)
describes provider-assisted setup with an activation code and a TLS download.
The [Gigaset provisioning examples](https://pro-wiki.gigaset.com/bin/view/GPPPO/Documentation/Whitepapers/Provisioning%20step%20by%20step/Autoprovisioning%20Templates/)
cover other product lines. There is no verified A540 IP template or local
file request format here. DHCP recognition can identify a base for inventory.

## Build and verify

Use Python 3.12 or newer in an environment with Jinja2 and pytest:

```sh
python -m phone_profiles.build
python -m pytest -q
```

The normal build is offline. It reads retained originals, records conversion
results, emits canonical metadata and deterministic ZIP files, and never contacts
a phone, HA, a provisioning server, or a SIP endpoint.

An explicit maintainer-only re-import uses the authenticated GitHub CLI and the
fixed upstream commit, without cloning or extracting a tar archive:

```sh
python -m phone_profiles.import_fusionpbx
```

The shared compiler supports its documented Smarty subset, including conditionals,
`isset`, PHP false values including `"0"`, loops, assignment, literal/strip blocks
and selected modifiers. It does not run PHP/Smarty. The seven-sample differential
tests compare effective fields against pinned original expressions plus explicit
expected values. They do not claim execution in the upstream PHP Smarty engine.

## Integration contract

See [CONTRACT.md](CONTRACT.md). Only declared `outputs` may be served to a phone.
`source/`, notices and licenses in a ZIP are included for provenance and source
availability. They are never provisioning endpoints. Templates accept the common
physical/lines/keys/directory context; no vendor Python is downloaded into HA.

Fetch, applied configuration, live SIP registration, BLF behavior and physical
keypress behavior are different evidence levels. HTTP 200 does not prove an
action occurred. Physical testing requires its own explicit test session and
independent LCD/SIP/HA observations. Provisioning never invokes test calls, keys,
resets, audio or PoE automatically, and sends no explicit reboot command.

### Directory modes and application capabilities

The current LDAP projections declare `ldap_modes: ["plain"]`. Existing contexts
default to plain LDAP. A requested TLS mode is rejected until that profile has
a verified vendor mapping; it is never silently rendered as a plain connection.

The X3U Pro looks up the caller's name in the provisioned LDAP directory.
On firmware 2.12.20 the call screen shows the built-in person icon during
ringing and after answer. See the [physical display check](CONTRACT.md#x3u-pro-caller-display).

For outgoing calls, the profile requests the connected name from VoIP Stack
in SIP responses. This setting leaves the XML sent to the handset unchanged.

The X3U Pro profile qualifies its native HTTP application command only for
firmware 2.12.20. A controlled device test observed the requested download,
matching revision, continuous uptime and selected settings preserved after
application. No other model or firmware is qualified by this result.
The HA integration requires explicit administrative credentials and an idle,
current owner before using this method. Its `requested` state acknowledges the
command, not verified adoption of every setting. DND synchronization passed in
both directions after a fresh SIP subscription; automatic subscription recovery
after a PBX restart remains unqualified. Software validation alone does not
enable automatic application for other profiles.
Changing the global catalog does not change an existing phone's pinned revision.

## Licenses

Original tooling is MIT. Imported and derived template source remains MPL 1.1.
See [LICENSE](LICENSE), [NOTICE](NOTICE), [MPL 1.1](LICENSES/MPL-1.1.txt), and the
upstream project notice. Per-file notices were absent upstream; this is recorded,
not treated as public-domain status. Source and dated modification information
are included in each model bundle. Asset distribution does not relicense the
integration core or its original tools.
