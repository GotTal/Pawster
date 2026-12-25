import XCTest
@testable import Pawster

final class CompatibilityNoticeTests: XCTestCase {
    func testUnsupportedNoticeWaitsForPolicyDismissal() {
        var state = CompatibilityNoticeState()
        XCTAssertFalse(state.presentIfNeeded(wallpaperSupported: false, policyVisible: true, errorVisible: false, isActive: true))
        XCTAssertFalse(state.hasPresented)
        XCTAssertTrue(state.presentIfNeeded(wallpaperSupported: false, policyVisible: false, errorVisible: false, isActive: true))
    }

    func testBackgroundAndOperationErrorDoNotConsumeTheNotice() {
        var state = CompatibilityNoticeState()
        XCTAssertFalse(state.presentIfNeeded(wallpaperSupported: false, policyVisible: false, errorVisible: false, isActive: false))
        XCTAssertFalse(state.presentIfNeeded(wallpaperSupported: false, policyVisible: false, errorVisible: true, isActive: true))
        XCTAssertFalse(state.hasPresented)
        XCTAssertTrue(state.presentIfNeeded(wallpaperSupported: false, policyVisible: false, errorVisible: false, isActive: true))
    }

    func testNoticeIsNotRepeatedWhenReturningToTheApp() {
        var state = CompatibilityNoticeState()
        XCTAssertTrue(state.presentIfNeeded(wallpaperSupported: false, policyVisible: false, errorVisible: false, isActive: true))
        XCTAssertFalse(state.presentIfNeeded(wallpaperSupported: false, policyVisible: false, errorVisible: false, isActive: false))
        XCTAssertFalse(state.presentIfNeeded(wallpaperSupported: false, policyVisible: false, errorVisible: false, isActive: true))
    }

    func testExactBetaBuildUsesEnginePolicyAndKeepsPairingIndependent() {
        let version = SystemVersion(major: 27, minor: 3, patch: 0)
        var state = CompatibilityNoticeState()

        // Exact build supports both Hotdog and WorseQuery.
        let exactEngines = EnginePolicy.available(
            for: version, build: "24C5037i"
        )
        XCTAssertEqual(exactEngines, [.hotdog, .worseQuery])
        XCTAssertFalse(state.presentIfNeeded(
            wallpaperSupported: !exactEngines.isEmpty,
            policyVisible: false,
            errorVisible: false,
            isActive: true
        ))
        XCTAssertFalse(state.hasPresented)

        // A mismatched build still supports Hotdog.
        let unknownEngines = EnginePolicy.available(
            for: version, build: "24C5037I"
        )
        XCTAssertEqual(unknownEngines, [.hotdog])
        XCTAssertFalse(state.presentIfNeeded(
            wallpaperSupported: !unknownEngines.isEmpty,
            policyVisible: false,
            errorVisible: false,
            isActive: true
        ))
        XCTAssertFalse(state.hasPresented)

        // Settings pairing remains independent of engine compatibility.
        XCTAssertTrue(PairingPolicy.supportsOnDevice(version))

        // A genuinely unsupported build triggers the notice.
        let unsupportedVersion = SystemVersion(
            major: 27, minor: 4, patch: 0
        )
        let unsupportedEngines = EnginePolicy.available(
            for: unsupportedVersion, build: "24D5036H"
        )
        XCTAssertTrue(unsupportedEngines.isEmpty)
        XCTAssertTrue(state.presentIfNeeded(
            wallpaperSupported: !unsupportedEngines.isEmpty,
            policyVisible: false,
            errorVisible: false,
            isActive: true
        ))
        XCTAssertTrue(state.hasPresented)
    }
}
