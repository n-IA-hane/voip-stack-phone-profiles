# Catalog contract v1

The integration contains no templates while phone provisioning is disabled.
When enabled, it resolves this repository's `dev` ref to an immutable commit,
fetches `manifest.json`, and fetches only the selected model ZIP. It never
downloads or executes FusionPBX, PHP, Smarty, or Python from a bundle.

`catalog_revision` is SHA256 of canonical UTF-8 JSON (sorted keys, compact
separators, ensure_ascii=false), excluding `catalog_revision` itself.

Each manifest profile has `id`, `vendor`, `family`, `model`, `status` and
qualification. FusionPBX imports identify the pinned `source_commit`.
Profiles based on published device specifications identify the model-specific
references in `capabilities.evidence`. Only `software_validated` has a `bundle` descriptor
with repository-relative `path`, SHA256 and compressed byte `size`. `imported`
profiles carry a reason and are not servable.

Each ZIP contains `profile.json`, `templates/*.jinja2`, `provenance.json`,
`NOTICE` and `LICENSES/MPL-1.1.txt`. Imported profiles also include the
upstream files under `source/`. Only an `outputs` entry
can be served to a phone. `source/` is provenance, never a provisioning route.
Templates use standard Jinja2, no downloaded helpers. Use a restricted
DictLoader, SandboxedEnvironment, StrictUndefined, XML autoescape for XML,
and no autoescape for CFG. Limit rendered outputs to 256 KiB. Validate format
and an output path whitelist after rendering. Only `{mac}` is allowed in output
paths and expands to twelve lowercase hexadecimal digits.

## Normalized input

- `physical`: required `name`, `mac`; `language` is already the vendor value
  from `capabilities.languages` (BCP47-to-vendor mapping), empty means omit;
  optional `language_code` preserves the canonical UI locale. Optional
  `time_zone` is an IANA identifier, default empty means omit clock settings.
- `lines`: objects with integer 1-based `slot`, required `username`, `password`,
  `server`, integer `port`, lowercase `transport` (`udp`, `tcp`, `tls`). Optional
  `auth_username`, `display_name`, `outbound_proxy` default empty; `expires`
  defaults 3600. Empty auth username uses username; empty display name uses
  physical.name. Empty expires uses 3600. Empty outbound proxy is omitted
  except on the Snom D and PA profiles described below, where the transport
  belongs to the outbound server.
- `keys`: string numeric `slot`, `function`, required `dial_target` except for
  `line`, integer 1-based `line`, `label`; optional `subscription_target`,
  `pickup_target` default empty; `event_package` defaults `dialog`.
  `line` and `speed_dial` may instead use an empty value, without a subscription.
  Functions are `line`, `speed_dial`, `blf`, `queue_login`, `queue_pause`, `park`,
  and, only where declared, `park_call`.
  This subset supports one common dial/subscription target; differing values
  fail validation. Separate pickup target is mapped for Yealink and, for BLF
  only, the qualified Fanvil X3U Pro projection. The latter appends the complete
  pickup route after the BLF subtype in `Fkey/Value`, retaining `bc`.
- `retired`: optional mapping containing `keys` and `lines`, each a list of
  canonical positive decimal slot strings. Missing lists default to empty,
  preserving version 1 callers. Slots must be declared by the profile, unique,
  and absent from the active `keys`/`lines` in this revision. A retired key does
  not require an active line or account credentials. Unknown fields and slots
  fail validation. The HA provisioning ledger, not a template, establishes
  historical ownership before supplying these intents.
- `directory.ldap`: `host` (empty means omit), integer `port`, `base_dn`,
  `bind_dn`, `password`, `name_filter`, `number_filter`, `name_attributes`
  (space-separated string), `number_attributes` (space-separated string),
  `display_name` (directory label), optional `display_attribute` defaults
  `displayName`. Default number attributes are `telephonenumber mobile`.
- `provisioning.url` supplies the manual setup URL. An empty value omits the
  setting. Only profiles declaring `provision` map this field.

## Provisioning URLs

A profile can declare `capabilities.delivery`, a mapping from `manual`, `dhcp`
or `pnp` to an exact path in `outputs`. An omitted method uses the phone's
private provisioning directory. A declared path expands the inventory MAC.
The Snom deskphone profiles request the settings file directly. Profiles with
the setting in their source also write the full URL to `setting_server`.
With its full file URL, Snom 360 requests a refresh every 3600 seconds.
An older client that supplies a directory omits both Snom settings.
The 360 profile also declares the `snom_check_sync` resync method for firmware
`8.7.3.25.9`. Its `documented_request` qualification refers to the SIP
request with the explicit `reboot=false` parameter. The resulting download,
settings and uptime require independent observation on that firmware.

Grandstream hardware receives a complete `cfg{mac}.xml` URL via SIP PnP
and a server directory via DHCP or the web configuration. The original
`{mac}.xml` output remains available. The GS Wave softphone keeps its own
profile. The [Zero Config guide](https://documentation.grandstream.com/knowledge-base/zero-config-guide/)
describes the NOTIFY body and the [SIP provisioning guide](https://documentation.grandstream.com/wp-content/uploads/2026/03/SIP-Device-Provisioning-Guide.pdf)
describes boot filenames. Physical polling and application require separate
observations.

All strings reject control characters, including CR/LF, before CFG rendering.
Require byte limits before rendering. Never truncate a key target or label.
Keys must refer to an included configured line. Validate optional features
against capabilities. `phone_profiles/render.py` is the original MIT reference
validator/renderer, not code to download and execute in HA.

## Indexed account templates

The converter implements [zero-based foreach indices](https://smarty-php.github.io/smarty/stable/designers/language-builtin-functions/language-function-foreach/)
for the current value and [nested variable indices](https://www.smarty.net/docs/en/language.syntax.variables.tpl)
such as `$account.{$row.line_number}.sip_transport`. The output stays within
the sparse account fields used by the renderer.

Snom D120, D315, D345, D375, D385, D712, D715, D717, D725, D735, D745,
D765, D785, D812, D815, D862, D865, PA1 and PA1plus expose one identity.
`user_host` carries the registrar and port. `user_outbound` carries the
selected first hop, port and transport. An empty proxy uses the registrar
as the first hop. Only a full provisioning file URL writes `setting_server`.
The D models request `{mac}.xml` and the PA models request `{mac}.cfg`, both
containing XML. These sources offset function keys by the number of lines.
The one-identity profile leaves all keys and their labels untouched.

Yealink T19P, T20P, T22P, T26P and T28P expose a single account through
`sip_server_host`, `sip_server_port`, `transport` and `expires`. This covers
the original models only. The E2 profiles below use indexed settings.
Yealink AX83H and AX86R also expose a single account. CP920, CP925, CP960, CP965,
T31W, T34W, T44W, T48U, T54W, T58V, T58W, T73U, T73W, T74U, T74W, T77U,
T85W, T87W, T88V and T88W expose the first account and the first line key.
All use the MAC-specific CFG file. T44W and T48U map the first registrar port
to `sip_server_port` as in the pinned sources. These profiles have no
hardware qualification or automatic application command.

Nine additional [Snom profiles](phone_profiles/desks.py) use the same
one-identity XML fields with a MAC-specific XML filename. The covered
devices are D140, D150, D335, D710, D713, D810, D892, D895 and SP800.
D892M has no independent mapping. These profiles leave keys and automatic
refresh settings unchanged.

The [Yealink model references](phone_profiles/desks.py) cover T19P E2,
T21 E2, T21P E2, T30, T30P, T31, T31P, T33P, T41U, T44U and CP935W in
SIP mode. Their MAC-specific CFG uses the indexed server settings under
`account.1.sip_server.1` for address, port, transport and expiry.
It leaves line keys alone. An ambiguous T58 hostname still requires the
operator to select the correct phone.

## Gigaset Maxwell desks

Maxwell Basic PRO, Maxwell 2 PRO, Maxwell 3 PRO and Maxwell 4 PRO use
`{mac}.xml` with SIP account zero. **The transport setting affects every
line on the phone.** Choose UDP or TCP only if that transport is suitable
for the whole desk. TLS is rejected. No default line or other account is
assigned. The [model references](phone_profiles/gigaset.py) apply only
to those four desks. DECT bases use a different provisioning procedure.

## X3U Pro caller display

The [X3U Pro manual](https://www.fanvil.com/upload/files/20220518/134146j8vz.pdf#page=114)
describes LDAP lookup. On a physical X3U Pro running 2.12.20 the directory
returned one exact matching entry containing a display name and a valid
JPEG. The phone showed the correct name and number. Its icon matched the
built-in person silhouette pixel for pixel during ringing and after answer.

The XML importer recognizes a separate image property. In firmware
emulation it enabled JPEG processing in the directory reader. On the
physical handset, supplying this extra setting left the call icon
unchanged. The profile keeps the incoming and outgoing name lookups and
omits the experimental device-wide setting.

For outgoing calls the X3U Pro profile declares `connected_pai`. With
**Caller ID Header** set to **PAI-RPID-FROM**, the 2.12.20 firmware's name
selector accepted the display name in P-Asserted-Identity in the 180, 183
and 200 response paths. A display name in To alone left the selected name
empty. This check exercised the firmware's parsed SIP fields offline.
The physical display check above covers incoming calls.

The [2.12.22.2 release](https://fanvil.com/service/doc/soft/p1/xu/x3u%20pro/index.html)
uses the same built-in icon in the equivalent display routine. Its physical
screen has not been tested.

## Fanvil first-line formats

The following profiles configure one identity on SIP1. They omit all other
lines, key assignments, provisioning timers, firmware, network settings and
administrator options. An unassigned device receives no line settings.
No profile in this table enables automatic application, line removal or
key retirement. Each uses the MAC-specific `{mac}.cfg` filename. W611W also
retains its upstream `{mac}.xml` filename with the same XML content.

| Models | File contents | Evidence |
| --- | --- | --- |
| H5, i30, X2P, X3G, X3SP, X4, X4G | XML `VOIP_CONFIG_FILE` version 2.0002 | Per-model [retained sources](upstream/fusionpbx/fanvil) |
| W611W, X7C | XML `sysConf` version 2.0000000000 | Per-model [retained sources](upstream/fusionpbx/fanvil) |
| H2U, H3W, H5W, H6W, V66, X210i | XML `VOIP_CONFIG_FILE` version 2.0002 | [Fanvil X-H partner guide](https://www.cisco.com/c/dam/en/us/td/docs/voice_ip_comm/broadworks/Config/All/Fanvil/Fanvil-X-H-MiddleJ-EVVSXSXTXUXW-XV-Series/Partner_Configuartion_Guide-Fanvil-X-H-MiddleJ-EVVSXSXTXUXW-XV-Series.pdf), pages 7, 27 and 60 to 62 |
| H3, i12, i20S, X2, X3S | Fanvil text version 2.0002 | [Fanvil ISPEC partner guide](https://www.cisco.com/c/dam/en/us/td/docs/voice_ip_comm/broadworks/Config/All/Fanvil/Fanvil-ISPEC/PartnerConfigGuide_Fanvil_ISPEC_Series.pdf), pages 7, 20 and 50 |

UDP and TCP use codes 0 and 1. TLS uses 2 in version 2.0002 and 3 in the
two `sysConf` sources. For normal installations use the same SIP and
authentication username. The i30 source uses the authentication ID for
both names and W611W uses the SIP user ID for both.

The [Fanvil Auto Provision guide](https://www.fanvil.com/upload/files/20220908/14236fj0z8.pdf#page=7)
and [Fanvil configuration example](https://download.fanvil.com/HowTo/FAQ_cn/%E9%85%8D%E7%BD%AE%E6%96%87%E4%BB%B6%E4%BF%AE%E6%94%B9.pdf#page=4)
specify the text framing. The header occupies 62 characters plus CRLF.
The SIP section and its line-list marker precede fixed-width field names.

The [model-specific text profiles](phone_profiles/fanvil.py) also cover
V50G, V61G, V61W, V62G, V62W, W610W, W620W, X301, X301G, X301W, X303,
X303G, X303W, i60, i61, i62, i63, i64 and X3SG Pro. X3SG Pro uses version
2.0002 with 19-byte fields. The others use version 2.0000000000 with
24-byte fields. These 19 profiles use transport values 0, 1 and 3.
The i6x header follows the 64-byte Fanvil rule including CRLF. Physical
acceptance remains unverified.
Tests check the exact bytes, all three transports and the end marker.

For the nine retained models, the compiler extracts the whole first SIP
line and includes its conversion as `source/first-line.jinja2` alongside
the original source. A failure to convert unrelated settings in the complete
file remains visible in the conversion report. For the other 30, each
bundle identifies the exact model and field references in `provenance.json`.
Only the template and technical references are included. These are software
checks. No delivery test or device readback is claimed for these profiles.
Versioned names such as X210i-V2 and V66 Pro need their own evidence.

### Additional first-line models

The [Yealink VP59 source](upstream/fusionpbx/yealink/vp59) tests for the
required password using an extra Smarty output tag. The builder normalizes
that condition before compiling the template. An empty password is rejected
before rendering. The first-line CFG leaves all keys untouched.

The [Snom M100 KLE source](upstream/fusionpbx/snom/M100KLE) uses one
`sip_account/idx` element. The account ID and authentication name must
match. Use the complete `{mac}.xml` URL with firmware supporting the
[Snom M100 XML account schema](https://service.snom.com/plugins/viewsource/viewpagesrc.action?pageId=234344621).
The [M100 KLE manual](https://service.snom.com/download/attachments/234332150/UM_US_M100_KLE_Admin_Provisioning_Manual_en.pdf)
documents SIP PnP URL discovery and a separate model-specific CFG
convention for directory-only URLs. This XML profile does not serve the
legacy text CFG or change handset assignments.

## Optional clock mapping

`capabilities.time_zones` maps supported IANA identifiers to vendor clock data.
An absent or empty mapping supports only an empty `physical.time_zone`.
For a nonempty zone, validation requires exact membership and derives `clock`
from that declared mapping, replacing any caller-supplied `clock`. The data
fields are `code`, `name`, `dst_type` and `dst_location`. Templates use
`clock|default({})` so older version 1 renderers omit the optional block.

Only Fanvil X3U Pro currently declares mappings: `Europe/Rome` uses base
UTC+1 (quarter-hour code4) and automatic DST for Rome locality13; `UTC` and
`Etc/UTC` use code0 with DST disabled. The generated `phone/date` block contains
only `TimeZone`, `TimeZoneName`, `DSTType` and `DSTLocation`. It does not change
NTP servers, date format, manual DST rules or the current time directly.
The base offset remains UTC+1 in summer; the phone applies DST separately.

This is a deliberately partial, extensible mapping, not support for every HA
time zone or every phone model. Unsupported zones fail validation rather than
being guessed from a current UTC offset. Rome locality and mode come from
read-only X3U Pro 2.12.20 options; provisioning application remains separately
qualified. Empty time zones preserve the existing generated configuration.

## Hardware-only inventory and phone features

An empty `lines` list describes an unassigned physical phone. It may generate
declared language, clock and provisioning fields and explicitly retired slots,
but no SIP or LDAP credentials. Keys must still reference configured lines.
This does not create an account or claim that the phone has applied removals.

`park` retains its existing monitor/retrieve BLF behavior. `park_call` explicitly
requests the vendor Call Park action. For Fanvil the suffixes are respectively
`bc` and `c`, from pinned FusionPBX vendor function definitions. The target
number is never changed automatically; monitor a configured slot and use the
configured parking access number for the action. Physical key behavior requires
its own qualification.

Only the X3U Pro source subset declares `dnd_sync=true`. Validation derives the
context flag from that capability, and the template enables per-line
`FeatureSync`. Older renderers without the context flag omit it. The PBX uses
authenticated `as-feature-event` subscriptions for explicit DND ON/OFF and
NOTIFY state; it never infers DND from a busy response. Device application and
synchronization remain separate from software validation.

## Owned slot retirement

Every profile declares boolean `clear_keys` and `disable_lines` capabilities.
An absent flag is false for older profiles. Nonempty retired lists require the
corresponding flag to be exactly true. Both flags are enabled on Fanvil
X3U Pro, Snom 360/720/7xx and Yealink T42U/T43U/T46G/T46S/T46U. The
additional profiles below support key retirement only where indicated. Snom 360
maps P1 through P12 to XML indices 0 through 11 and SIP identities to
indices 1 through 12. Clearing a key or disabling a line only addresses a
position previously managed by the integration. Other profiles without a documented clear operation retain positive
configuration support only. `retirement_evidence` and
`retirement_qualification` distinguish documented commands from the Fanvil
source-based candidate; neither is a physical application acknowledgement.

Only the requested slots are emitted. There is no full-device reset, blanket
key list replacement, boot default change or takeover of unknown slots.

- Yealink keys use explicit `type = 0` (N/A), with `%NULL%` for the value,
  label and extension strings. `%NULL%` resets a parameter to its documented
  default, which is empty for these strings. It must never reset the key type,
  whose factory default can be Line (15). Retired lines use `enable = 0` and
  reset `user_name`, `auth_name` and `password` to their empty defaults.
- Snom keys use `none` under the `functionKeys` sibling of `phone-settings`;
  retired identities use `user_active = off`. Active keys use numeric,
  one-based identity context, while function key indices remain zero-based.
- Fanvil keys use `Type = 0` with empty `Value` and `Title`; retired lines use
  `EnableReg = 0`. Snom and Fanvil line disabling does not claim erasure of
  stored credentials. Sparse clearing on X3U Pro 2.12.20 remains a candidate
  until independently qualified on the device.

Retirement commands are idempotent. The caller must retain a tombstone until
the slot is reused or its removal is independently acknowledged. Download of
a configuration, SIP registration and a prepared file are distinct states;
none alone proves application. Existing phones without an ownership history
must not infer old slots from the profile's total capacity.

## Fanvil memory keys and Snom function keys

Fanvil uses one-based `page` and `position` for the `internal` and `Fkey`
indices respectively. The logical `slot` is a decimal string spanning all
pages. For example, X4U slot `"7"` addresses page 2, key 1. Only a page
with an active or explicitly retired key appears in the XML. Side keys,
soft keys and expansion modules remain untouched.

| Fanvil models | Verified source pages | Slots |
| --- | --- | ---: |
| X4SG | 1 x 6 | 6 |
| X4U, X5U | 5 x 6 | 30 |
| X5S | 5 x 8 | 40 |
| X6, X6U | 5 x 12 | 60 |
| X7 | 4 x 29 | 116 |
| X7A | 3 x 28 | 84 |
| X210 | 3 x 32 | 96 |

The pinned FusionPBX memory-key loops map the None function to
`Type=0` with an empty value. Key retirement is a source-based candidate
for these models. Later pages on X4SG and X7A have inconsistent offsets
in the source and stay unavailable. No entry claims a hardware maximum.

For Snom, the 300 exposes six keys, the 320 twelve, the 720 eighteen
and the 820 four. Logical slot `"1"` maps to `fkey idx="0"`. Explicit
retirement writes `none` only at the selected index. The individual
profiles preserve their existing SIP line limits. The generic family
profiles keep their existing lists.

## Yealink built-in line keys

`key_slots[].slot` remains the decimal string used in `linekey.X`. Paged
profiles also expose `page` and `position` together as one-based integers.
For example, slot `"6"` on a T42U means page 2, position 1. Do not send
page or position to the handset. Omission of both fields means the profile
does not specify a page layout. The SIP line limit stays at one.

| Models | Slots | Pages x positions | Clear owned keys |
| --- | ---: | --- | --- |
| T31G | 2 | | Yes |
| T23G, T23P, T40G, T40P | 3 | | Yes |
| T33G | 12 | 4 x 3 | Yes |
| T41P, T41S, T42G, T42S, T42U | 15 | 3 x 5 | Yes |
| T27G, T43U, T53, T53W | 21 | 3 x 7 | Yes |
| T27P, T52S | 21 | 3 x 7 | No |
| T29G, T46G, T46S, T46U | 27 | 3 x 9 | Yes |
| T54S | 27 | 3 x 9 | No |
| T56A | 27 | | No |
| T58A | 27 | | Yes |
| T48G, T48S, T57W | 29 | | Yes |

The [Yealink DSS key reference](https://support.yealink.com/docs/sip-t42u/dss-keys/711335ef674b43e39937b51d22f7ae2d)
documents the line key counts and type 0 for unused keys. The
[older deployment guide](https://www.yealink.com/upfiles/products/201709/1505282668324.pdf#page=171)
also lists line key indices for T27P, T52S, T54S and T56A. Those four
profiles retain their prior removal restrictions. Programmable keys, page
navigation and expansion modules remain outside the projection.

## Capability and evidence meaning

`max_lines` and `key_slots` bound what the projection can generate. They are
not hardware maxima. Generic profiles use a conservative first-line/first-key
subset where the upstream source demonstrates the parameter structure. Their
`capability_basis` is `upstream_template_subset`. Only vendor-documented values
are named `hardware_max_lines` or `hardware_key_count`.

`software_validated` means compiler, normalized-input rendering, sparse
parameter policy, and XML/CFG validation passed. It does not mean a device has
downloaded/applied it, preserved omitted settings, or passed physical tests.
All current profiles retain `partial_merge_qualification=not_physically_verified`.
The first physical qualification target is Fanvil X3U Pro firmware 2.12.20.

No runtime keypress, call, sound, reboot, reset or PoE action is part of this
contract. HTTP 200 acknowledges transport, not application or a physical effect.

## Grandstream first-line parameters

The first-line mapping uses [Grandstream's published parameter tables](https://www.grandstream.com/support/tools).
Each bundle identifies the reviewed archive, template filename, hashes and
parameter line numbers in `provenance.json`. Where an imported FusionPBX
template also exists, the manufacturer table governs the generated file.
The conversion report still records any unsupported constructs in the full
upstream template. The manufacturer archive itself is not redistributed.

The [model mapping](phone_profiles/grandstream.py) covers 97 first-line
profiles. Exact model names and explicitly named family profiles are separate
choices. No wildcard selects a variant automatically. These profiles
write a MAC-bound XML document with SIP registration enabled on profile 1.
The server address includes the specified port. The device retains its
registration interval. The projection omits keys, codecs, firmware,
network settings and remote application commands.

| Layout | Registration fields | Scope |
| --- | --- | --- |
| Phone | P271, P31, P47, P130, P270, P35, P36, P34, P3 | First identity, including account label |
| Direct FXS | P271, P31, P47, P130, P35, P36, P34, P3 | First FXS identity on the listed single-profile models |
| Shared profile | P271, P31, P47, P130, P4060, P4090, P4120, P4180, P4150, P4595 | First port or DECT account assigned to profile 1 |

On a shared-profile device the registrar and SIP transport apply to **all
ports already using profile 1**. The generated file does not configure other
individual port identities, pair handsets or change call routing. Review the
[HT812/814 guide](https://documentation.grandstream.com/knowledge-base/ht812-ht814-administration-guide/)
or [HT818 guide](https://documentation.grandstream.com/knowledge-base/ht818-administration-guide/)
before using this on an existing installation.

Numeric SIP transport is **P130**. The usual UDP, TCP and TLS codes are
0, 1 and 2. The legacy GXP20xx and GXV300x tables use 1 and 2 for UDP and
TCP and do not support the TLS selection. P183 controls SRTP and is never
written. Existing virtual key profiles retain the named account schema.

Model references include the [GXP, GXV and GRP partner guide](https://www.cisco.com/c/dam/en/us/td/docs/voice_ip_comm/broadworks/Config/All/Grandstream/Grandstream-GXP-GXV-GRP/PartnerConfigGuide_Grandstream_GXP_GXV_GRP_Series.pdf#page=19),
the [GHP61x/62x guide](https://documentation.grandstream.com/knowledge-base/ghp6xx-w-administration-guide/),
[GHP63x guide](https://documentation.grandstream.com/knowledge-base/ghp63x-w-administration-guide/),
[GRP260x guide](https://documentation.grandstream.com/knowledge-base/grp260x-series-administration-guide/),
[GRP261x and related models](https://documentation.grandstream.com/knowledge-base/grp261x-grp262x-grp263x-series-user-guide/),
[GXP16xx guide](https://documentation.grandstream.com/knowledge-base/gxp16xx-series-administration-guide/),
[WP810/822/825 guide](https://documentation.grandstream.com/knowledge-base/wp8xx-administration-guide/)
and [WP8x6 guide](https://documentation.grandstream.com/knowledge-base/wp8x6-administration-guide/).

## Grandstream virtual keys

The GRP2612, GRP2612W, GRP2613, GRP2614, GRP2615, GRP2616, GXP2130,
GXP2135, GXP2140, GXP2160 and GXP2170 named VPK profiles describe four
pages. The first page allows fixed keys. If any dynamic key is assigned,
the entire dynamic bank must be explicitly assigned or retired. The pinned
templates warn that a gap can remove every subsequent key. The renderer
rejects partial dynamic banks and emits None (-1) for retired positions.
Use the full preview before accepting ownership of that bank. The profile
does not disable SIP lines. See the [GRP](https://documentation.grandstream.com/knowledge-base/grp26xx-vpk-virtual-multi-purpose-keys-guide/)
and [GXP](https://documentation.grandstream.com/knowledge-base/vpk-virtual-multi-purpose-keys-guide/) tables.

## Per-line voicemail

Fanvil profiles declaring `line_mailbox` support an optional
`lines[].mailbox_code`. The `mailbox` address or a local star code enables
MWI for that line and sets its voicemail destination. An empty string disables the subscription
and clears the destination. Omission preserves legacy output for active
lines. No mailbox PIN or transcript enters provisioning.
