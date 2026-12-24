struct CompatibilityNoticeState {
    private(set) var hasPresented = false

    mutating func presentIfNeeded(wallpaperSupported: Bool, policyVisible: Bool,
                                 errorVisible: Bool, isActive: Bool) -> Bool {
        guard !hasPresented, !wallpaperSupported, !policyVisible, !errorVisible, isActive else { return false }
        hasPresented = true
        return true
    }
}
