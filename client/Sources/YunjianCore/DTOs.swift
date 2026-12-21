import Foundation

public struct UserDTO: Codable, Equatable, Sendable {
    public let id: String
    public let email: String
    public let displayName: String
    public let createdAt: String
}

public struct TenantDTO: Codable, Equatable, Sendable {
    public let id: String
    public let name: String
    public let slug: String
    public let defaultVideoLimitFen: Int
    public let createdAt: String
}

public struct MembershipDTO: Codable, Equatable, Identifiable, Sendable {
    public let tenantId: String
    public let tenantName: String
    public let role: String
    public let membershipId: String
    public var id: String { tenantId }

    public var roleTitle: String { RoleTitle.display(role) }
}

public enum RoleTitle {
    public static func display(_ role: String) -> String {
        switch role {
        case "owner": "所有者"
        case "admin": "管理员"
        case "reviewer": "审核员"
        case "creator": "创作者"
        case "operator": "运营"
        default: role
        }
    }
}

public struct MeDTO: Codable, Equatable, Sendable {
    public let user: UserDTO
    public let activeTenantId: String
    public let membershipId: String
    public let role: String
    public let tenant: TenantDTO
    public let memberships: [MembershipDTO]
}

public struct SessionDTO: Codable, Equatable, Sendable {
    public let accessToken: String
    public let refreshToken: String
    public let tokenType: String
    public let expiresIn: Int
    public let user: UserDTO
    public let activeTenantId: String
    public let membershipId: String
    public let role: String
    public let tenant: TenantDTO
    public let memberships: [MembershipDTO]

    public var profile: MeDTO {
        MeDTO(
            user: user,
            activeTenantId: activeTenantId,
            membershipId: membershipId,
            role: role,
            tenant: tenant,
            memberships: memberships
        )
    }
}

public struct RegisterRequest: Encodable, Sendable {
    public let email: String
    public let password: String
    public let displayName: String
    public let tenantName: String
}

public struct LoginRequest: Encodable, Sendable {
    public let email: String
    public let password: String
    public let tenantId: String?

    public init(email: String, password: String, tenantId: String? = nil) {
        self.email = email
        self.password = password
        self.tenantId = tenantId
    }
}

public struct RefreshRequest: Encodable, Sendable {
    public let refreshToken: String
}

public struct SwitchTenantRequest: Encodable, Sendable {
    public let tenantId: String
}

public struct InvitationCreateRequest: Encodable, Sendable {
    public let email: String
    public let role: String
}

public struct InvitationAcceptRequest: Encodable, Sendable {
    public let token: String
}

public struct InvitationDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let email: String
    public let role: String
    public let expiresAt: String
    public let acceptedAt: String?
    public let revokedAt: String?
    public let createdAt: String
}

public struct InvitationCreatedDTO: Codable, Equatable, Sendable {
    public let id: String
    public let email: String
    public let role: String
    public let expiresAt: String
    public let acceptedAt: String?
    public let revokedAt: String?
    public let createdAt: String
    public let token: String
}

public struct TenantUpdateRequest: Encodable, Sendable {
    public let name: String?
    public let defaultVideoLimitFen: Int?
}

public struct BudgetCreateRequest: Encodable, Sendable {
    public let videoId: String?
}

public struct BudgetSummaryDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let videoId: String
    public let createdBy: String
    public let limitFen: Int
    public let spentFen: Int
    public let reservedFen: Int
    public let uncertainFen: Int
    public let overageFen: Int
    public let remainingFen: Int
    public let committedFen: Int
    public let totalBilledFen: Int
    public let currency: String
    public let status: String
    public let billingException: Bool
    public let billingExceptionReason: String?
    public let hardCapFen: Int
    public let version: Int
    public let createdAt: String
    public let updatedAt: String
}

public struct BudgetAggregateDTO: Codable, Equatable, Sendable {
    public static let zero = BudgetAggregateDTO(
        budgetCount: 0, limitFen: 0, spentFen: 0, reservedFen: 0, uncertainFen: 0,
        overageFen: 0, remainingFen: 0, totalBilledFen: 0
    )

    public let budgetCount: Int
    public let limitFen: Int
    public let spentFen: Int
    public let reservedFen: Int
    public let uncertainFen: Int
    public let overageFen: Int
    public let remainingFen: Int
    public let totalBilledFen: Int
}

public struct BudgetListDTO: Codable, Equatable, Sendable {
    public let items: [BudgetSummaryDTO]
    public let total: Int
    public let limit: Int
    public let offset: Int
    public let aggregate: BudgetAggregateDTO
}

public struct QuoteItemRequest: Encodable, Sendable {
    public let provider: String
    public let model: String
    public let capability: String
    public let unit: String
    public let quantity: Int
    public let pricingVariant: String

    public init(provider: String, model: String, capability: String, unit: String, quantity: Int, pricingVariant: String = "default") {
        self.provider = provider
        self.model = model
        self.capability = capability
        self.unit = unit
        self.quantity = quantity
        self.pricingVariant = pricingVariant
    }
}

public struct QuoteRequest: Encodable, Sendable {
    public let items: [QuoteItemRequest]
}

public struct QuoteLineDTO: Codable, Equatable, Sendable {
    public let index: Int
    public let provider: String
    public let model: String
    public let capability: String
    public let unit: String
    public let pricingVariant: String
    public let quantity: Int
    public let priced: Bool
    public let quotedFen: Int?
    public let rateId: String?
    public let pricingVersion: Int?
    public let reason: String?
}

public struct QuoteResponseDTO: Codable, Equatable, Sendable {
    public let budgetId: String
    public let priced: Bool
    public let affordable: Bool
    public let blocked: Bool
    public let blockReason: String?
    public let items: [QuoteLineDTO]
    public let totalFen: Int?
    public let availableFen: Int
    public let shortfallFen: Int?
    public let suggestions: [String]
    public let pricingVersionSet: [Int]
    public let quotedAt: String
}

public struct LedgerEntryDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let budgetId: String
    public let holdId: String?
    public let videoId: String
    public let stageKey: String
    public let attemptNo: Int
    public let provider: String
    public let model: String
    public let metricKind: String
    public let quantity: Int
    public let estimatedFen: Int
    public let actualFen: Int
    public let currency: String
    public let occurredAt: String
    public let entryKind: String
}

public struct LedgerListDTO: Codable, Equatable, Sendable {
    public let items: [LedgerEntryDTO]
    public let total: Int
    public let limit: Int
    public let offset: Int
    public let totalChargeFen: Int
}

public struct SystemStatusDTO: Codable, Equatable, Sendable {
    public let status: String
    public let version: String
    public let environment: String
    public let database: String
    public let redis: String
    public let ffmpeg: String
    public let ffmpegVersion: String?
    public let chromium: String
    public let dashscope: String
    public let minimax: String
    public let voxcpm: String
    public let longcatVideo: String
    public let budgetHardCapFen: Int
    public let budgetCurrency: String
    public let paidProviderCallsEnabled: Bool
    public let m0Notes: [String]
}

public struct HealthDTO: Codable, Equatable, Sendable {
    public let status: String
    public let service: String
    public let environment: String
    public let database: String
    public let executionBackend: String
    public let objectStorageBackend: String
}

public struct ArchitectureStageDTO: Codable, Equatable, Identifiable, Sendable {
    public let code: String
    public let name: String
    public let layer: String
    public var id: String { code }
}

public struct ArchitectureDTO: Codable, Equatable, Sendable {
    public let stages: [ArchitectureStageDTO]
}

public struct APIErrorPayload: Codable, Equatable, Sendable {
    public let code: String
    public let message: String
    public let requestId: String
}

public struct APIErrorEnvelopeDTO: Codable, Equatable, Sendable {
    public let error: APIErrorPayload
}
