import Foundation

public final class WorkflowRepository: @unchecked Sendable {
    public let client: APIClient
    public init(client: APIClient) { self.client = client }

    public func listDefinitions() async throws -> [WorkflowDefinitionDTO] {
        try await client.send(path: "workflow/definitions")
    }
    public func createDefinition(name: String, definition: [String: JSONValue], publish: Bool = false) async throws -> WorkflowDefinitionDTO {
        try await client.send(path: "workflow/definitions", body: WorkflowDefinitionCreateRequest(name: name, definition: definition, publish: publish))
    }
    public func updateDefinition(id: String, definition: [String: JSONValue], name: String? = nil) async throws -> WorkflowDefinitionDTO {
        try await client.send(path: "workflow/definitions/\(APIClient.pathSegment(id))", method: "PATCH", body: WorkflowDefinitionUpdateRequest(name: name, definition: definition))
    }
    public func publishDefinition(id: String) async throws -> WorkflowDefinitionDTO {
        try await client.send(path: "workflow/definitions/\(APIClient.pathSegment(id))/publish", method: "POST")
    }

    public func listRuns(videoId: String? = nil, limit: Int = 20, offset: Int = 0) async throws -> WorkflowRunListDTO {
        var query = [URLQueryItem(name: "limit", value: String(limit)), URLQueryItem(name: "offset", value: String(offset))]
        if let videoId { query.append(URLQueryItem(name: "video_id", value: videoId)) }
        return try await client.send(path: "workflow/runs", queryItems: query)
    }

    public func getRun(_ runId: String) async throws -> WorkflowRunDetailDTO {
        try await client.send(path: "workflow/runs/\(APIClient.pathSegment(runId))")
    }

    public func createRun(projectId: String, videoId: String, title: String, inputJson: [String: JSONValue]) async throws -> WorkflowRunDTO {
        try await client.send(path: "workflow/projects/\(APIClient.pathSegment(projectId))/videos/\(APIClient.pathSegment(videoId))/runs", body: WorkflowRunCreateRequest(title: title, inputJson: inputJson))
    }

    public func cancelRun(_ runId: String) async throws -> WorkflowRunDTO {
        try await client.send(path: "workflow/runs/\(APIClient.pathSegment(runId))/cancel", method: "POST")
    }

    public func pendingReviews() async throws -> [WorkflowTaskDTO] {
        try await client.send(path: "workflow/reviews/pending")
    }

    public func decideReview(taskId: String, decision: String, reason: String, artifactId: String? = nil) async throws -> WorkflowReviewDTO {
        try await client.send(path: "workflow/reviews/\(APIClient.pathSegment(taskId))/decision", body: WorkflowReviewRequest(decision: decision, reason: reason, artifactId: artifactId))
    }

    public func downloadArtifact(_ artifact: WorkflowArtifactDTO) async throws -> URL {
        let dest = FileManager.default.temporaryDirectory.appendingPathComponent("cloudcut-workflow-\(artifact.id).mp4")
        return try await client.downloadAuthenticated(path: "workflow/artifacts/\(APIClient.pathSegment(artifact.id))/content", to: dest)
    }

    public func listPublishPlans(limit: Int = 50, offset: Int = 0) async throws -> PublishPlanListDTO {
        try await client.send(path: "workflow/publish/plans", queryItems: [URLQueryItem(name: "limit", value: String(limit)), URLQueryItem(name: "offset", value: String(offset))])
    }
    public func getPublishPlan(_ id: String) async throws -> PublishPlanDTO { try await client.send(path: "workflow/publish/plans/\(APIClient.pathSegment(id))") }
    public func createPublishPlan(_ request: PublishPlanCreateRequest) async throws -> PublishPlanDTO { try await client.send(path: "workflow/publish/plans", body: request) }
    public func updatePublishPlan(_ id: String, request: PublishPlanUpdateRequest) async throws -> PublishPlanDTO {
        try await client.send(path: "workflow/publish/plans/\(APIClient.pathSegment(id))", method: "PATCH", body: request)
    }
    public func createPublishPackage(_ planId: String) async throws -> PublishPackageCreateDTO {
        try await client.send(path: "workflow/publish/plans/\(APIClient.pathSegment(planId))/package", method: "POST")
    }
    public func confirmPublishPlan(_ planId: String, simulate: String) async throws -> PublishConfirmDTO {
        try await client.send(path: "workflow/publish/plans/\(APIClient.pathSegment(planId))/confirm", body: PublishConfirmRequest(simulate: simulate))
    }
}
