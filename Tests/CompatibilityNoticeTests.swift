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
        let supported = !EnginePolicy.available(for: version, build: "24C5037i").isEmpty
        XCTAssertFalse(state.presentIfNeeded(wallpaperSupported: supported, policyVisible: false, errorVisible: false, isActive: true))
        XCTAssertFalse(state.hasPresented)
        let unknownBuildSupported = !EnginePolicy.available(for: version, build: "24C5037I").isEmpty
        XCTAssertTrue(state.presentIfNeeded(wallpaperSupported: unknownBuildSupported, policyVisible: false, errorVisible: false, isActive: true))
        XCTAssertTrue(PairingPolicy.supportsOnDevice(version))
    }
}
