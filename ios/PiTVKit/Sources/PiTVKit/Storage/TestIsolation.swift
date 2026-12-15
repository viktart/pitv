import Foundation

/// Keeps UI-test launches from damaging the preferences of a real install (E17-S01).
///
/// The real-device suite runs on the owner's daily iPhone. A test launch must start from clean preferences, but deleting
/// them would lose the owner's layout, surface and keyboard choices. So a test launch moves the app's preference domain
/// aside (once, the first test launch after a normal one) and clears it; the next normal launch puts it back exactly.
/// The Keychain is never involved: test launches keep their token in memory.
public struct TestIsolation {
    private let defaults: UserDefaults
    private let domain: String
    private let backup: UserDefaults
    private let backupName: String

    private static let savedKey = "saved"
    private static let domainKey = "domain"

    /// `domain` is the persistent domain to protect (the bundle id for `UserDefaults.standard`).
    public init(defaults: UserDefaults = .standard, domain: String, backupSuite: String? = nil) {
        self.defaults = defaults
        self.domain = domain
        backupName = backupSuite ?? "\(domain).uitest-backup"
        backup = UserDefaults(suiteName: backupName) ?? .standard
    }

    /// Whether a moved-aside copy is waiting to be restored.
    public var hasBackup: Bool { backup.bool(forKey: Self.savedKey) }

    /// Test launch: keep the first copy of the real preferences (never overwrite it with test state), then start clean.
    public func enterTestLaunch() {
        if !hasBackup {
            backup.set(defaults.persistentDomain(forName: domain) ?? [:], forKey: Self.domainKey)
            backup.set(true, forKey: Self.savedKey)
        }
        defaults.removePersistentDomain(forName: domain)
    }

    /// Normal launch: if a test run left the real preferences aside, put them back and forget the copy.
    @discardableResult
    public func restoreAfterTests() -> Bool {
        guard hasBackup else { return false }
        defaults.setPersistentDomain(backup.dictionary(forKey: Self.domainKey) ?? [:], forName: domain)
        backup.removePersistentDomain(forName: backupName)
        return true
    }
}
