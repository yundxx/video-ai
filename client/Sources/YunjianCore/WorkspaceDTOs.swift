import Foundation

public struct WorkspaceCountDTO: Codable, Equatable, Sendable {
    public let active: Int
    public let archived: Int
}

public struct WorkspaceOverviewDTO: Codable, Equatable, Sendable {
    public let projects: WorkspaceCountDTO
    public let videos: WorkspaceCountDTO
    public let assets: WorkspaceCountDTO
    public let activeAuthorizations: Int
}

public struct ProjectDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let name: String
    public let description: String
    public let status: String
    public let createdBy: String
    public let updatedBy: String
    public let archivedBy: String?
    public let archivedAt: String?
    public let createdAt: String
    public let updatedAt: String
    public let version: Int
}

public struct ProjectListDTO: Codable, Equatable, Sendable {
    public let items: [ProjectDTO]
    public let total: Int
    public let limit: Int
    public let offset: Int
}

public struct ProjectWriteRequest: Encodable, Sendable {
    public let name: String
    public let description: String
    public init(name: String, description: String) {
        self.name = name
        self.description = description
    }
}

public struct ProjectUpdateRequest: Encodable, Sendable {
    public let name: String?
    public let description: String?
}

public struct VideoDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let projectId: String
    public let title: String
    public let description: String
    public let targetDurationSeconds: Int?
    public let aspectRatio: String
    public let status: String
    public let createdBy: String
    public let archivedBy: String?
    public let archivedAt: String?
    public let createdAt: String
    public let updatedAt: String
    public let version: Int
    public let budgetId: String
    public let limitFen: Int
    public let spentFen: Int
    public let reservedFen: Int
    public let uncertainFen: Int
    public let overageFen: Int
    public let remainingFen: Int
    public let budgetStatus: String
    public let billingException: Bool
    public let hardCapFen: Int
}

public struct VideoListDTO: Codable, Equatable, Sendable {
    public let items: [VideoDTO]
    public let total: Int
    public let limit: Int
    public let offset: Int
}

public struct VideoCreateRequest: Encodable, Sendable {
    public let title: String
    public let description: String
    public let targetDurationSeconds: Int?
    public let aspectRatio: String
    public init(title: String, description: String, targetDurationSeconds: Int?, aspectRatio: String) {
        self.title = title
        self.description = description
        self.targetDurationSeconds = targetDurationSeconds
        self.aspectRatio = aspectRatio
    }
}

public struct VideoUpdateRequest: Encodable, Sendable {
    public let title: String?
    public let description: String?
    public let targetDurationSeconds: Int?
    public let aspectRatio: String?
    public let clearsTargetDuration: Bool

    enum CodingKeys: String, CodingKey {
        case title, description, targetDurationSeconds, aspectRatio
    }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encodeIfPresent(title, forKey: .title)
        try container.encodeIfPresent(description, forKey: .description)
        try container.encodeIfPresent(aspectRatio, forKey: .aspectRatio)
        if let targetDurationSeconds {
            try container.encode(targetDurationSeconds, forKey: .targetDurationSeconds)
        } else if clearsTargetDuration {
            try container.encodeNil(forKey: .targetDurationSeconds)
        }
    }
}

public struct AssetDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let projectId: String
    public let videoId: String?
    public let name: String
    public let originalFilename: String
    public let mediaType: String
    public let kind: String
    public let sizeBytes: Int
    public let sha256: String
    public let objectKey: String
    public let mediaMetadata: [String: JSONValue]
    public let status: String
    public let source: String
    public let createdBy: String
    public let archivedBy: String?
    public let archivedAt: String?
    public let createdAt: String
    public let updatedAt: String
    public let version: Int
    public let currentVersionId: String?
    public let currentVersionNumber: Int?
    public let activeAuthorizationCount: Int
    public let expiringAuthorizationCount: Int
    public let authorizationState: String
}

public struct AssetListDTO: Codable, Equatable, Sendable {
    public let items: [AssetDTO]
    public let total: Int
    public let limit: Int
    public let offset: Int
}

public struct AssetUploadDTO: Codable, Equatable, Sendable {
    public let asset: AssetDTO
    public let deduplicated: Bool
}

public struct AssetVersionDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let assetId: String
    public let versionNumber: Int
    public let name: String
    public let originalFilename: String
    public let mediaType: String
    public let kind: String
    public let sizeBytes: Int
    public let sha256: String
    public let objectKey: String
    public let mediaMetadata: [String: JSONValue]
    public let createdBy: String
    public let createdAt: String
    public let isCurrent: Bool
    public let activeAuthorizationCount: Int
    public let expiringAuthorizationCount: Int
    public let authorizationState: String
}

public struct AssetVersionListDTO: Codable, Equatable, Sendable {
    public let items: [AssetVersionDTO]
    public let total: Int
    public let limit: Int
    public let offset: Int
}

public struct AssetVersionUploadDTO: Codable, Equatable, Sendable {
    public let asset: AssetDTO
    public let version: AssetVersionDTO
    public let deduplicated: Bool
}

public struct AssetUpdateRequest: Encodable, Sendable {
    public let name: String?
    public let videoId: String?
}

public struct AuthorizationGrantDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let assetId: String
    public let assetVersionId: String?
    public let versionNumber: Int?
    public let subjectType: String
    public let subjectName: String
    public let scopes: [String]
    public let validFrom: String
    public let validUntil: String?
    public let evidenceRef: String
    public let notes: String
    public let status: String
    public let recordStatus: String
    public let grantedBy: String
    public let revokedBy: String?
    public let revokedAt: String?
    public let revokeReason: String?
    public let createdAt: String
    public let updatedAt: String
}

public struct AuthorizationCreateRequest: Encodable, Sendable {
    public let subjectType: String
    public let subjectName: String
    public let scopes: [String]
    public let validFrom: String?
    public let validUntil: String?
    public let evidenceRef: String
    public let notes: String
    public let assetVersionId: String?

    public init(
        subjectType: String,
        subjectName: String,
        scopes: [String],
        validFrom: String?,
        validUntil: String?,
        evidenceRef: String,
        notes: String
    ) {
        self.subjectType = subjectType
        self.subjectName = subjectName
        self.scopes = scopes
        self.validFrom = validFrom
        self.validUntil = validUntil
        self.evidenceRef = evidenceRef
        self.notes = notes
        self.assetVersionId = nil
    }

    public init(
        subjectType: String,
        subjectName: String,
        scopes: [String],
        validFrom: String?,
        validUntil: String?,
        evidenceRef: String,
        notes: String,
        assetVersionId: String?
    ) {
        self.subjectType = subjectType
        self.subjectName = subjectName
        self.scopes = scopes
        self.validFrom = validFrom
        self.validUntil = validUntil
        self.evidenceRef = evidenceRef
        self.notes = notes
        self.assetVersionId = assetVersionId
    }
}

public struct AuthorizationRevokeRequest: Encodable, Sendable {
    public let reason: String
}

public struct MemberDTO: Codable, Equatable, Identifiable, Sendable {
    public let membershipId: String
    public let userId: String
    public let email: String
    public let displayName: String
    public let role: String
    public let status: String
    public let createdAt: String
    public var id: String { membershipId }
}

public struct MemberRoleUpdateRequest: Encodable, Sendable {
    public let role: String
}

public struct VideoSourceDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let videoId: String
    public let assetId: String
    public let assetVersionId: String
    public let role: String
    public let sortOrder: Int
    public let createdBy: String
    public let createdAt: String
    public let assetName: String
    public let originalFilename: String
    public let kind: String
    public let mediaType: String
    public let versionNumber: Int
    public let sha256: String
    public let sizeBytes: Int
}

public struct VideoSourceListDTO: Codable, Equatable, Sendable {
    public let items: [VideoSourceDTO]
    public let total: Int
    public let limit: Int
    public let offset: Int
}

public struct VideoSourceCreateRequest: Encodable, Sendable {
    public let assetId: String
    public let assetVersionId: String?
    public let role: String
    public let sortOrder: Int?
    public init(assetId: String, assetVersionId: String? = nil, role: String, sortOrder: Int? = nil) {
        self.assetId = assetId
        self.assetVersionId = assetVersionId
        self.role = role
        self.sortOrder = sortOrder
    }
}

public struct VideoSourceUpdateRequest: Encodable, Sendable {
    public let role: String?
    public let assetVersionId: String?
    public let sortOrder: Int?
}

public struct VideoSourceReorderRequest: Encodable, Sendable {
    public let sourceIds: [String]
}

public struct VideoSourceRemoveDTO: Codable, Equatable, Sendable {
    public let id: String
    public let videoId: String
    public let removed: Bool
}

public struct AuthenticatedMedia: Equatable, Sendable {
    public let url: URL
    public let headers: [String: String]
}

public enum AuthorizationLabels {
    public static func scope(_ value: String) -> String {
        switch value {
        case "internal_review": "内部审阅"
        case "commercial_use": "商业使用"
        case "edit": "剪辑修改"
        case "publish": "公开发布"
        default: value
        }
    }

    public static func status(_ value: String) -> String {
        switch value {
        case "active": "生效中"
        case "pending": "未生效"
        case "expired": "已过期"
        case "revoked": "已撤销"
        default: value
        }
    }

    public static func subjectType(_ value: String) -> String {
        switch value {
        case "person": "人物/肖像"
        case "voice": "音色/配音"
        case "asset": "素材版权"
        case "other": "其他"
        default: value
        }
    }

    public static func sourceRole(_ value: String) -> String {
        switch value {
        case "visual": "画面"
        case "voiceover": "配音"
        case "music": "音乐"
        case "reference": "参考"
        default: value
        }
    }
}

public enum MediaFormat {
    public static func bytes(_ value: Int) -> String {
        if value < 1024 { return "\(value) B" }
        let kb = Double(value) / 1024.0
        if kb < 1024 { return kb == floor(kb) ? String(format: "%.0f KB", kb) : String(format: "%.1f KB", kb) }
        let mb = kb / 1024.0
        if mb < 1024 { return mb == floor(mb) ? String(format: "%.0f MB", mb) : String(format: "%.1f MB", mb) }
        let gb = mb / 1024.0
        return gb == floor(gb) ? String(format: "%.0f GB", gb) : String(format: "%.1f GB", gb)
    }
}
