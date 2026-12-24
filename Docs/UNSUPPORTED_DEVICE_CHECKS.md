# Unsupported-system notice and controls

The 0.3.2 test change starts from v0.3.1, commit
`728fb6f69f4d640e22557ff61ef9bd8e4cee6e0f` (release build 29).
It uses the existing `EnginePolicy` version and exact-build rules; it does not
extend device or OS support. Test packages retain the production Bundle ID and
replace an existing installation.

When no wallpaper engine is available, the app offers a compatibility alert once
per launch, after the policy sheet or an existing operation error is dismissed
and the app is active. An inline notice on Wallpapers, Connection, Settings and
History lets the user reopen the explanation.

Wallpaper path queries, validation, installation, system UI refresh and automatic
refresh controls are disabled on unsupported systems. History device recovery,
registration refresh and rollback controls also require the record's original
engine to remain available. The model rejects unsupported system UI refresh and
AirTraffic recovery calls. Existing installation and receipt checks remain in
place. Local data, local Pocket cleanup and pairing retain their existing consent
and availability rules; successful pairing does not enable wallpaper operations.

## Initial Linux validation (historical)

- Localization and bundled-document checks passed: two language packs, 464 keys.
- Repository checks passed.
- All 12 existing Python tests passed, including synthetic Ed25519/SHA-256
  verification and rejection of modified artifacts.
- The existing public release certificate's pinned fingerprint and self-signature
  were verified.
- `Scripts/build-ipa.sh` stopped with `Install XcodeGen before building.`
- `Scripts/build-core.sh` stopped with `Requires macOS and Xcode.`
- Xcode, Apple SDKs and the simulator are unavailable here. The four new Swift
  notice-state tests and the full iOS build/UI tests have not run on this machine.
- The official release-signing backend rejected the Linux platform: private-key
  operations require the original Windows signing user's DPAPI context. No
  signing bindings or repository private-key blob were present. No replacement
  release key was generated, no Apple signing was performed, and no IPA or real
  release signature was produced by these checks.

The signing-migration follow-up adds an encrypted PKCS#8 backend. All 21 Python
tests pass with synthetic keys, including DPAPI export simulation, preservation
of the original identity, portable signing and rejection of a wrong key or
passphrase. Actual export still requires the original Windows account, and
official-key migration/signing remains pending secure transfer and an interactive
passphrase check. See [key migration](KEY_MIGRATION.md).

The statements above record the initial checks and their limits at that time.
Subsequent work migrated the original release identity to encrypted PKCS#8 and
used it for the published 0.3.2 Beta releases. Beta 3's
[native build 44](https://github.com/GotTal/Pawster/actions/runs/51290451624)
passed 153 Swift tests, 18 Rust tests (run twice), and 26 Python tests. Its public
IPA and manifest signatures were independently verified with Python and OpenSSL,
including a fresh download of the published attachments. These later automation
and signing results do not establish real-device acceptance.

## iOS acceptance still required

1. On an unsupported version/build, verify the alert appears after either
   accepting or declining the policy sheet. Dismissing it, changing tabs and
   returning from the background must not repeat it during that launch.
2. Confirm that a pending operation error finishes before the notice appears,
   and that each inline notice can reopen it. Check English, Simplified Chinese,
   large text and VoiceOver.
3. Verify the disabled wallpaper/system actions and the disabled automatic-refresh
   toggle, including a previously saved enabled preference. Local browsing,
   deletion and consent controls must remain available under their existing rules.
4. Compare a supported system, an unsupported system and the exact 27.3 beta build
   exception. Do not widen the exception to other builds. Supported pairing must
   remain independent of wallpaper availability.
5. Open history with a record whose original engine is unavailable even though
   another engine is supported. Its system recovery actions must be disabled;
   local cleanup must remain available where applicable.

No real-device connection, wallpaper write, rollback or system refresh was run as
part of the Linux checks. Device actions require separate user authorization.
