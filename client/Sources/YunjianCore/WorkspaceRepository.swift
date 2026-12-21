import Foundation

public final class WorkspaceRepository: @unchecked Sendable {
    public let client: APIClient

    public init(client: APIClient) {
        self.client = client
    }

    public func overview() async throws -> WorkspaceOverviewDTO {
        try await client.send(path: "workspace/overview")
    }

    public func listProjects(search: String = "", status: String = "active", limit: Int = 20, offset: Int = 0) async throws -> ProjectListDTO {
        var query = [
            URLQueryItem(name: "status", value: status),
            URLQueryItem(name: "limit", value: String(limit)),
            URLQueryItem(name: "offset", value: String(offset))
        ]
        if !search.isEmpty { query.append(URLQueryItem(name: "search", value: search)) }
        return try await client.send(path: "workspace/projects", queryItems: query)
    }

    public func createProject(name: String, description: String) async throws -> ProjectDTO {
        try await client.send(path: "workspace/projects", body: ProjectWriteRequest(name: name, description: description))
    }

    public func updateProject(id: String, name: String?, description: String?) async throws -> ProjectDTO {
        try await client.send(
            path: "workspace/projects/\(APIClient.pathSegment(id))",
            method: "PATCH",
            body: ProjectUpdateRequest(name: name, description: description)
        )
    }

    public func archiveProject(id: String) async throws -> ProjectDTO {
        try await client.send(path: "workspace/projects/\(APIClient.pathSegment(id))", method: "DELETE")
    }

    public func restoreProject(id: String) async throws -> ProjectDTO {
        try await client.send(path: "workspace/projects/\(APIClient.pathSegment(id))/restore", method: "POST")
    }

    public func listVideos(projectId: String, status: String = "active", limit: Int = 20, offset: Int = 0) async throws -> VideoListDTO {
        try await client.send(
            path: "workspace/projects/\(APIClient.pathSegment(projectId))/videos",
            queryItems: [
                URLQueryItem(name: "status", value: status),
                URLQueryItem(name: "limit", value: String(limit)),
                URLQueryItem(name: "offset", value: String(offset))
            ]
        )
    }

    public func createVideo(projectId: String, title: String, description: String, durationSeconds: Int?, aspectRatio: String) async throws -> VideoDTO {
        try await client.send(
            path: "workspace/projects/\(APIClient.pathSegment(projectId))/videos",
            body: VideoCreateRequest(title: title, description: description, targetDurationSeconds: durationSeconds, aspectRatio: aspectRatio)
        )
    }

    public func updateVideo(id: String, title: String?, description: String?, durationSeconds: Int?? = nil, aspectRatio: String? = nil) async throws -> VideoDTO {
        let clears = durationSeconds != nil && durationSeconds! == nil
        let request = VideoUpdateRequest(
            title: title, description: description,
            targetDurationSeconds: durationSeconds.flatMap { $0 }, aspectRatio: aspectRatio,
            clearsTargetDuration: clears
        )
        return try await client.send(path: "workspace/videos/\(APIClient.pathSegment(id))", method: "PATCH", body: request)
    }

    public func archiveVideo(id: String) async throws -> VideoDTO {
        try await client.send(path: "workspace/videos/\(APIClient.pathSegment(id))", method: "DELETE")
    }

    public func restoreVideo(id: String) async throws -> VideoDTO {
        try await client.send(path: "workspace/videos/\(APIClient.pathSegment(id))/restore", method: "POST")
    }

    public func listAssets(projectId: String? = nil, kind: String? = nil, status: String = "active", search: String = "", limit: Int = 20, offset: Int = 0) async throws -> AssetListDTO {
        var query = [
            URLQueryItem(name: "status", value: status),
            URLQueryItem(name: "limit", value: String(limit)),
            URLQueryItem(name: "offset", value: String(offset))
        ]
        if let projectId, !projectId.isEmpty { query.append(URLQueryItem(name: "project_id", value: projectId)) }
        if let kind, !kind.isEmpty { query.append(URLQueryItem(name: "kind", value: kind)) }
        if !search.isEmpty { query.append(URLQueryItem(name: "search", value: search)) }
        return try await client.send(path: "workspace/assets", queryItems: query)
    }

    public func uploadAsset(
        projectId: String,
        fileURL: URL,
        filename: String? = nil,
        mimeType: String = "application/octet-stream",
        videoId: String? = nil,
        name: String? = nil,
        progress: (@Sendable (Int64, Int64) -> Void)? = nil
    ) async throws -> AssetUploadDTO {
        var fields: [String: String] = [:]
        if let videoId, !videoId.isEmpty { fields["video_id"] = videoId }
        if let name, !name.isEmpty { fields["name"] = name }
        return try await client.uploadMultipart(
            path: "workspace/projects/\(APIClient.pathSegment(projectId))/assets",
            fileURL: fileURL,
            filename: filename ?? fileURL.lastPathComponent,
            mimeType: mimeType,
            fields: fields,
            progress: progress
        )
    }

    public func listAssetVersions(assetId: String, limit: Int = 20, offset: Int = 0) async throws -> AssetVersionListDTO {
        try await client.send(
            path: "workspace/assets/\(APIClient.pathSegment(assetId))/versions",
            queryItems: [URLQueryItem(name: "limit", value: String(limit)), URLQueryItem(name: "offset", value: String(offset))]
        )
    }

    public func uploadAssetVersion(
        assetId: String,
        fileURL: URL,
        filename: String? = nil,
        mimeType: String = "application/octet-stream",
        name: String? = nil,
        progress: (@Sendable (Int64, Int64) -> Void)? = nil
    ) async throws -> AssetVersionUploadDTO {
        var fields: [String: String] = [:]
        if let name, !name.isEmpty { fields["name"] = name }
        return try await client.uploadMultipart(
            path: "workspace/assets/\(APIClient.pathSegment(assetId))/versions",
            fileURL: fileURL,
            filename: filename ?? fileURL.lastPathComponent,
            mimeType: mimeType,
            fields: fields,
            progress: progress
        )
    }

    public func activateAssetVersion(assetId: String, versionId: String) async throws -> AssetDTO {
        try await client.send(
            path: "workspace/assets/\(APIClient.pathSegment(assetId))/versions/\(APIClient.pathSegment(versionId))/activate",
            method: "POST"
        )
    }

    public func updateAsset(id: String, name: String? = nil, videoId: String? = nil) async throws -> AssetDTO {
        try await client.send(
            path: "workspace/assets/\(APIClient.pathSegment(id))",
            method: "PATCH",
            body: AssetUpdateRequest(name: name, videoId: videoId)
        )
    }

    public func archiveAsset(id: String) async throws -> AssetDTO {
        try await client.send(path: "workspace/assets/\(APIClient.pathSegment(id))", method: "DELETE")
    }

    public func restoreAsset(id: String) async throws -> AssetDTO {
        try await client.send(path: "workspace/assets/\(APIClient.pathSegment(id))/restore", method: "POST")
    }

    public func downloadAsset(_ asset: AssetDTO, versionId: String? = nil) async throws -> URL {
        let ext = URL(fileURLWithPath: asset.originalFilename).pathExtension
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("cloudcut-preview", isDirectory: true)
        let versionName = (versionId ?? asset.currentVersionId ?? "current").prefix(12)
        let destination = folder.appendingPathComponent("\(asset.id)-\(versionName)" + (ext.isEmpty ? "" : ".\(ext)"))
        return try await client.downloadAuthenticated(
            path: "workspace/assets/\(APIClient.pathSegment(asset.id))/content",
            queryItems: versionId.map { [URLQueryItem(name: "version_id", value: $0)] } ?? [],
            to: destination
        )
    }

    public func streamingMedia(for asset: AssetDTO, versionId: String? = nil) async throws -> AuthenticatedMedia {
        try await client.authenticatedStreamingRequest(
            path: "workspace/assets/\(APIClient.pathSegment(asset.id))/content",
            queryItems: versionId.map { [URLQueryItem(name: "version_id", value: $0)] } ?? []
        )
    }

    public func listVideoSources(videoId: String, limit: Int = 20, offset: Int = 0) async throws -> VideoSourceListDTO {
        try await client.send(
            path: "workspace/videos/\(APIClient.pathSegment(videoId))/sources",
            queryItems: [URLQueryItem(name: "limit", value: String(limit)), URLQueryItem(name: "offset", value: String(offset))]
        )
    }

    public func addVideoSource(videoId: String, assetId: String, role: String, assetVersionId: String? = nil) async throws -> VideoSourceDTO {
        try await client.send(
            path: "workspace/videos/\(APIClient.pathSegment(videoId))/sources",
            body: VideoSourceCreateRequest(assetId: assetId, assetVersionId: assetVersionId, role: role)
        )
    }

    public func updateVideoSource(sourceId: String, role: String? = nil, assetVersionId: String? = nil) async throws -> VideoSourceDTO {
        try await client.send(
            path: "workspace/video-sources/\(APIClient.pathSegment(sourceId))",
            method: "PATCH",
            body: VideoSourceUpdateRequest(role: role, assetVersionId: assetVersionId, sortOrder: nil)
        )
    }

    public func removeVideoSource(sourceId: String) async throws -> VideoSourceRemoveDTO {
        try await client.send(path: "workspace/video-sources/\(APIClient.pathSegment(sourceId))", method: "DELETE")
    }

    public func reorderVideoSources(videoId: String, sourceIds: [String]) async throws -> [VideoSourceDTO] {
        try await client.send(
            path: "workspace/videos/\(APIClient.pathSegment(videoId))/sources/reorder",
            body: VideoSourceReorderRequest(sourceIds: sourceIds)
        )
    }

    public func listAuthorizations(assetId: String) async throws -> [AuthorizationGrantDTO] {
        try await client.send(path: "workspace/assets/\(APIClient.pathSegment(assetId))/authorizations")
    }

    public func createAuthorization(assetId: String, request: AuthorizationCreateRequest) async throws -> AuthorizationGrantDTO {
        try await client.send(path: "workspace/assets/\(APIClient.pathSegment(assetId))/authorizations", body: request)
    }

    public func revokeAuthorization(grantId: String, reason: String) async throws -> AuthorizationGrantDTO {
        try await client.send(
            path: "workspace/authorizations/\(APIClient.pathSegment(grantId))/revoke",
            body: AuthorizationRevokeRequest(reason: reason)
        )
    }

    public func listMembers() async throws -> [MemberDTO] {
        try await client.send(path: "workspace/members")
    }

    public func updateMemberRole(membershipId: String, role: String) async throws -> MemberDTO {
        try await client.send(
            path: "workspace/members/\(APIClient.pathSegment(membershipId))",
            method: "PATCH",
            body: MemberRoleUpdateRequest(role: role)
        )
    }

    public func disableMember(membershipId: String) async throws -> MemberDTO {
        try await client.send(path: "workspace/members/\(APIClient.pathSegment(membershipId))", method: "DELETE")
    }
}
