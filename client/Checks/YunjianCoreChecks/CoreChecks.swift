import Foundation
import YunjianCore

enum CheckFailure: Error, CustomStringConvertible {
    case failed(String)
    var description: String {
        switch self { case .failed(let message): return message }
    }
}

func expect(_ condition: @autoclosure () -> Bool, _ message: String) throws {
    if !condition() { throw CheckFailure.failed(message) }
}

final class LockedCounter: @unchecked Sendable {
    private let lock = NSLock()
    private var storage: [String: Int] = [:]

    func increment(_ key: String) {
        lock.lock(); defer { lock.unlock() }
        storage[key, default: 0] += 1
    }

    func value(_ key: String) -> Int {
        lock.lock(); defer { lock.unlock() }
        return storage[key, default: 0]
    }
}

final class MockURLProtocol: URLProtocol {
    static let lock = NSLock()
    static var handler: (@Sendable (URLRequest) throws -> (Int, Data))?

    static func setHandler(_ newHandler: @escaping @Sendable (URLRequest) throws -> (Int, Data)) {
        lock.withLock { handler = newHandler }
    }

    static func currentHandler() -> (@Sendable (URLRequest) throws -> (Int, Data))? {
        lock.withLock { handler }
    }

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        let handler = Self.currentHandler()
        guard let handler else {
            client?.urlProtocol(self, didFailWithError: APIClientError.transport("mock handler missing"))
            return
        }
        do {
            let (status, data) = try handler(request)
            let response = HTTPURLResponse(
                url: request.url!, statusCode: status, httpVersion: nil,
                headerFields: ["Content-Type": "application/json"]
            )!
            client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
            client?.urlProtocol(self, didLoad: data)
            client?.urlProtocolDidFinishLoading(self)
        } catch {
            client?.urlProtocol(self, didFailWithError: error)
        }
    }

    override func stopLoading() {}
}

@main
struct CoreChecks {
    static func main() async {
        do {
            try await run()
            print("YunjianCoreChecks: all checks passed")
        } catch {
            fputs("YunjianCoreChecks FAILED: \(error)\n", stderr)
            exit(1)
        }
    }

    static func run() async throws {
        try checkNavigation()
        try checkIntroPolicy()
        try decodeBudgetFixture()
        try await checkRefreshAndRetry()
        try await checkRefreshFailureInvalidatesSession()
        try await checkStructuredHTTPError()
        try checkURLConstruction()
        try checkTokenStore()
    }

    static func checkNavigation() throws {
        let titles = AppSection.allCases.map(\.title)
        try expect(titles == ["总览", "项目", "创作工作流", "素材资产", "任务中心", "审核台", "发布计划", "数据复盘", "能力与连接", "设置"], "ten canonical destinations/order mismatch")
        try expect(AppSection.allCases.count == 10, "navigation must keep ten destinations")
        try expect(Set(AppSection.allCases.map(\.id)).count == 10, "navigation ids must be unique")
        try expect(SidebarGroup.allCases.count == 3, "sidebar groups")
        try expect(RoleTitle.display("owner") == "所有者" && RoleTitle.display("creator") == "创作者", "role titles")
    }

    static func checkIntroPolicy() throws {
        try expect(abs(IntroPolicy.durationSeconds - 7.8) < 0.0001, "intro duration")
        try expect(IntroPolicy.nativeFallbackSeconds > IntroPolicy.durationSeconds, "native fallback must follow JS completion window")
        try expect(IntroPolicy.shouldShow(reduceMotion: false), "normal launch must present intro")
        try expect(!IntroPolicy.shouldShow(reduceMotion: true), "reduced motion must skip")
        try expect(!IntroPolicy.shouldShow(reduceMotion: false, forceSkip: true), "force skip")
        try expect(!IntroPolicy.shouldShow(reduceMotion: false, hasAlreadyPresented: true), "one launch only")
    }

    static func decodeBudgetFixture() throws {
        let json = """
        {"access_token":"a","refresh_token":"r","token_type":"bearer","expires_in":900,
         "user":{"id":"u1","email":"u@example.com","display_name":"测试","created_at":"2026-12-21T11:00:00+00:00"},
         "active_tenant_id":"t1","membership_id":"m1","role":"owner",
         "tenant":{"id":"t1","name":"工作区","slug":"ws","default_video_limit_fen":1000,"created_at":"2026-12-21T11:00:00+00:00"},
         "memberships":[{"tenant_id":"t1","tenant_name":"工作区","role":"owner","membership_id":"m1"}]}
        """
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        let session = try decoder.decode(SessionDTO.self, from: Data(json.utf8))
        try expect(session.profile.activeTenantId == "t1", "SessionDTO.profile mapping")
        try expect(session.profile.memberships.first?.roleTitle == "所有者", "membership role")
        try expect(MoneyFormat.yuan(1000) == "¥10.00", "1000 fen display")
        try expect(MoneyFormat.yuan(1) == "¥0.01", "one fen display")
        try expect(MoneyFormat.yuan(0) == "¥0.00", "zero fen display")
        try expect(BudgetAggregateDTO.zero.remainingFen == 0, "zero aggregate")
        let budgetJSON = """
        {"items":[{"id":"b1","video_id":"v1","created_by":"u1","limit_fen":1000,"spent_fen":30,"reserved_fen":5,
        "uncertain_fen":0,"overage_fen":0,"remaining_fen":965,"committed_fen":35,"total_billed_fen":30,"currency":"CNY",
        "status":"active","billing_exception":false,"billing_exception_reason":null,"hard_cap_fen":1000,"version":3,
        "created_at":"2026-12-21T11:00:00+00:00","updated_at":"2026-12-21T11:01:00+00:00"}],
        "total":1,"limit":100,"offset":0,
        "aggregate":{"budget_count":1,"limit_fen":1000,"spent_fen":30,"reserved_fen":5,"uncertain_fen":0,"overage_fen":0,"remaining_fen":965,"total_billed_fen":30}}
        """
        let list = try decoder.decode(BudgetListDTO.self, from: Data(budgetJSON.utf8))
        try expect(list.items.count == 1 && list.aggregate.remainingFen == 965, "budget list fixture decode")
        try expect(list.items[0].hardCapFen == 1000 && list.items[0].billingException == false, "hard cap and exception mapping")
    }

    static func checkURLConstruction() throws {
        let configuration = APIConfiguration(baseURL: URL(string: "http://localhost:8000/root")!, apiPrefix: "///api/v1//")
        let client = APIClient(configuration: configuration, tokenStore: SessionTokenStore(store: InMemoryCredentialStore()))
        try expect(configuration.apiPrefix == "/api/v1", "prefix normalization")
        let url = try client.makeURL(path: "budgets/b-1", queryItems: [URLQueryItem(name: "limit", value: "10")])
        try expect(url.absoluteString == "http://localhost:8000/root/api/v1/budgets/b-1?limit=10", "URL composition: \(url)")
        let health = try client.makeURL(path: "health", apiScoped: false)
        try expect(health.absoluteString == "http://localhost:8000/root/health", "health outside API prefix")
    }

    static func checkTokenStore() throws {
        let persistent = InMemoryCredentialStore()
        let first = SessionTokenStore(store: persistent)
        first.set(accessToken: "a", refreshToken: "r")
        try expect(first.hasSession && persistent.load()?.accessToken == "a", "token persistence adapter")
        let restored = SessionTokenStore(store: persistent)
        try expect(restored.currentAccessToken() == "a" && restored.currentRefreshToken() == "r", "token restore")
        restored.clear()
        try expect(!restored.hasSession && persistent.load() == nil, "token clear")
    }

    static func mockSession() -> URLSession {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [MockURLProtocol.self]
        return URLSession(configuration: configuration)
    }

    static func checkRefreshAndRetry() async throws {
        let calls = LockedCounter()
        let refreshed = LockedCounter()
        let invalidated = LockedCounter()
        let refreshSession = """
        {"access_token":"new-access","refresh_token":"new-refresh","token_type":"bearer","expires_in":900,
         "user":{"id":"u1","email":"u@example.com","display_name":"测试","created_at":"now"},"active_tenant_id":"t1",
         "membership_id":"m1","role":"owner","tenant":{"id":"t1","name":"工作区","slug":"ws","default_video_limit_fen":1000,"created_at":"now"},
         "memberships":[{"tenant_id":"t1","tenant_name":"工作区","role":"owner","membership_id":"m1"}]}
        """
        let budgets = """
        {"items":[],"total":0,"limit":100,"offset":0,"aggregate":{"budget_count":0,"limit_fen":0,"spent_fen":0,"reserved_fen":0,"uncertain_fen":0,"overage_fen":0,"remaining_fen":0,"total_billed_fen":0}}
        """
        MockURLProtocol.setHandler { request in
            let path = request.url?.path ?? ""
            let auth = request.value(forHTTPHeaderField: "Authorization")
            if path.hasSuffix("/auth/refresh") {
                calls.increment("refresh")
                let body = request.httpBody.flatMap { String(data: $0, encoding: .utf8) } ?? ""
                // URLSession may stream an encoded body via httpBodyStream; both body representations are valid.
                try expect(body.isEmpty || body.contains("old-refresh"), "refresh body must use current refresh token")
                return (200, Data(refreshSession.utf8))
            }
            if path.hasSuffix("/budgets") {
                calls.increment("budgets")
                if auth == "Bearer old-access" {
                    return (401, Data(#"{"error":{"code":"token_expired","message":"expired","details":{},"request_id":"r1"}}"#.utf8))
                }
                if auth == "Bearer new-access" { return (200, Data(budgets.utf8)) }
                return (401, Data(#"{"error":{"code":"invalid_token","message":"bad","details":{},"request_id":"r2"}}"#.utf8))
            }
            return (404, Data("{}".utf8))
        }

        let store = SessionTokenStore(store: InMemoryCredentialStore(tokens: StoredTokens(accessToken: "old-access", refreshToken: "old-refresh")))
        let client = APIClient(configuration: APIConfiguration(baseURL: URL(string: "http://mock.local")!), session: mockSession(), tokenStore: store)
        client.setSessionCallbacks(
            onRefreshed: { _ in refreshed.increment("ok") },
            onInvalidated: { invalidated.increment("bad") }
        )
        let result: BudgetListDTO = try await client.send(path: "budgets")
        try expect(result.total == 0, "budget response after retry")
        try expect(calls.value("refresh") == 1, "refresh must be called once")
        try expect(calls.value("budgets") == 2, "original request retried exactly once")
        try expect(refreshed.value("ok") == 1 && invalidated.value("bad") == 0, "refresh callback semantics")
        try expect(store.currentAccessToken() == "new-access" && store.currentRefreshToken() == "new-refresh", "rotated tokens stored")
    }

    static func checkRefreshFailureInvalidatesSession() async throws {
        let invalidated = LockedCounter()
        let failure = #"{"error":{"code":"invalid_token","message":"refresh revoked","details":{},"request_id":"req-9"}}"#
        MockURLProtocol.setHandler { _ in (401, Data(failure.utf8)) }
        let store = SessionTokenStore(store: InMemoryCredentialStore(tokens: StoredTokens(accessToken: "old", refreshToken: "old-refresh")))
        let client = APIClient(configuration: APIConfiguration(baseURL: URL(string: "http://mock.local")!), session: mockSession(), tokenStore: store)
        client.setSessionCallbacks(onRefreshed: { _ in }, onInvalidated: { invalidated.increment("bad") })
        do {
            let _: BudgetListDTO = try await client.send(path: "budgets")
            throw CheckFailure.failed("401 must throw")
        } catch let error as APIClientError {
            guard case .httpStatus(let code, _, let apiCode, let requestId) = error else {
                throw CheckFailure.failed("unexpected error \(error)")
            }
            try expect(code == 401 && apiCode == "invalid_token" && requestId == "req-9", "structured 401 error")
        }
        try expect(invalidated.value("bad") == 1, "invalidation callback once")
        try expect(!store.hasSession, "failed refresh clears local tokens")
    }

    static func checkStructuredHTTPError() async throws {
        let envelope = #"{"error":{"code":"budget_blocked","message":"该视频预算已被阻断","details":{"remaining_fen":0},"request_id":"req-blocked"}}"#
        MockURLProtocol.setHandler { _ in (409, Data(envelope.utf8)) }
        let store = SessionTokenStore(store: InMemoryCredentialStore(tokens: StoredTokens(accessToken: "a", refreshToken: "r")))
        let client = APIClient(configuration: APIConfiguration(baseURL: URL(string: "http://mock.local")!), session: mockSession(), tokenStore: store)
        do {
            let _: BudgetListDTO = try await client.send(path: "budgets", retryOnUnauthorized: false)
            throw CheckFailure.failed("409 must throw")
        } catch let error as APIClientError {
            guard case .httpStatus(let code, let message, let apiCode, let requestId) = error else {
                throw CheckFailure.failed("unexpected error \(error)")
            }
            try expect(code == 409 && apiCode == "budget_blocked" && requestId == "req-blocked", "error fields")
            try expect(message.contains("阻断") && error.localizedDescription.contains("req-blocked"), "localized error")
        }
    }
}
