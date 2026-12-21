import Foundation
import YunjianCore

enum LiveCheckError: Error, CustomStringConvertible {
    case failed(String)
    var description: String {
        switch self { case .failed(let message): return message }
    }
}

func require(_ condition: @autoclosure () -> Bool, _ message: String) throws {
    if !condition() { throw LiveCheckError.failed(message) }
}

@main
@MainActor
struct LiveBackendChecks {
    static func main() async {
        do {
            let base = ProcessInfo.processInfo.environment["CLOUDCUT_LIVE_BASE"] ?? "http://127.0.0.1:8000"
            let email = "swift-live-\(UUID().uuidString.prefix(10).lowercased())@example.com"
            let configuration = APIConfiguration(baseURL: URL(string: base)!)
            let tokenStore = SessionTokenStore(store: InMemoryCredentialStore())
            let services = AppServices(client: APIClient(configuration: configuration, tokenStore: tokenStore))
            let session = SessionViewModel(services: services)
            await session.register(
                email: email,
                password: "SwiftLivePass!2026",
                displayName: "Swift 实联验收",
                tenantName: "Swift 实联租户"
            )
            guard case .authenticated(let profile) = session.phase else {
                throw LiveCheckError.failed("register did not enter authenticated phase: \(session.errorMessage ?? "unknown")")
            }
            try require(profile.role == "owner" && profile.tenant.defaultVideoLimitFen == 1000, "owner/1000 defaults")
            try require(tokenStore.hasSession, "tokens must be present after login")
            let me = try await services.auth.me()
            try require(me.user.email == email && me.tenant.id == profile.tenant.id, "/auth/me roundtrip")

            let status = try await services.system.systemStatus()
            try require(status.database == "ok" && status.redis == "ok", "database/redis status \(status.database)/\(status.redis)")
            try require(status.ffmpeg == "available" && status.budgetHardCapFen == 1000, "ffmpeg/cap status")
            try require(status.paidProviderCallsEnabled == false, "M0 must keep paid provider calls disabled")

            let architecture = try await services.system.architecture()
            try require(architecture.stages.count == 19, "architecture must expose N01..N19")

            // Lower the tenant default via authenticated API, then create a budget account and restore it.
            let loweredOK = await session.updateDefaultVideoLimit(800)
            try require(loweredOK, "lower default limit")
            guard case .authenticated(let lowered) = session.phase else { throw LiveCheckError.failed("limit update phase") }
            try require(lowered.tenant.defaultVideoLimitFen == 800, "lowered limit should be 800")
            let budget = try await services.budgets.createBudget(videoId: "swift-live-\(UUID().uuidString.prefix(8))")
            try require(budget.limitFen == 800 && budget.hardCapFen == 1000 && budget.remainingFen == 800, "budget hard cap fields")
            let restoredOK = await session.updateDefaultVideoLimit(1000)
            try require(restoredOK, "restore default")
            let last = try await services.budgets.listBudgets()
            try require(last.aggregate.budgetCount >= 1 && last.items.contains { $0.id == budget.id }, "budget list aggregate")
            let quote = try await services.budgets.quote(
                budgetId: budget.id,
                items: [QuoteItemRequest(provider: "not-configured", model: "none", capability: "llm", unit: "tokens", quantity: 10)]
            )
            try require(!quote.priced && quote.blockReason == "rate_not_found", "unknown rate must disable paid call")
            let ledger = try await services.budgets.ledger(budgetId: budget.id)
            try require(ledger.total == 0 && ledger.totalChargeFen == 0, "new budget ledger empty")

            await session.logout()
            guard case .signedOut = session.phase else { throw LiveCheckError.failed("logout should enter signedOut") }
            try require(!tokenStore.hasSession, "logout clears tokens")
            let output: [String: Any] = [
                "status": "passed",
                "base": base,
                "registered_owner": true,
                "tenant_limit_roundtrip": [1000, 800, 1000],
                "budget_limit_fen": budget.limitFen,
                "system": ["database": status.database, "redis": status.redis, "ffmpeg": status.ffmpeg, "chromium": status.chromium],
                "stages": architecture.stages.count,
                "unknown_rate": quote.blockReason ?? "",
                "logout": session.phase.isSignedOut
            ]
            let data = try JSONSerialization.data(withJSONObject: output, options: [.sortedKeys])
            print(String(data: data, encoding: .utf8)!)
        } catch {
            fputs("LiveBackendChecks FAILED: \(error)\n", stderr)
            exit(1)
        }
    }
}

private extension SessionPhase {
    var isSignedOut: Bool {
        if case .signedOut = self { return true }
        return false
    }
}
