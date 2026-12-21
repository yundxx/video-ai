import Foundation

public struct WorkflowDefinitionDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let name: String
    public let version: Int
    public let status: String
    public let definition: [String: JSONValue]
    public let checksum: String
    public let createdAt: String
    public let publishedAt: String?
}

public struct WorkflowRevisionDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let runId: String
    public let revisionNumber: Int
    public let parentRevisionId: String?
    public let triggerType: String
    public let triggerReason: String
    public let inputJson: [String: JSONValue]
    public let createdAt: String
}

public struct WorkflowTaskDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let runId: String
    public let revisionId: String
    public let nodeKey: String
    public let stageCode: String
    public let stageName: String
    public let status: String
    public let attempt: Int
    public let maxAttempts: Int
    public let inputRevision: Int
    public let outputJson: [String: JSONValue]
    public let attemptInfo: String?
    public let errorCode: String?
    public let errorMessage: String?
    public let leaseOwner: String?
    public let leaseToken: Int?
    public let createdAt: String
    public let updatedAt: String?
    public let runTitle: String?
    public let runStatus: String?
    public let currentRevision: Int?
}

public struct WorkflowArtifactDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let runId: String
    public let revisionId: String
    public let taskId: String
    public let kind: String
    public let name: String
    public let mimeType: String
    public let sizeBytes: Int
    public let sha256: String
    public let metadataJson: [String: JSONValue]
    public let createdAt: String
}

public struct WorkflowReviewDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let taskId: String
    public let artifactId: String?
    public let revisionId: String
    public let decision: String
    public let reason: String
    public let decidedBy: String
    public let createdAt: String
}

public struct WorkflowRunDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let projectId: String
    public let videoId: String
    public let definitionId: String
    public let definitionVersion: Int
    public let title: String
    public let inputJson: [String: JSONValue]
    public let status: String
    public let currentRevision: Int
    public let errorMessage: String?
    public let createdAt: String
    public let updatedAt: String?
    public let completedAt: String?
}

public struct WorkflowRunDetailDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let projectId: String
    public let videoId: String
    public let definitionId: String
    public let definitionVersion: Int
    public let title: String
    public let status: String
    public let currentRevision: Int
    public let errorMessage: String?
    public let createdAt: String
    public let completedAt: String?
    public let revision: WorkflowRevisionDTO?
    public let tasks: [WorkflowTaskDTO]
    public let artifacts: [WorkflowArtifactDTO]
    public let reviews: [WorkflowReviewDTO]
}

public struct WorkflowRunListDTO: Codable, Equatable, Sendable {
    public let items: [WorkflowRunDTO]
    public let total: Int
    public let limit: Int
    public let offset: Int
}

public struct WorkflowRunCreateRequest: Encodable, Sendable {
    public let title: String
    public let inputJson: [String: JSONValue]
    public init(title: String, inputJson: [String: JSONValue]) {
        self.title = title
        self.inputJson = inputJson
    }
}

public struct WorkflowDefinitionCreateRequest: Encodable, Sendable {
    public let name: String
    public let definition: [String: JSONValue]
    public let publish: Bool
}

public struct WorkflowDefinitionUpdateRequest: Encodable, Sendable {
    public let name: String?
    public let definition: [String: JSONValue]
}

public struct WorkflowReviewRequest: Encodable, Sendable {
    public let decision: String
    public let reason: String
    public let artifactId: String?
}

public struct PublishPackageDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let runId: String
    public let artifactId: String
    public let title: String
    public let description: String
    public let platform: String
    public let scheduledAt: String?
    public let manifestJson: [String: JSONValue]
    public let packageSha256: String
    public let createdAt: String
}

public struct PublishReceiptDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let packageId: String
    public let attemptNo: Int
    public let outcome: String
    public let receiptJson: [String: JSONValue]
    public let createdAt: String
}

public struct PublishPlanDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let runId: String
    public let videoId: String
    public let title: String
    public let description: String
    public let platform: String
    public let scheduledAt: String?
    public let status: String
    public let createdAt: String
    public let updatedAt: String?
    public let version: Int
    public let packageId: String?
    public let packageSha256: String?
    public let runStatus: String?
    public let package: PublishPackageDTO?
    public let receipts: [PublishReceiptDTO]?
}

public struct PublishPlanListDTO: Codable, Equatable, Sendable {
    public let items: [PublishPlanDTO]
    public let total: Int
    public let limit: Int
    public let offset: Int
}

public struct PublishPlanCreateRequest: Encodable, Sendable {
    public let runId: String
    public let title: String
    public let description: String
    public let platform: String
    public let scheduledAt: String?
}

public struct PublishPlanUpdateRequest: Encodable, Sendable {
    public let title: String?
    public let description: String?
    public let platform: String?
    public let scheduledAt: String?
}

public struct PublishConfirmRequest: Encodable, Sendable { public let simulate: String }

public struct PublishPackageCreateDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let planId: String
    public let packageSha256: String
    public let manifestJson: [String: JSONValue]
    public let createdAt: String
}

public struct PublishConfirmDTO: Codable, Equatable, Identifiable, Sendable {
    public let id: String
    public let planId: String
    public let packageId: String
    public let attemptNo: Int
    public let outcome: String
    public let receiptJson: [String: JSONValue]
    public let createdAt: String
    public let planStatus: String
}
