import Combine
import Foundation

public enum AssetPreviewState {
    case idle
    case loading
    case loaded(URL)
    case failed(String)
}

public enum WorkspacePermissions {
    public static func canCreateProject(_ role: String) -> Bool {
        ["owner", "admin", "creator"].contains(role)
    }

    public static func canManageProject(role: String, userId: String, createdBy: String) -> Bool {
        ["owner", "admin"].contains(role) || (role == "creator" && userId == createdBy)
    }

    public static func canManageAsset(role: String, userId: String, assetCreatedBy: String, projectCreatedBy: String) -> Bool {
        ["owner", "admin"].contains(role) || (role == "creator" && (userId == assetCreatedBy || userId == projectCreatedBy))
    }

    public static func canRestore(_ role: String) -> Bool { ["owner", "admin"].contains(role) }
    public static func canManageRights(_ role: String) -> Bool { ["owner", "admin", "reviewer"].contains(role) }
    public static func canManageMembers(_ role: String) -> Bool { ["owner", "admin"].contains(role) }
    public static func canAssignOwner(_ role: String) -> Bool { role == "owner" }
}

@MainActor
public final class WorkspaceViewModel: ObservableObject {
    public let repository: WorkspaceRepository

    @Published public private(set) var overview: WorkspaceOverviewDTO?
    @Published public var overviewError: String?
    @Published public private(set) var projectsPhase: LoadPhase<[ProjectDTO]> = .idle
    @Published public private(set) var projects: [ProjectDTO] = []
    @Published public var projectSearch = ""
    @Published public var projectStatus = "active"
    @Published public private(set) var selectedProject: ProjectDTO?
    @Published public private(set) var videos: [VideoDTO] = []
    @Published public private(set) var videosPhase: LoadPhase<[VideoDTO]> = .idle

    @Published public private(set) var assetsPhase: LoadPhase<[AssetDTO]> = .idle
    @Published public private(set) var assets: [AssetDTO] = []
    @Published public var assetProjectId = ""
    @Published public var assetKind = ""
    @Published public var assetStatus = "active"
    @Published public var assetSearch = ""
    @Published public private(set) var selectedAsset: AssetDTO?
    @Published public private(set) var authorizations: [AuthorizationGrantDTO] = []
    @Published public private(set) var previewState: AssetPreviewState = .idle
    @Published public var isUploading = false

    @Published public private(set) var members: [MemberDTO] = []
    @Published public var membersError: String?
    @Published public var actionMessage: String?
    @Published public var isBusy = false

    public init(repository: WorkspaceRepository) {
        self.repository = repository
    }

    public func reset() {
        overview = nil
        overviewError = nil
        projectsPhase = .idle
        projects = []
        selectedProject = nil
        videos = []
        videosPhase = .idle
        assetsPhase = .idle
        assets = []
        selectedAsset = nil
        authorizations = []
        previewState = .idle
        members = []
        membersError = nil
        actionMessage = nil
        isUploading = false
        isBusy = false
        assetProjectId = ""
        assetKind = ""
        assetStatus = "active"
        assetSearch = ""
        projectSearch = ""
        projectStatus = "active"
    }

    public func loadOverview() async {
        do {
            overview = try await repository.overview()
            overviewError = nil
        } catch {
            overviewError = error.localizedDescription
        }
    }

    public func loadProjects() async {
        projectsPhase = .loading
        do {
            let page = try await repository.listProjects(search: projectSearch.trimmingCharacters(in: .whitespaces), status: projectStatus, limit: 200)
            projects = page.items
            projectsPhase = .loaded(page.items)
            if let selected = selectedProject, let refreshed = page.items.first(where: { $0.id == selected.id }) {
                selectedProject = refreshed
            } else if let selected = selectedProject, !page.items.contains(where: { $0.id == selected.id }) {
                selectedProject = nil
                videos = []
                videosPhase = .idle
            }
            if selectedProject == nil, let first = page.items.first {
                await selectProject(first)
            }
        } catch {
            projectsPhase = .failed(error.localizedDescription)
        }
    }

    public func selectProject(_ project: ProjectDTO) async {
        selectedProject = project
        await loadVideos(projectId: project.id)
    }

    public func loadVideos(projectId: String? = nil, status: String = "all") async {
        guard let target = projectId ?? selectedProject?.id else {
            videos = []
            videosPhase = .idle
            return
        }
        videosPhase = .loading
        do {
            let page = try await repository.listVideos(projectId: target, status: status, limit: 200)
            guard selectedProject?.id == target else { return }
            videos = page.items
            videosPhase = .loaded(page.items)
        } catch {
            videosPhase = .failed(error.localizedDescription)
        }
    }

    @discardableResult
    public func createProject(name: String, description: String) async -> Bool {
        guard !isBusy else { return false }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            let project = try await repository.createProject(name: name, description: description)
            actionMessage = "已创建项目“\(project.name)”"
            projectStatus = "active"
            await loadProjects()
            await selectProject(project)
            await loadOverview()
            return true
        } catch {
            actionMessage = error.localizedDescription
            return false
        }
    }

    @discardableResult
    public func updateProject(_ project: ProjectDTO, name: String, description: String) async -> Bool {
        guard !isBusy else { return false }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            let updated = try await repository.updateProject(id: project.id, name: name, description: description)
            actionMessage = "项目已更新"
            if selectedProject?.id == updated.id { selectedProject = updated }
            await loadProjects()
            return true
        } catch {
            actionMessage = error.localizedDescription
            return false
        }
    }

    public func archiveProject(_ project: ProjectDTO) async {
        await performProjectAction(success: "项目已归档；视频预算与素材均保留") {
            try await self.repository.archiveProject(id: project.id)
        }
    }

    public func restoreProject(_ project: ProjectDTO) async {
        await performProjectAction(success: "项目已恢复") {
            try await self.repository.restoreProject(id: project.id)
        }
    }

    private func performProjectAction(success: String, operation: @escaping () async throws -> ProjectDTO) async {
        guard !isBusy else { return }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            let updated = try await operation()
            actionMessage = success
            await loadProjects()
            if projectStatus == "all" || (projectStatus == "archived" && updated.status == "archived") {
                if selectedProject?.id == updated.id { await selectProject(updated) }
            }
            await loadOverview()
        } catch {
            actionMessage = error.localizedDescription
        }
    }

    @discardableResult
    public func createVideo(projectId: String, title: String, description: String, durationSeconds: Int?, aspectRatio: String) async -> Bool {
        guard !isBusy else { return false }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            let video = try await repository.createVideo(
                projectId: projectId, title: title, description: description,
                durationSeconds: durationSeconds, aspectRatio: aspectRatio
            )
            actionMessage = "已创建视频“\(video.title)”并建立 \(MoneyFormat.yuan(video.limitFen)) 硬上限预算"
            await loadVideos(projectId: projectId)
            await loadOverview()
            return true
        } catch {
            actionMessage = error.localizedDescription
            return false
        }
    }

    public func archiveVideo(_ video: VideoDTO) async {
        await performVideoAction(success: "视频已归档，预算账户与已花成本保持不变") {
            try await self.repository.archiveVideo(id: video.id)
        }
    }

    @discardableResult
    public func updateVideo(_ video: VideoDTO, title: String, description: String, durationSeconds: Int?, aspectRatio: String) async -> Bool {
        guard !isBusy else { return false }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            _ = try await repository.updateVideo(
                id: video.id, title: title, description: description,
                durationSeconds: .some(durationSeconds), aspectRatio: aspectRatio
            )
            actionMessage = "视频信息已更新；原预算账户、上限和已花成本保持不变"
            await loadVideos()
            await loadOverview()
            return true
        } catch {
            actionMessage = error.localizedDescription
            return false
        }
    }

    public func restoreVideo(_ video: VideoDTO) async {
        await performVideoAction(success: "视频已恢复，继续使用原预算账户") {
            try await self.repository.restoreVideo(id: video.id)
        }
    }

    private func performVideoAction(success: String, operation: @escaping () async throws -> VideoDTO) async {
        guard !isBusy else { return }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            _ = try await operation()
            actionMessage = success
            await loadVideos()
            await loadOverview()
        } catch {
            actionMessage = error.localizedDescription
        }
    }

    public func loadAssets() async {
        assetsPhase = .loading
        do {
            let page = try await repository.listAssets(
                projectId: assetProjectId.isEmpty ? nil : assetProjectId,
                kind: assetKind.isEmpty ? nil : assetKind,
                status: assetStatus,
                search: assetSearch.trimmingCharacters(in: .whitespaces),
                limit: 200
            )
            assets = page.items
            assetsPhase = .loaded(page.items)
            if let current = selectedAsset {
                if let refreshed = page.items.first(where: { $0.id == current.id }) {
                    selectedAsset = refreshed
                }
                // Keep a selected asset visible while rights panel is open even if a filter changed.
            }
        } catch {
            assetsPhase = .failed(error.localizedDescription)
        }
    }

    @discardableResult
    public func uploadAsset(projectId: String, fileURL: URL) async -> Bool {
        guard !isUploading else { return false }
        isUploading = true
        actionMessage = "正在流式上传并探测媒体…"
        defer { isUploading = false }
        do {
            let mime = Self.mimeType(for: fileURL.pathExtension)
            let result = try await repository.uploadAsset(projectId: projectId, fileURL: fileURL, mimeType: mime)
            actionMessage = "素材“\(result.asset.name)”已登记 · \(MediaFormat.bytes(result.asset.sizeBytes)) · SHA-256 前 8 位 \(result.asset.sha256.prefix(8))\(result.deduplicated ? " · 复用同租户已有对象" : "")"
            assetStatus = "active"
            await loadAssets()
            await loadOverview()
            await selectAsset(result.asset)
            return true
        } catch {
            actionMessage = error.localizedDescription
            return false
        }
    }

    public func archiveAsset(_ asset: AssetDTO) async {
        await performAssetAction(success: "素材已归档；本地对象与授权历史保留") {
            try await self.repository.archiveAsset(id: asset.id)
        }
    }

    @discardableResult
    public func updateAssetName(_ asset: AssetDTO, name: String) async -> Bool {
        guard !isBusy else { return false }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            let updated = try await repository.updateAsset(id: asset.id, name: name)
            actionMessage = "素材已重命名为“\(updated.name)”"
            await loadAssets()
            if selectedAsset?.id == updated.id { selectedAsset = updated }
            return true
        } catch {
            actionMessage = error.localizedDescription
            return false
        }
    }

    public func restoreAsset(_ asset: AssetDTO) async {
        await performAssetAction(success: "素材已恢复") {
            try await self.repository.restoreAsset(id: asset.id)
        }
    }

    private func performAssetAction(success: String, operation: @escaping () async throws -> AssetDTO) async {
        guard !isBusy else { return }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            let updated = try await operation()
            actionMessage = success
            await loadAssets()
            await loadOverview()
            if selectedAsset?.id == updated.id {
                selectedAsset = updated
            }
        } catch {
            actionMessage = error.localizedDescription
        }
    }

    public func selectAsset(_ asset: AssetDTO) async {
        selectedAsset = asset
        authorizations = []
        previewState = .loading
        let assetId = asset.id
        async let grantsTask = repository.listAuthorizations(assetId: assetId)
        async let fileTask = repository.downloadAsset(asset)
        do {
            let (grants, url) = try await (grantsTask, fileTask)
            guard selectedAsset?.id == assetId else { return }
            authorizations = grants
            previewState = .loaded(url)
        } catch {
            guard selectedAsset?.id == assetId else { return }
            previewState = .failed(error.localizedDescription)
        }
    }

    public func refreshAuthorizations() async {
        guard let asset = selectedAsset else { return }
        do {
            authorizations = try await repository.listAuthorizations(assetId: asset.id)
        } catch {
            actionMessage = error.localizedDescription
        }
    }

    @discardableResult
    public func createAuthorization(
        subjectType: String,
        subjectName: String,
        scopes: Set<String>,
        validFrom: Date,
        validUntil: Date?,
        evidenceRef: String,
        notes: String
    ) async -> Bool {
        guard let asset = selectedAsset, !isBusy else { return false }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime]
        do {
            _ = try await repository.createAuthorization(
                assetId: asset.id,
                request: AuthorizationCreateRequest(
                    subjectType: subjectType,
                    subjectName: subjectName,
                    scopes: Array(scopes).sorted(),
                    validFrom: formatter.string(from: validFrom),
                    validUntil: validUntil.map { formatter.string(from: $0) },
                    evidenceRef: evidenceRef,
                    notes: notes
                )
            )
            actionMessage = "授权已登记并写入不可变事件历史"
            authorizations = try await repository.listAuthorizations(assetId: asset.id)
            await loadAssets()
            await loadOverview()
            return true
        } catch {
            actionMessage = error.localizedDescription
            return false
        }
    }

    public func revokeAuthorization(_ grant: AuthorizationGrantDTO, reason: String) async {
        guard let asset = selectedAsset, !isBusy else { return }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            _ = try await repository.revokeAuthorization(grantId: grant.id, reason: reason)
            actionMessage = "授权已撤销，历史记录保留"
            authorizations = try await repository.listAuthorizations(assetId: asset.id)
            await loadAssets()
            await loadOverview()
        } catch {
            actionMessage = error.localizedDescription
        }
    }

    public func loadMembers(role: String) async {
        guard WorkspacePermissions.canManageMembers(role) else {
            members = []
            membersError = nil
            return
        }
        do {
            members = try await repository.listMembers()
            membersError = nil
        } catch {
            membersError = error.localizedDescription
        }
    }

    public func updateMemberRole(_ member: MemberDTO, role: String) async {
        guard !isBusy else { return }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            _ = try await repository.updateMemberRole(membershipId: member.membershipId, role: role)
            actionMessage = "已将 \(member.displayName) 的角色调整为 \(RoleTitle.display(role))"
            members = try await repository.listMembers()
        } catch {
            actionMessage = error.localizedDescription
        }
    }

    public func disableMember(_ member: MemberDTO) async {
        guard !isBusy else { return }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            _ = try await repository.disableMember(membershipId: member.membershipId)
            actionMessage = "已移除成员 \(member.displayName) 并撤销其刷新令牌"
            members = try await repository.listMembers()
        } catch {
            actionMessage = error.localizedDescription
        }
    }

    public static func mimeType(for pathExtension: String) -> String {
        switch pathExtension.lowercased() {
        case "mp4": return "video/mp4"
        case "mov": return "video/quicktime"
        case "m4v": return "video/x-m4v"
        case "mp3": return "audio/mpeg"
        case "wav": return "audio/wav"
        case "m4a": return "audio/mp4"
        case "jpg", "jpeg": return "image/jpeg"
        case "png": return "image/png"
        case "webp": return "image/webp"
        default: return "application/octet-stream"
        }
    }
}
