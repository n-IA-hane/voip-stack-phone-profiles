# Changelog

## Unreleased

- Enable the separate contact image setting when provisioning the LDAP
  directory on X3U Pro. The configuration change was verified in firmware
  emulation. Physical display confirmation is pending.

- Set up the first line on 43 more desk phones and intercoms. The
  [reference table](README.md#sip-plug-and-play-coverage) distinguishes
  exact profiles from remaining variants. On Gigaset Maxwell desks,
  check the phone-wide SIP transport before applying the profile.
- Document the Fanvil X3U Pro display limitation observed on 2.12.20.
  A successful LDAP photo response did not produce a picture on the screen.

- Enable incoming and outgoing directory lookup on the Fanvil X3U Pro
  when this profile supplies the phone's LDAP server. The phone can request
  a contact thumbnail independently of the optional SIP icon link.

- Set up the first line on 97 additional Grandstream profiles, Yealink VP59
  and XML-capable Snom M100 KLE bases. On multi-port devices review the
  [shared profile settings](CONTRACT.md#grandstream-first-line-parameters).
- Select the SIP transport with Grandstream P130 and leave SRTP unchanged.
  Supply a full XML URL for Grandstream hardware SIP PnP and keep the server
  directory for DHCP and manual configuration.
- Set up the first SIP line on [20 more Fanvil models](CONTRACT.md#fanvil-first-line-formats).
  The catalog selects the documented text or XML format and leaves keys,
  firmware and network settings untouched in the generated file.

- Compare local profiles with the public Yeastar Appliance PnP phone list
  offline, including named variants, kits and firmware requirements.
- Configure the first SIP line on [19 Snom and 27 Yealink models](CONTRACT.md#indexed-account-templates)
  using the retained model templates. Snom D and PA profiles leave function
  keys untouched. The new Yealink profiles include a first line key when
  their source provides one.

- Set shortcuts on individual Fanvil memory pages and on the built-in
  keys of Snom 300, 320, 720 and 820 phones. Clear a managed key without
  sending the rest of the page.

- Select Yealink shortcuts by page and position on supported models.
  Keep the original line key numbers for provisioning and only clear
  explicitly retired positions on models with documented removal support.

- Configure any of the twelve built-in keys and twelve SIP identities on the
  Snom 360. Clearing a managed key or removing a managed line leaves the
  other positions intact. One SIP line can serve all twelve keys.
- Give Snom desk phones the exact settings file for manual setup, DHCP and SIP
  Plug and Play. The 360 stores the file URL and requests an hourly refresh.
  Its firmware 8.7.3.25.9 profile declares the documented SIP configuration
  refresh request. Physical application on this firmware still needs verification.
- Serve `cfg{mac}.xml` for Grandstream hardware boot downloads and retain
  the existing `{mac}.xml` link.
- Declare plain LDAP as the supported mode of the current LDAP projections.
- Reject unsupported LDAPS and StartTLS requests before rendering a phone configuration.
- Keep plain LDAP as the compatibility default for existing contexts and profiles.
- Describe the X3U Pro native HTTP application method and exact firmware scope.
- Qualify that method only for X3U Pro firmware 2.12.20 after a real download,
  native readback and continuous-uptime check. The integration still distinguishes
  an accepted request from verified application; other models and firmware remain
  unqualified.
- Record bidirectional native DND synchronization on that device with a fresh
  SIP subscription. Automatic recovery after a PBX restart is not qualified.

Additional LDAP modes require a verified vendor mapping and qualification.
