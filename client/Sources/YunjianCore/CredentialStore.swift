import Foundation
import Security

public struct StoredTokens: Codable, Equatable, Sendable {
    public let accessToken: String
    public let refreshToken: String

    public init(accessToken: String, refreshToken: String) {
        self.accessToken = accessToken
        self.refreshToken = refreshToken
    }
}

public protocol CredentialStoring: AnyObject, Sendable {
    func load() -> StoredTokens?
    func save(_ tokens: StoredTokens) throws
    func clear()
}

public enum CredentialStoreError: Error, LocalizedError {
    case unhandledStatus(OSStatus)

    public var errorDescription: String? {
        switch self {
        case .unhandledStatus(let status): "Keychain 操作失败（\(status)）。"
        }
    }
}

/// macOS Keychain-backed storage for access/refresh tokens. Passwords are never persisted.
public final class KeychainCredentialStore: CredentialStoring, @unchecked Sendable {
    private let service: String
    private let account: String

    public init(service: String = "ai.cloudcut.desktop.credentials", account: String = "session") {
        self.service = service
        self.account = account
    }

    private func baseQuery() -> [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account
        ]
    }

    public func load() -> StoredTokens? {
        var query = baseQuery()
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        guard status == errSecSuccess, let data = result as? Data else { return nil }
        return try? JSONDecoder().decode(StoredTokens.self, from: data)
    }

    public func save(_ tokens: StoredTokens) throws {
        SecItemDelete(baseQuery() as CFDictionary)
        var query = baseQuery()
        query[kSecValueData as String] = try JSONEncoder().encode(tokens)
        query[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
        let status = SecItemAdd(query as CFDictionary, nil)
        guard status == errSecSuccess else { throw CredentialStoreError.unhandledStatus(status) }
    }

    public func clear() {
        SecItemDelete(baseQuery() as CFDictionary)
    }
}

/// Test/self-check storage with the same API as Keychain, never touching the login keychain.
public final class InMemoryCredentialStore: CredentialStoring, @unchecked Sendable {
    private let lock = NSLock()
    private var tokens: StoredTokens?

    public init(tokens: StoredTokens? = nil) {
        self.tokens = tokens
    }

    public func load() -> StoredTokens? {
        lock.lock(); defer { lock.unlock() }
        return tokens
    }

    public func save(_ tokens: StoredTokens) throws {
        lock.lock(); defer { lock.unlock() }
        self.tokens = tokens
    }

    public func clear() {
        lock.lock(); defer { lock.unlock() }
        tokens = nil
    }
}

public final class SessionTokenStore: @unchecked Sendable {
    private let lock = NSLock()
    private let persistentStore: CredentialStoring?
    private var accessToken: String?
    private var refreshToken: String?

    public init(store: CredentialStoring? = nil) {
        self.persistentStore = store
        if let saved = store?.load() {
            accessToken = saved.accessToken
            refreshToken = saved.refreshToken
        }
    }

    public var hasSession: Bool {
        lock.lock(); defer { lock.unlock() }
        return accessToken != nil && refreshToken != nil
    }

    public func currentAccessToken() -> String? {
        lock.lock(); defer { lock.unlock() }
        return accessToken
    }

    public func currentRefreshToken() -> String? {
        lock.lock(); defer { lock.unlock() }
        return refreshToken
    }

    public func set(accessToken: String, refreshToken: String) {
        lock.lock()
        self.accessToken = accessToken
        self.refreshToken = refreshToken
        lock.unlock()
        try? persistentStore?.save(StoredTokens(accessToken: accessToken, refreshToken: refreshToken))
    }

    public func clear() {
        lock.lock()
        accessToken = nil
        refreshToken = nil
        lock.unlock()
        persistentStore?.clear()
    }
}
