import Foundation

/// Finds the PosterBoard data container through hotd0g without a pairing file
/// or a loopback VPN. The structural signature is preferred because the
/// container metadata plist is commonly root-only on device.
enum HotdogContainerLocator {
    static let applicationsRoot = "/private/var/mobile/Containers/Data/Application"
    static let fallbackRoots = [
        "/private/var/mobile/Containers/Data/System",
        "/private/var/mobile/Containers/Data/InternalDaemon"
    ]

    private static let storePath = "Library/Application Support/PRBPosterExtensionDataStore"
    private static let secondaryFiles = [
        "Library/Preferences/com.apple.PosterBoard.plist",
        "Library/Preferences/com.apple.PosterBoard.unprotectedUserDefaults.plist"
    ]
    private static let secondaryDirectories = [
        "Library/Caches/com.apple.PosterBoard",
        "Library/Application Support/com.apple.PosterBoard"
    ]

    static func locate() throws -> String {
        // Keep one grant alive for the whole scan; per-child grants are slow and
        // can exhaust the sandbox extension pool on a device with many apps.
        let handle = pb_hotdog_grant(applicationsRoot)
        guard handle >= 0 else { throw BridgeError.message(L10n.text("error.hotdogContainerMissing")) }
        defer { pb_hotdog_release(handle) }
        if let found = try find(in: applicationsRoot,
                                list: { pb_hotdog_list_directory_scoped($0) },
                                isDirectory: { pb_hotdog_is_directory_scoped($0) },
                                exists: { pb_hotdog_file_exists_scoped($0) },
                                readable: { pb_hotdog_is_readable_scoped($0) }) {
            return found
        }
        for root in fallbackRoots where pb_hotdog_is_directory_scoped(root) {
            if let found = try? find(in: root,
                                     list: { pb_hotdog_list_directory_scoped($0) },
                                     isDirectory: { pb_hotdog_is_directory_scoped($0) },
                                     exists: { pb_hotdog_file_exists_scoped($0) },
                                     readable: { pb_hotdog_is_readable_scoped($0) }) {
                return found
            }
        }
        throw BridgeError.message(L10n.text("error.hotdogContainerMissing"))
    }

    static func find(in root: String) throws -> String? {
        try find(in: root,
                 list: { pb_hotdog_list_directory($0) },
                 isDirectory: { pb_hotdog_is_directory($0) },
                 exists: { pb_hotdog_file_exists($0) },
                 readable: { pb_hotdog_is_readable($0) },
                 read: { try? Data(contentsOf: URL(fileURLWithPath: $0)) })
    }

    static func find(in root: String,
                     list: (String) -> [String]?,
                     isDirectory: (String) -> Bool,
                     exists: (String) -> Bool,
                     readable: (String) -> Bool,
                     read: (String) -> Data? = { try? Data(contentsOf: URL(fileURLWithPath: $0)) }) throws -> String? {
        guard let names = list(root) else { return nil }
        let directories = names
            .map { root + "/" + $0 }
            .filter { isDirectory($0) }

        // Highest-confidence structural signature unique to com.apple.PosterBoard.
        for path in directories where isDirectory(path + "/" + storePath) {
            return path
        }

        // Secondary PosterBoard-specific preference and cache paths.
        for path in directories {
            if secondaryFiles.contains(where: { exists(path + "/" + $0) }) ||
                secondaryDirectories.contains(where: { isDirectory(path + "/" + $0) }) {
                return path
            }
        }

        // Fallback to container-manager metadata when it is readable.
        for path in directories {
            let metadata = path + "/.com.apple.mobile_container_manager.metadata.plist"
            guard readable(metadata),
                  let data = read(metadata),
                  let plist = try? PropertyListSerialization.propertyList(from: data, format: nil) as? [String: Any],
                  plist["MCMMetadataIdentifier"] as? String == "com.apple.PosterBoard" else {
                continue
            }
            return path
        }
        return nil
    }
}
