import Combine
import Foundation

public enum SessionPhase {
    case restoring
    case restoreFailed(String)
    case signedOut
    case choosingTenant(MeDTO)
    case authenticated(MeDTO)
}

@MainActor
public final class SessionViewModel: ObservableObject {
    public let services: AppServices
    @Published public private(set) var phase: SessionPhase = .restoring
    @Published public var errorMessage: String?
    @Published public var infoMessage: String?
    @Published public var isBusy = false

    public init(services: AppServices) {
        self.services = services
        services.client.setSessionCallbacks(
            onRefreshed: { [weak self] session in
                Task { @MainActor [weak self] in self?.sessionRefreshed(session) }
            },
            onInvalidated: { [weak self] in
                Task { @MainActor [weak self] in self?.sessionInvalidated() }
            }
        )
    }

    public var currentProfile: MeDTO? {
        switch phase {
        case .authenticated(let profile), .choosingTenant(let profile): return profile
        default: return nil
        }
    }

    public func restore() async {
        guard !isBusy else { return }
        errorMessage = nil
        guard services.client.tokenStore.hasSession else {
            phase = .signedOut
            return
        }
        isBusy = true
        phase = .restoring
        defer { isBusy = false }
        do {
            let profile = try await services.auth.me()
            phase = .authenticated(profile)
        } catch APIClientError.httpStatus(let code, _, _, _) where code == 401 {
            services.client.tokenStore.clear()
            errorMessage = "会话已过期，请重新登录。"
            phase = .signedOut
        } catch {
            phase = .restoreFailed(error.localizedDescription)
        }
    }

    public func retryRestore() async {
        await restore()
    }

    public func useAnotherAccount() {
        Task { await services.auth.logout() }
        services.client.tokenStore.clear()
        errorMessage = nil
        phase = .signedOut
    }

    public func login(email: String, password: String) async {
        await runAuth {
            let session = try await self.services.auth.login(email: email, password: password)
            self.enterAfterLogin(session)
        }
    }

    public func register(email: String, password: String, displayName: String, tenantName: String) async {
        await runAuth {
            let session = try await self.services.auth.register(
                email: email, password: password, displayName: displayName, tenantName: tenantName
            )
            self.enterAfterLogin(session)
        }
    }

    public func acceptInvitation(token: String, email: String, password: String) async {
        guard !isBusy else { return }
        isBusy = true
        errorMessage = nil
        infoMessage = nil
        var signedInDuringAttempt = false
        defer { isBusy = false }
        do {
            _ = try await services.auth.login(email: email, password: password)
            signedInDuringAttempt = true
            let session = try await services.auth.acceptInvitation(token: token)
            enterAfterLogin(session)
        } catch {
            if signedInDuringAttempt {
                services.client.tokenStore.clear()
                phase = .signedOut
            }
            errorMessage = error.localizedDescription
        }
    }

    public func chooseTenant(_ tenantId: String) async {
        guard let profile = currentProfile else { return }
        if profile.activeTenantId == tenantId, services.client.tokenStore.hasSession {
            phase = .authenticated(profile)
            return
        }
        guard !isBusy else { return }
        isBusy = true
        errorMessage = nil
        defer { isBusy = false }
        do {
            let session = try await services.auth.switchTenant(tenantId)
            phase = .authenticated(session.profile)
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    public func logout() async {
        guard !isBusy else { return }
        isBusy = true
        await services.auth.logout()
        services.client.tokenStore.clear()
        errorMessage = nil
        infoMessage = nil
        phase = .signedOut
        isBusy = false
    }

    @discardableResult
    public func updateDefaultVideoLimit(_ fen: Int) async -> Bool {
        guard case .authenticated(let profile) = phase else { return false }
        errorMessage = nil
        isBusy = true
        defer { isBusy = false }
        do {
            let tenant = try await services.auth.updateTenant(defaultVideoLimitFen: fen)
            let updated = MeDTO(
                user: profile.user,
                activeTenantId: profile.activeTenantId,
                membershipId: profile.membershipId,
                role: profile.role,
                tenant: tenant,
                memberships: profile.memberships
            )
            phase = .authenticated(updated)
            infoMessage = "默认单视频上限已更新；仅影响之后新建的预算账户，历史视频预算仍保留。"
            return true
        } catch {
            errorMessage = error.localizedDescription
            return false
        }
    }

    private func enterAfterLogin(_ session: SessionDTO) {
        let profile = session.profile
        errorMessage = nil
        infoMessage = nil
        if profile.memberships.count > 1 {
            phase = .choosingTenant(profile)
        } else {
            phase = .authenticated(profile)
        }
    }

    private func runAuth(_ operation: @escaping @MainActor () async throws -> Void) async {
        guard !isBusy else { return }
        isBusy = true
        errorMessage = nil
        infoMessage = nil
        defer { isBusy = false }
        do {
            try await operation()
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func sessionRefreshed(_ session: SessionDTO) {
        if case .authenticated = phase {
            phase = .authenticated(session.profile)
        }
    }

    private func sessionInvalidated() {
        services.client.tokenStore.clear()
        if case .signedOut = phase { return }
        if case .restoring = phase { return }
        errorMessage = "会话已过期，请重新登录。"
        phase = .signedOut
    }
}

@MainActor
public final class BudgetViewModel: ObservableObject {
    public let repository: BudgetRepository
    @Published public private(set) var phase: LoadPhase<[BudgetSummaryDTO]> = .idle
    @Published public private(set) var aggregate: BudgetAggregateDTO = .zero
    @Published public var actionMessage: String?
    @Published public var isCreating = false

    public init(repository: BudgetRepository) {
        self.repository = repository
    }

    public var budgets: [BudgetSummaryDTO] {
        if case .loaded(let items) = phase { return items }
        return []
    }

    public func load() async {
        phase = .loading
        do {
            let response = try await repository.listBudgets(limit: 200, offset: 0)
            aggregate = response.aggregate
            phase = .loaded(response.items)
        } catch {
            phase = .failed(error.localizedDescription)
        }
    }

    public func createBudget() async {
        guard !isCreating else { return }
        isCreating = true
        actionMessage = nil
        defer { isCreating = false }
        do {
            let budget = try await repository.createBudget()
            actionMessage = "已创建视频预算账户 \(budget.videoId.prefix(8))…，硬上限 \(MoneyFormat.yuan(budget.limitFen))。"
            await load()
        } catch {
            actionMessage = error.localizedDescription
        }
    }
}

@MainActor
public final class SystemStatusViewModel: ObservableObject {
    public let repository: SystemRepository
    @Published public private(set) var phase: LoadPhase<SystemStatusDTO> = .idle

    public init(repository: SystemRepository) {
        self.repository = repository
    }

    public func load() async {
        phase = .loading
        do {
            phase = .loaded(try await repository.systemStatus())
        } catch {
            phase = .failed(error.localizedDescription)
        }
    }
}

@MainActor
public final class ArchitectureViewModel: ObservableObject {
    public let repository: SystemRepository
    @Published public private(set) var phase: LoadPhase<[ArchitectureStageDTO]> = .idle

    public init(repository: SystemRepository) {
        self.repository = repository
    }

    public func load() async {
        phase = .loading
        do {
            let architecture = try await repository.architecture()
            phase = .loaded(architecture.stages.sorted { $0.code < $1.code })
        } catch {
            phase = .failed(error.localizedDescription)
        }
    }
}

public enum MoneyFormat {
    /// Backend amounts stay integer fen; floating point is only used for two-decimal display.
    public static func yuan(_ fen: Int) -> String {
        String(format: "¥%.2f", Double(fen) / 100.0)
    }
}
