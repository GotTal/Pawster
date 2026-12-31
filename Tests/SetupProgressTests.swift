import XCTest
@testable import Pawster

final class SetupProgressTests: XCTestCase {
    private func settings() -> UserDefaults {
        let name = "Pawster.Setup.Tests." + UUID().uuidString
        addTeardownBlock { UserDefaults.standard.removePersistentDomain(forName: name) }
        return UserDefaults(suiteName: name)!
    }
    @MainActor
    func testNewUserStartsAtInstallationWithoutClaimingAnyPrerequisite() {
        let progress = SetupProgress(defaults: settings())
        XCTAssertEqual(progress.step, .install); XCTAssertTrue(progress.shouldAutoStart)
        XCTAssertFalse(progress.showing); XCTAssertFalse(progress.completed)
        XCTAssertFalse(progress.developerAcknowledged)
    }
    @MainActor
    func testVPNMustActuallyBeConnectedToAdvance() {
        let progress = SetupProgress(defaults: settings()); progress.start()
        XCTAssertTrue(progress.advance(vpnConnected: false))
        XCTAssertEqual(progress.step, .vpn)
        XCTAssertFalse(progress.advance(vpnConnected: false))
        XCTAssertEqual(progress.step, .vpn)
        XCTAssertTrue(progress.advance(vpnConnected: true))
        XCTAssertEqual(progress.step, .developer)
    }
    @MainActor
    func testDeveloperModeIsExplicitConfirmationNotAnAutomaticDetectionClaim() {
        let progress = SetupProgress(defaults: settings())
        progress.advance(vpnConnected: true); progress.advance(vpnConnected: true)
        XCTAssertFalse(progress.advance(vpnConnected: true)); XCTAssertEqual(progress.step, .developer)
        progress.acknowledgeDeveloper(true)
        XCTAssertTrue(progress.advance(vpnConnected: false))
        XCTAssertEqual(progress.step, .pairing, "A reboot can disconnect VPN; pairing completion rechecks it.")
    }
    @MainActor
    func testRestartRestoresStepAndAcknowledgementButNotAPresentedView() {
        let defaults = settings(), progress = SetupProgress(defaults: defaults)
        progress.start(); progress.advance(vpnConnected: true); progress.advance(vpnConnected: true)
        let beforeConfirmation = SetupProgress(defaults: defaults)
        XCTAssertEqual(beforeConfirmation.step, .developer); XCTAssertFalse(beforeConfirmation.developerAcknowledged)
        progress.acknowledgeDeveloper(true); progress.advance(vpnConnected: true)
        let restarted = SetupProgress(defaults: defaults)
        XCTAssertEqual(restarted.step, .pairing); XCTAssertTrue(restarted.developerAcknowledged)
        XCTAssertTrue(restarted.shouldAutoStart); XCTAssertFalse(restarted.showing)
    }
    @MainActor
    func testLaterSuppressesAutomaticPresentationAndManualEntryResumes() {
        let defaults = settings(), progress = SetupProgress(defaults: defaults)
        progress.start(); progress.advance(vpnConnected: false); progress.pause()
        let next = SetupProgress(defaults: defaults)
        XCTAssertFalse(next.shouldAutoStart); XCTAssertEqual(next.step, .vpn)
        next.start()
        XCTAssertTrue(next.showing); XCTAssertFalse(next.deferred); XCTAssertEqual(next.step, .vpn)
    }
    @MainActor
    func testCannotFinishWithoutCurrentVPNAndReadyCredentials() {
        let progress = SetupProgress(defaults: settings())
        progress.advance(vpnConnected: true); progress.advance(vpnConnected: true)
        progress.acknowledgeDeveloper(true); progress.advance(vpnConnected: true)
        XCTAssertFalse(progress.finish(vpnConnected: false, credentialReady: true))
        XCTAssertFalse(progress.finish(vpnConnected: true, credentialReady: false))
        XCTAssertFalse(progress.completed)
        XCTAssertTrue(progress.finish(vpnConnected: true, credentialReady: true))
    }
    @MainActor
    func testCannotSkipToCompletionFromAnotherStepOrWithoutAcknowledgement() {
        let defaults = settings(), progress = SetupProgress(defaults: defaults)
        XCTAssertFalse(progress.finish(vpnConnected: true, credentialReady: true))
        defaults.set("pairing", forKey: "setup.step")
        let restored = SetupProgress(defaults: defaults)
        XCTAssertFalse(restored.finish(vpnConnected: true, credentialReady: true))
    }
    @MainActor
    func testCompletionDoesNotReopenAutomaticallyAndGuideCanStillBeReviewed() {
        let defaults = settings(), progress = SetupProgress(defaults: defaults)
        progress.start(); progress.advance(vpnConnected: true); progress.advance(vpnConnected: true)
        progress.acknowledgeDeveloper(true); progress.advance(vpnConnected: true)
        XCTAssertTrue(progress.finish(vpnConnected: true, credentialReady: true))
        XCTAssertFalse(progress.showing)
        let next = SetupProgress(defaults: defaults)
        XCTAssertTrue(next.completed); XCTAssertFalse(next.shouldAutoStart)
        next.start(); XCTAssertTrue(next.showing)
        next.back(); XCTAssertEqual(next.step, .developer)
    }
    @MainActor
    func testInvalidSavedStepFallsBackAndBackCannotUnderflow() {
        let defaults = settings(); defaults.set("invalid", forKey: "setup.step")
        let progress = SetupProgress(defaults: defaults)
        XCTAssertEqual(progress.step, .install)
        progress.back(); XCTAssertEqual(progress.step.number, 1)
    }
    @MainActor
    func testLocalPocketSetupDoesNotRequireVPNOrPairingAndKeepsNetworkGate() {
        let defaults = settings(), progress = SetupProgress(defaults: defaults)
        progress.start(localOnly: true)
        XCTAssertFalse(progress.finishLocal(targetReady: true))
        progress.acknowledgeDeveloper(true)
        XCTAssertFalse(progress.finishLocal(targetReady: false))
        XCTAssertTrue(progress.finishLocal(targetReady: true))
        XCTAssertTrue(progress.localCompleted); XCTAssertFalse(progress.completed); XCTAssertFalse(progress.showing)
        XCTAssertTrue(SetupProgress(defaults: defaults).localCompleted)
        XCTAssertFalse(SetupProgress(defaults: defaults).completed)
        XCTAssertNil(defaults.object(forKey: "pairingConsentVersion"))
        XCTAssertFalse(progress.finish(vpnConnected: false, credentialReady: false))
    }
    @MainActor
    func testGuideOnlyPersistsProgressFlagsAndDoesNotCreateConsentOrCredentials() {
        let defaults = settings(), progress = SetupProgress(defaults: defaults)
        progress.start(); progress.advance(vpnConnected: true); progress.pause()
        XCTAssertNil(defaults.object(forKey: "acceptedPolicyVersion"))
        XCTAssertNil(defaults.object(forKey: "pairingConsentVersion"))
        XCTAssertNil(defaults.object(forKey: "pin")); XCTAssertNil(defaults.object(forKey: "pairing.plist"))
        let keys = Set(defaults.dictionaryRepresentation().keys.filter { $0.hasPrefix("setup.") })
        XCTAssertEqual(keys, ["setup.step", "setup.pairingDeferred"])
    }
    @MainActor
    func testFirstLocalEngineSkipsAutomaticGuideWithoutConsumingPairingSetup() {
        let progress = SetupProgress(defaults: settings())
        XCTAssertFalse(progress.shouldOfferPairing(requiresPairing: InjectionEngine.pocketTrash.requiresPairing, credentialReady: false))
        XCTAssertFalse(progress.shouldOfferPairing(requiresPairing: InjectionEngine.hotdog.requiresPairing, credentialReady: false, engineSelected: true))
        XCTAssertFalse(progress.showing); XCTAssertFalse(progress.completed); XCTAssertFalse(progress.deferred)
        XCTAssertTrue(progress.shouldOfferPairing(requiresPairing: InjectionEngine.worseQuery.requiresPairing, credentialReady: false, engineSelected: true))
    }
    @MainActor
    func testCompletingLocalGuideDoesNotSuppressLaterPairingGuideAcrossRestart() {
        let defaults = settings(), progress = SetupProgress(defaults: defaults)
        progress.start(localOnly: true); progress.acknowledgeDeveloper(true)
        XCTAssertTrue(progress.finishLocal(targetReady: true))
        let restored = SetupProgress(defaults: defaults)
        XCTAssertTrue(restored.localCompleted); XCTAssertFalse(restored.completed)
        XCTAssertTrue(restored.shouldOfferPairing(requiresPairing: true, credentialReady: false))
        restored.start(); XCTAssertFalse(restored.localOnly); XCTAssertEqual(restored.step, .install)
    }
    @MainActor
    func testPostponingManualLocalGuideDoesNotPostponePairing() {
        let defaults = settings(), progress = SetupProgress(defaults: defaults)
        progress.start(localOnly: true); progress.pause()
        let restored = SetupProgress(defaults: defaults)
        XCTAssertFalse(restored.deferred)
        XCTAssertTrue(restored.shouldOfferPairing(requiresPairing: true, credentialReady: false))
    }
    @MainActor
    func testExplicitEngineSelectionReoffersPostponedPairingButPassiveUpdatesDoNot() {
        let progress = SetupProgress(defaults: settings())
        progress.start(); progress.advance(vpnConnected: false); progress.pause()
        XCTAssertFalse(progress.shouldOfferPairing(requiresPairing: true, credentialReady: false))
        XCTAssertTrue(progress.shouldOfferPairing(requiresPairing: true, credentialReady: false, engineSelected: true))
        progress.start(); XCTAssertEqual(progress.step, .vpn); XCTAssertFalse(progress.deferred)
    }
    @MainActor
    func testReadyCredentialsSkipAutomaticGuideEvenAfterSelectingAPairingEngine() {
        let progress = SetupProgress(defaults: settings())
        for selected in [false, true] {
            XCTAssertFalse(progress.shouldOfferPairing(requiresPairing: true, credentialReady: true, engineSelected: selected))
            XCTAssertFalse(progress.shouldOfferPairing(requiresPairing: false, credentialReady: false, engineSelected: selected))
        }
    }
    @MainActor
    func testAmbiguousLegacyFlagsDoNotClaimPairingCompletionOrConsent() {
        let defaults = settings()
        defaults.set(true, forKey: "setup.completed"); defaults.set(true, forKey: "setup.deferred")
        let progress = SetupProgress(defaults: defaults)
        XCTAssertFalse(progress.completed); XCTAssertFalse(progress.deferred)
        XCTAssertTrue(progress.shouldOfferPairing(requiresPairing: true, credentialReady: false))
        XCTAssertFalse(progress.shouldOfferPairing(requiresPairing: true, credentialReady: true))
        XCTAssertTrue(defaults.bool(forKey: "setup.completed")); XCTAssertTrue(defaults.bool(forKey: "setup.deferred"))
        XCTAssertNil(defaults.object(forKey: "pairingConsentVersion"))
    }
    @MainActor
    func testManualLocalGuidePreservesAnExistingPairingDeferral() {
        let defaults = settings(), progress = SetupProgress(defaults: defaults)
        progress.start(); progress.pause()
        progress.start(localOnly: true); progress.acknowledgeDeveloper(true)
        XCTAssertTrue(progress.finishLocal(targetReady: true))
        XCTAssertTrue(progress.deferred); XCTAssertTrue(SetupProgress(defaults: defaults).deferred)
    }
    @MainActor
    func testEngineChangeAndPausingAHiddenGuideDoNotPersistALaterChoice() {
        let progress = SetupProgress(defaults: settings())
        progress.pause(); XCTAssertFalse(progress.deferred)
        progress.start(); progress.advance(vpnConnected: false); progress.dismissForEngineChange()
        progress.pause(); XCTAssertFalse(progress.deferred); XCTAssertEqual(progress.step, .vpn)
    }
    func testExternalLinksUseOfficialStoreIDAndOnlyOpenVPNWithoutEnablingIt() {
        XCTAssertEqual(SetupLinks.vpnStore.host, "apps.apple.com")
        XCTAssertEqual(SetupLinks.vpnStore.path, "/app/id6755608044")
        XCTAssertEqual(SetupLinks.vpnApp.scheme, "localdevvpn")
        XCTAssertTrue(SetupLinks.vpnApp.host?.isEmpty ?? true); XCTAssertNil(SetupLinks.vpnApp.query)
        XCTAssertEqual(SetupLinks.developerHelp.host, "developer.apple.com")
    }
}
