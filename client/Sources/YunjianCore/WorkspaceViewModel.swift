import Combine
import Foundation

public enum AssetPreviewState {
    case idle
    case loading
    case loaded(URL)
    case streaming(AuthenticatedMedia)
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
    @Published public private(set) var projectTotal = 0
    @Published public var projectSearch = ""
    @Published public var projectStatus = "active"
    @Published public private(set) var selectedProject: ProjectDTO?
    @Published public private(set) var videos: [VideoDTO] = []
    @Published public private(set) var videoTotal = 0
    @Published public private(set) var videosPhase: LoadPhase<[VideoDTO]> = .idle

    @Published public private(set) var assetsPhase: LoadPhase<[AssetDTO]> = .idle
    @Published public private(set) var assets: [AssetDTO] = []
    @Published public private(set) var assetTotal = 0
    @Published public var assetProjectId = ""
    @Published public var assetKind = ""
    @Published public var assetStatus = "active"
    @Published public var assetSearch = ""
    @Published public private(set) var selectedAsset: AssetDTO?
    @Published public private(set) var authorizations: [AuthorizationGrantDTO] = []
    @Published public private(set) var assetVersions: [AssetVersionDTO] = []
    @Published public private(set) var assetVersionTotal = 0
    @Published public private(set) var previewState: AssetPreviewState = .idle
    @Published public private(set) var isUploading = false
    @Published public private(set) var uploadProgress: Double?
    @Published public private(set) var uploadSentBytes: Int64 = 0
    @Published public private(set) var uploadTotalBytes: Int64 = 0

    @Published public private(set) var sourcesVideo: VideoDTO?
    @Published public private(set) var videoSources: [VideoSourceDTO] = []
    @Published public private(set) var videoSourcesTotal = 0
    @Published public private(set) var sourceAssetOptions: [AssetDTO] = []
    @Published public private(set) var sourceAssetTotal = 0
    @Published public var sourcesError: String?

    @Published public private(set) var members: [MemberDTO] = []
    @Published public var membersError: String?
    @Published public var actionMessage: String?
    @Published public var isBusy = false
    private var uploadTask: Task<Void, Never>?
    private var loadingMoreProjects = false
    private var loadingMoreVideos = false
    private var loadingMoreAssets = false
    private var loadingMoreVersions = false
    private var loadingMoreSources = false
    private var loadingMoreSourceAssets = false

    public init(repository: WorkspaceRepository) {
        self.repository = repository
    }

    public func reset() {
        overview = nil
        overviewError = nil
        projectsPhase = .idle
        projects = []
        projectTotal = 0
        selectedProject = nil
        videos = []
        videoTotal = 0
        videosPhase = .idle
        assetsPhase = .idle
        assets = []
        assetTotal = 0
        selectedAsset = nil
        authorizations = []
        assetVersions = []
        assetVersionTotal = 0
        previewState = .idle
        uploadTask?.cancel()
        uploadTask = nil
        isUploading = false
        uploadProgress = nil
        uploadSentBytes = 0
        uploadTotalBytes = 0
        sourcesVideo = nil
        videoSources = []
        videoSourcesTotal = 0
        sourceAssetOptions = []
        sourceAssetTotal = 0
        sourcesError = nil
        members = []
        membersError = nil
        actionMessage = nil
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

    public func loadProjects(reset: Bool = true) async {
        var startedMore = false
        if !reset {
            guard !loadingMoreProjects, projects.count < projectTotal else { return }
            loadingMoreProjects = true
            startedMore = true
        } else {
            projectsPhase = .loading
        }
        defer { if startedMore { loadingMoreProjects = false } }
        do {
            let offset = reset ? 0 : projects.count
            let page = try await repository.listProjects(
                search: projectSearch.trimmingCharacters(in: .whitespaces), status: projectStatus, limit: 20, offset: offset
            )
            if reset {
                projects = page.items
                projectTotal = page.total
                projectsPhase = .loaded(page.items)
                if let selected = selectedProject, let refreshed = page.items.first(where: { $0.id == selected.id }) {
                    selectedProject = refreshed
                } else if let selected = selectedProject, !page.items.contains(where: { $0.id == selected.id }) {
                    selectedProject = nil
                    videos = []
                    videoTotal = 0
                    videosPhase = .idle
                }
                if selectedProject == nil, let first = page.items.first {
                    await selectProject(first)
                }
            } else {
                let existing = Set(projects.map(\.id))
                projects.append(contentsOf: page.items.filter { !existing.contains($0.id) })
                projectTotal = page.total
                projectsPhase = .loaded(projects)
            }
        } catch {
            if reset { projectsPhase = .failed(error.localizedDescription) }
            else { actionMessage = error.localizedDescription }
        }
    }

    public func loadMoreProjects() async { await loadProjects(reset: false) }

    public func selectProject(_ project: ProjectDTO) async {
        selectedProject = project
        await loadVideos(projectId: project.id)
    }

    public func loadVideos(projectId: String? = nil, status: String = "all", reset: Bool = true) async {
        guard let target = projectId ?? selectedProject?.id else {
            videos = []
            videoTotal = 0
            videosPhase = .idle
            return
        }
        var startedMore = false
        if !reset {
            guard !loadingMoreVideos, videos.count < videoTotal else { return }
            loadingMoreVideos = true
            startedMore = true
        } else {
            videosPhase = .loading
        }
        defer { if startedMore { loadingMoreVideos = false } }
        do {
            let offset = reset ? 0 : videos.count
            let page = try await repository.listVideos(projectId: target, status: status, limit: 20, offset: offset)
            guard selectedProject?.id == target else { return }
            if reset {
                videos = page.items
                videoTotal = page.total
                videosPhase = .loaded(page.items)
            } else {
                let existing = Set(videos.map(\.id))
                videos.append(contentsOf: page.items.filter { !existing.contains($0.id) })
                videoTotal = page.total
                videosPhase = .loaded(videos)
            }
        } catch {
            if reset { videosPhase = .failed(error.localizedDescription) }
            else { actionMessage = error.localizedDescription }
        }
    }

    public func loadMoreVideos() async { await loadVideos(reset: false) }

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

    public func loadAssets(reset: Bool = true) async {
        var startedMore = false
        if !reset {
            guard !loadingMoreAssets, assets.count < assetTotal else { return }
            loadingMoreAssets = true
            startedMore = true
        } else {
            assetsPhase = .loading
        }
        defer { if startedMore { loadingMoreAssets = false } }
        do {
            let offset = reset ? 0 : assets.count
            let page = try await repository.listAssets(
                projectId: assetProjectId.isEmpty ? nil : assetProjectId,
                kind: assetKind.isEmpty ? nil : assetKind,
                status: assetStatus,
                search: assetSearch.trimmingCharacters(in: .whitespaces),
                limit: 20, offset: offset
            )
            if reset {
                assets = page.items
                assetTotal = page.total
                assetsPhase = .loaded(page.items)
                if let current = selectedAsset, let refreshed = page.items.first(where: { $0.id == current.id }) {
                    selectedAsset = refreshed
                }
            } else {
                let existing = Set(assets.map(\.id))
                assets.append(contentsOf: page.items.filter { !existing.contains($0.id) })
                assetTotal = page.total
                assetsPhase = .loaded(assets)
            }
        } catch {
            if reset { assetsPhase = .failed(error.localizedDescription) }
            else { actionMessage = error.localizedDescription }
        }
    }

    public func loadMoreAssets() async { await loadAssets(reset: false) }

    private func beginUpload(message: String) {
        isUploading = true
        uploadProgress = 0
        uploadSentBytes = 0
        uploadTotalBytes = 0
        actionMessage = message
    }

    private func finishUpload() {
        isUploading = false
        uploadProgress = nil
        uploadSentBytes = 0
        uploadTotalBytes = 0
        uploadTask = nil
    }

    private func uploadProgressHandler() -> @Sendable (Int64, Int64) -> Void {
        { [weak self] sent, total in
            Task { @MainActor [weak self] in
                guard let self, self.isUploading else { return }
                self.uploadSentBytes = sent
                self.uploadTotalBytes = total
                self.uploadProgress = total > 0 ? min(1.0, max(0.0, Double(sent) / Double(total))) : nil
            }
        }
    }

    private func performUpload(projectId: String, fileURL: URL) async -> Bool {
        actionMessage = "正在流式上传并探测媒体…"
        do {
            let mime = Self.mimeType(for: fileURL.pathExtension)
            let result = try await repository.uploadAsset(
                projectId: projectId, fileURL: fileURL, mimeType: mime, progress: uploadProgressHandler()
            )
            actionMessage = "素材“\(result.asset.name)”已登记 · v\(result.asset.currentVersionNumber ?? 1) · \(MediaFormat.bytes(result.asset.sizeBytes)) · SHA-256 前 8 位 \(result.asset.sha256.prefix(8))\(result.deduplicated ? " · 复用同租户已有对象" : "")"
            assetStatus = "active"
            await loadAssets(reset: true)
            await loadOverview()
            await selectAsset(result.asset)
            return true
        } catch is CancellationError {
            actionMessage = "上传已取消，multipart 临时文件已清理。"
            return false
        } catch let error as URLError where error.code == .cancelled {
            actionMessage = "上传已取消，multipart 临时文件已清理。"
            return false
        } catch {
            actionMessage = error.localizedDescription
            return false
        }
    }

    /// Starts a cancellable upload owned by the ViewModel and publishes byte progress on the main actor.
    public func startUpload(projectId: String, fileURL: URL) {
        guard !isUploading else { return }
        beginUpload(message: "准备上传本地素材…")
        uploadTask = Task { @MainActor [weak self] in
            guard let self else { return }
            let scoped = fileURL.startAccessingSecurityScopedResource()
            _ = await self.performUpload(projectId: projectId, fileURL: fileURL)
            if scoped { fileURL.stopAccessingSecurityScopedResource() }
            self.finishUpload()
        }
    }

    public func cancelUpload() {
        guard isUploading else { return }
        actionMessage = "正在取消上传…"
        uploadTask?.cancel()
    }

    @discardableResult
    public func uploadAsset(projectId: String, fileURL: URL) async -> Bool {
        guard !isUploading else { return false }
        beginUpload(message: "准备上传本地素材…")
        defer { finishUpload() }
        let scoped = fileURL.startAccessingSecurityScopedResource()
        defer { if scoped { fileURL.stopAccessingSecurityScopedResource() } }
        return await performUpload(projectId: projectId, fileURL: fileURL)
    }

    private func performVersionUpload(asset: AssetDTO, fileURL: URL) async -> Bool {
        actionMessage = "正在流式上传素材新版本并探测媒体…"
        do {
            let mime = Self.mimeType(for: fileURL.pathExtension)
            let result = try await repository.uploadAssetVersion(
                assetId: asset.id, fileURL: fileURL, mimeType: mime, progress: uploadProgressHandler()
            )
            actionMessage = "已上传 v\(result.version.versionNumber) · \(MediaFormat.bytes(result.version.sizeBytes)) · SHA-256 前 8 位 \(result.version.sha256.prefix(8))\(result.deduplicated ? " · 复用已有对象" : "")；旧版本与授权历史保留"
            await loadAssets(reset: true)
            await loadOverview()
            await selectAsset(result.asset)
            return true
        } catch is CancellationError {
            actionMessage = "新版本上传已取消，原当前版本未改变。"
            return false
        } catch let error as URLError where error.code == .cancelled {
            actionMessage = "新版本上传已取消，原当前版本未改变。"
            return false
        } catch {
            actionMessage = error.localizedDescription
            return false
        }
    }

    public func startAssetVersionUpload(asset: AssetDTO, fileURL: URL) {
        guard !isUploading else { return }
        beginUpload(message: "准备上传素材新版本…")
        uploadTask = Task { @MainActor [weak self] in
            guard let self else { return }
            let scoped = fileURL.startAccessingSecurityScopedResource()
            _ = await self.performVersionUpload(asset: asset, fileURL: fileURL)
            if scoped { fileURL.stopAccessingSecurityScopedResource() }
            self.finishUpload()
        }
    }

    public func archiveAsset(_ asset: AssetDTO) async {
        await performAssetAction(success: "素材已归档；全部版本、本地对象与版本级授权历史保留") {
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
            await loadAssets(reset: true)
            if selectedAsset?.id == updated.id { selectedAsset = updated }
            return true
        } catch {
            actionMessage = error.localizedDescription
            return false
        }
    }

    public func restoreAsset(_ asset: AssetDTO) async {
        await performAssetAction(success: "素材已恢复；版本级授权继续可见") {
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
            await loadAssets(reset: true)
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
        assetVersions = []
        assetVersionTotal = 0
        previewState = .loading
        let assetId = asset.id
        async let grantsTask = repository.listAuthorizations(assetId: assetId)
        async let versionsTask = repository.listAssetVersions(assetId: assetId, limit: 20, offset: 0)
        do {
            let (grants, versions) = try await (grantsTask, versionsTask)
            guard selectedAsset?.id == assetId else { return }
            authorizations = grants
            assetVersions = versions.items
            assetVersionTotal = versions.total
            if asset.kind == "image" {
                let url = try await repository.downloadAsset(asset)
                guard selectedAsset?.id == assetId else { return }
                previewState = .loaded(url)
            } else {
                let media = try await repository.streamingMedia(for: asset)
                guard selectedAsset?.id == assetId else { return }
                previewState = .streaming(media)
            }
        } catch {
            guard selectedAsset?.id == assetId else { return }
            previewState = .failed(error.localizedDescription)
        }
    }

    public func loadMoreAssetVersions() async {
        guard let asset = selectedAsset, !loadingMoreVersions, assetVersions.count < assetVersionTotal else { return }
        loadingMoreVersions = true
        defer { loadingMoreVersions = false }
        do {
            let page = try await repository.listAssetVersions(assetId: asset.id, limit: 20, offset: assetVersions.count)
            let existing = Set(assetVersions.map(\.id))
            assetVersions.append(contentsOf: page.items.filter { !existing.contains($0.id) })
            assetVersionTotal = page.total
        } catch {
            actionMessage = error.localizedDescription
        }
    }

    public func activateAssetVersion(_ version: AssetVersionDTO) async {
        guard let asset = selectedAsset, !isBusy else { return }
        isBusy = true
        actionMessage = nil
        defer { isBusy = false }
        do {
            let updated = try await repository.activateAssetVersion(assetId: asset.id, versionId: version.id)
            actionMessage = "当前版本已切换为 v\(version.versionNumber)：预览与版本级授权摘要已更新；其他版本历史保留"
            await loadAssets(reset: true)
            await loadOverview()
            await selectAsset(updated)
        } catch {
            actionMessage = error.localizedDescription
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
                    notes: notes,
                    assetVersionId: asset.currentVersionId
                )
            )
            actionMessage = "授权已登记到当前素材版本并写入不可变事件历史"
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

    // ---- video sources (M1.1) ----------------------------------------------
    public func openVideoSources(_ video: VideoDTO) async {
        sourcesVideo = video
        videoSources = []
        videoSourcesTotal = 0
        sourceAssetOptions = []
        sourceAssetTotal = 0
        sourcesError = nil
        await loadVideoSources(reset: true)
        await loadSourceAssetOptions(reset: true)
    }

    public func loadVideoSources(reset: Bool = true) async {
        guard let video = sourcesVideo else { return }
        var startedMore = false
        if !reset {
            guard !loadingMoreSources, videoSources.count < videoSourcesTotal else { return }
            loadingMoreSources = true
            startedMore = true
        }
        defer { if startedMore { loadingMoreSources = false } }
        do {
            let page = try await repository.listVideoSources(
                videoId: video.id, limit: 20, offset: reset ? 0 : videoSources.count
            )
            guard sourcesVideo?.id == video.id else { return }
            if reset {
                videoSources = page.items
            } else {
                let existing = Set(videoSources.map(\.id))
                videoSources.append(contentsOf: page.items.filter { !existing.contains($0.id) })
            }
            videoSourcesTotal = page.total
            sourcesError = nil
        } catch {
            sourcesError = error.localizedDescription
        }
    }

    public func loadMoreVideoSources() async { await loadVideoSources(reset: false) }

    public func loadSourceAssetOptions(reset: Bool = true) async {
        var startedMore = false
        if !reset {
            guard !loadingMoreSourceAssets, sourceAssetOptions.count < sourceAssetTotal else { return }
            loadingMoreSourceAssets = true
            startedMore = true
        }
        defer { if startedMore { loadingMoreSourceAssets = false } }
        do {
            let page = try await repository.listAssets(
                status: "active", limit: 20, offset: reset ? 0 : sourceAssetOptions.count
            )
            if reset { sourceAssetOptions = page.items }
            else {
                let existing = Set(sourceAssetOptions.map(\.id))
                sourceAssetOptions.append(contentsOf: page.items.filter { !existing.contains($0.id) })
            }
            sourceAssetTotal = page.total
        } catch {
            sourcesError = error.localizedDescription
        }
    }

    public func loadMoreSourceAssetOptions() async { await loadSourceAssetOptions(reset: false) }

    @discardableResult
    public func addVideoSource(assetId: String, role: String) async -> Bool {
        guard let video = sourcesVideo, !isBusy else { return false }
        isBusy = true
        sourcesError = nil
        defer { isBusy = false }
        do {
            _ = try await repository.addVideoSource(videoId: video.id, assetId: assetId, role: role)
            actionMessage = "来源已添加为“\(AuthorizationLabels.sourceRole(role))”；引用当前素材版本"
            await loadVideoSources(reset: true)
            return true
        } catch {
            sourcesError = error.localizedDescription
            return false
        }
    }

    public func updateVideoSourceRole(_ source: VideoSourceDTO, role: String) async {
        guard !isBusy else { return }
        isBusy = true
        sourcesError = nil
        defer { isBusy = false }
        do {
            _ = try await repository.updateVideoSource(sourceId: source.id, role: role)
            actionMessage = "来源角色已调整为“\(AuthorizationLabels.sourceRole(role))”"
            await loadVideoSources(reset: true)
        } catch {
            sourcesError = error.localizedDescription
        }
    }

    public func removeVideoSource(_ source: VideoSourceDTO) async {
        guard !isBusy else { return }
        isBusy = true
        sourcesError = nil
        defer { isBusy = false }
        do {
            _ = try await repository.removeVideoSource(sourceId: source.id)
            actionMessage = "已移除来源“\(source.assetName)”；素材、版本与授权历史保留"
            await loadVideoSources(reset: true)
        } catch {
            sourcesError = error.localizedDescription
        }
    }

    public func moveVideoSource(_ source: VideoSourceDTO, offset: Int) async {
        guard let video = sourcesVideo, !isBusy,
              let index = videoSources.firstIndex(where: { $0.id == source.id }) else { return }
        let target = index + offset
        guard videoSources.indices.contains(target) else { return }
        var reordered = videoSources
        reordered.swapAt(index, target)
        isBusy = true
        sourcesError = nil
        defer { isBusy = false }
        do {
            videoSources = try await repository.reorderVideoSources(videoId: video.id, sourceIds: reordered.map(\.id))
            videoSourcesTotal = max(videoSourcesTotal, videoSources.count)
            actionMessage = "来源顺序已保存（第 \(target + 1) 位）"
        } catch {
            sourcesError = error.localizedDescription
            await loadVideoSources(reset: true)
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
