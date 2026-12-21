import Foundation

public final class AuthRepository: @unchecked Sendable {
    public let client: APIClient

    public init(client: APIClient) {
        self.client = client
    }

    public func register(email: String, password: String, displayName: String, tenantName: String) async throws -> SessionDTO {
        let request = RegisterRequest(email: email, password: password, displayName: displayName, tenantName: tenantName)
        let session: SessionDTO = try await client.send(path: "auth/register", body: request, authenticated: false)
        client.tokenStore.set(accessToken: session.accessToken, refreshToken: session.refreshToken)
        return session
    }

    public func login(email: String, password: String) async throws -> SessionDTO {
        let request = LoginRequest(email: email, password: password)
        let session: SessionDTO = try await client.send(path: "auth/login", body: request, authenticated: false)
        client.tokenStore.set(accessToken: session.accessToken, refreshToken: session.refreshToken)
        return session
    }

    public func me() async throws -> MeDTO {
        try await client.send(path: "auth/me")
    }

    public func switchTenant(_ tenantId: String) async throws -> SessionDTO {
        let session: SessionDTO = try await client.send(path: "auth/switch-tenant", body: SwitchTenantRequest(tenantId: tenantId))
        client.tokenStore.set(accessToken: session.accessToken, refreshToken: session.refreshToken)
        return session
    }

    public func acceptInvitation(token: String) async throws -> SessionDTO {
        let session: SessionDTO = try await client.send(path: "invitations/accept", body: InvitationAcceptRequest(token: token))
        client.tokenStore.set(accessToken: session.accessToken, refreshToken: session.refreshToken)
        return session
    }

    public func createInvitation(email: String, role: String) async throws -> InvitationCreatedDTO {
        try await client.send(path: "invitations", body: InvitationCreateRequest(email: email, role: role))
    }

    public func updateTenant(name: String? = nil, defaultVideoLimitFen: Int? = nil) async throws -> TenantDTO {
        try await client.send(
            path: "tenants/current",
            method: "PATCH",
            body: TenantUpdateRequest(name: name, defaultVideoLimitFen: defaultVideoLimitFen)
        )
    }

    public func logout() async {
        defer { client.tokenStore.clear() }
        guard let refresh = client.tokenStore.currentRefreshToken() else { return }
        try? await client.sendWithoutResponse(path: "auth/logout", body: RefreshRequest(refreshToken: refresh))
    }
}

public final class BudgetRepository: @unchecked Sendable {
    public let client: APIClient

    public init(client: APIClient) {
        self.client = client
    }

    public func listBudgets(limit: Int = 100, offset: Int = 0) async throws -> BudgetListDTO {
        try await client.send(path: "budgets", queryItems: [
            URLQueryItem(name: "limit", value: String(limit)),
            URLQueryItem(name: "offset", value: String(offset))
        ])
    }

    public func createBudget(videoId: String? = nil) async throws -> BudgetSummaryDTO {
        try await client.send(path: "budgets", body: BudgetCreateRequest(videoId: videoId))
    }

    public func quote(budgetId: String, items: [QuoteItemRequest]) async throws -> QuoteResponseDTO {
        try await client.send(
            path: "budgets/\(APIClient.pathSegment(budgetId))/quote",
            body: QuoteRequest(items: items)
        )
    }

    public func ledger(budgetId: String, limit: Int = 100, offset: Int = 0) async throws -> LedgerListDTO {
        try await client.send(path: "budgets/\(APIClient.pathSegment(budgetId))/ledger", queryItems: [
            URLQueryItem(name: "limit", value: String(limit)),
            URLQueryItem(name: "offset", value: String(offset))
        ])
    }
}

public final class SystemRepository: @unchecked Sendable {
    public let client: APIClient

    public init(client: APIClient) {
        self.client = client
    }

    public func systemStatus() async throws -> SystemStatusDTO {
        try await client.send(path: "system/status")
    }

    public func architecture() async throws -> ArchitectureDTO {
        try await client.send(path: "architecture")
    }
}

public final class AppServices: @unchecked Sendable {
    public let client: APIClient
    public let auth: AuthRepository
    public let budgets: BudgetRepository
    public let system: SystemRepository
    public let workspace: WorkspaceRepository
    public let workflow: WorkflowRepository

    public init(client: APIClient) {
        self.client = client
        self.auth = AuthRepository(client: client)
        self.budgets = BudgetRepository(client: client)
        self.system = SystemRepository(client: client)
        self.workspace = WorkspaceRepository(client: client)
        self.workflow = WorkflowRepository(client: client)
    }
}
