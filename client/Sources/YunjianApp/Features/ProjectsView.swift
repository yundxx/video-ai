import SwiftUI
import YunjianCore

struct ProjectsView: View {
    let profile: MeDTO
    @EnvironmentObject private var workspace: WorkspaceViewModel
    @EnvironmentObject private var budgets: BudgetViewModel
    @State private var showCreateProject = false
    @State private var editingProject: ProjectDTO?
    @State private var editingVideo: VideoDTO?
    @State private var showCreateVideo = false
    @State private var pendingArchiveProject: ProjectDTO?
    @State private var pendingArchiveVideo: VideoDTO?
    @State private var showSourcesVideo: VideoDTO?

    private var canCreateProject: Bool { WorkspacePermissions.canCreateProject(profile.role) }

    var body: some View {
        CCPageStack {
            HStack(alignment: .center, spacing: 12) {
                CCPageTitle(title: "项目", subtitle: "项目是创作容器；每个视频创建时在同一事务中获得唯一 ¥10.00 硬上限预算账户。")
                Spacer()
                Button {
                    Task { await workspace.loadProjects(); await workspace.loadOverview() }
                } label: {
                    Label("刷新", systemImage: "arrow.clockwise")
                }
                .buttonStyle(CCSecondaryButtonStyle())
                .disabled(workspace.projectsPhase.isLoading)
                if canCreateProject {
                    Button { showCreateProject = true } label: {
                        Label("新建项目", systemImage: "plus")
                    }
                    .buttonStyle(CCPrimaryButtonStyle())
                    .disabled(workspace.isBusy)
                }
            }
            CCBudgetStrip(aggregate: budgets.aggregate)
            if let message = workspace.actionMessage {
                CCMessageBanner(text: message, tone: message.contains("已") || message.contains("成功") ? .green : .red)
            }
            HStack(alignment: .top, spacing: 15) {
                projectList
                    .frame(width: 348)
                projectDetail
                    .frame(maxWidth: .infinity)
            }
        }
        .task(id: "\(workspace.projectSearch)|\(workspace.projectStatus)") {
            try? await Task.sleep(nanoseconds: 280_000_000)
            if !Task.isCancelled { await workspace.loadProjects() }
        }
        .sheet(isPresented: $showCreateProject) {
            ProjectFormSheet(title: "新建项目", initialName: "", initialDescription: "", submitTitle: "创建项目") { name, description in
                await workspace.createProject(name: name, description: description)
            }
        }
        .sheet(item: $editingProject) { project in
            ProjectFormSheet(
                title: "编辑项目", initialName: project.name,
                initialDescription: project.description, submitTitle: "保存修改"
            ) { name, description in
                await workspace.updateProject(project, name: name, description: description)
            }
        }
        .sheet(isPresented: $showCreateVideo) {
            if let project = workspace.selectedProject {
                VideoFormSheet(projectName: project.name) { title, description, duration, aspect in
                    let ok = await workspace.createVideo(
                        projectId: project.id, title: title, description: description,
                        durationSeconds: duration, aspectRatio: aspect
                    )
                    if ok { await budgets.load() }
                    return ok
                }
            }
        }
        .sheet(item: $editingVideo) { video in
            VideoFormSheet(projectName: workspace.selectedProject?.name ?? "", editing: video) { title, description, duration, aspect in
                await workspace.updateVideo(
                    video, title: title, description: description,
                    durationSeconds: duration, aspectRatio: aspect
                )
            }
        }
        .sheet(item: $showSourcesVideo) { video in
            VideoSourcesSheet(video: video, profile: profile)
        }
        .confirmationDialog(
            "归档项目？", isPresented: Binding(
                get: { pendingArchiveProject != nil },
                set: { if !$0 { pendingArchiveProject = nil } }
            ), presenting: pendingArchiveProject
        ) { project in
            Button("归档项目", role: .destructive) {
                pendingArchiveProject = nil
                Task { await workspace.archiveProject(project) }
            }
            Button("取消", role: .cancel) { pendingArchiveProject = nil }
        } message: { project in
            Text("将归档“\(project.name)”。视频预算、账本、素材和本地对象都会保留，Owner/Admin 可恢复。")
        }
        .confirmationDialog(
            "归档视频？", isPresented: Binding(
                get: { pendingArchiveVideo != nil },
                set: { if !$0 { pendingArchiveVideo = nil } }
            ), presenting: pendingArchiveVideo
        ) { video in
            Button("归档视频", role: .destructive) {
                pendingArchiveVideo = nil
                Task {
                    await workspace.archiveVideo(video)
                    await budgets.load()
                }
            }
            Button("取消", role: .cancel) { pendingArchiveVideo = nil }
        } message: { video in
            Text("“\(video.title)”及其预算不会被删除或重置；恢复后仍使用原预算账户。")
        }
    }

    private var projectList: some View {
        VStack(alignment: .leading, spacing: 11) {
            HStack(spacing: 7) {
                Image(systemName: "magnifyingglass").foregroundStyle(CCPalette.faint)
                TextField("搜索项目名称或说明", text: $workspace.projectSearch)
                    .textFieldStyle(.plain).font(.system(size: 12))
                if !workspace.projectSearch.isEmpty {
                    Button { workspace.projectSearch = "" } label: {
                        Image(systemName: "xmark.circle.fill").foregroundStyle(CCPalette.faint)
                    }.buttonStyle(.plain)
                }
            }
            .padding(.horizontal, 11).frame(height: 36)
            .background(Color.white, in: RoundedRectangle(cornerRadius: 11))
            .overlay(RoundedRectangle(cornerRadius: 11).stroke(CCPalette.line, lineWidth: 1))
            Picker("项目状态", selection: $workspace.projectStatus) {
                Text("进行中").tag("active")
                Text("全部").tag("all")
                Text("已归档").tag("archived")
            }
            .pickerStyle(.segmented)
            .labelsHidden()

            CCStateContent(
                phase: workspace.projectsPhase,
                loadingText: "正在读取项目库…",
                retry: { Task { await workspace.loadProjects() } }
            ) { items in
                if items.isEmpty {
                    CCEmptyState(
                        symbol: "film.stack",
                        title: workspace.projectSearch.isEmpty ? "暂无项目" : "没有匹配的项目",
                        detail: canCreateProject ? "点击右上角“新建项目”，然后为项目添加视频。" : "当前角色可查看项目；创建项目需 Owner/Admin/Creator。"
                    )
                } else {
                    VStack(spacing: 8) {
                        ForEach(items) { project in
                            Button { Task { await workspace.selectProject(project) } } label: {
                                HStack(alignment: .top, spacing: 10) {
                                    Image(systemName: project.status == "archived" ? "archivebox.fill" : "folder.fill")
                                        .font(.system(size: 14, weight: .semibold))
                                        .foregroundStyle(project.status == "archived" ? CCPalette.muted : CCPalette.accent)
                                        .frame(width: 32, height: 32)
                                        .background((project.status == "archived" ? CCPalette.canvas : CCPalette.accentWash), in: RoundedRectangle(cornerRadius: 9))
                                    VStack(alignment: .leading, spacing: 4) {
                                        Text(project.name).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink).lineLimit(1)
                                        Text(project.description.isEmpty ? "暂无说明" : project.description)
                                            .font(.system(size: 10)).foregroundStyle(CCPalette.muted).lineLimit(2)
                                        HStack(spacing: 6) {
                                            CCStatusBadge(text: project.status == "active" ? "进行中" : "已归档", tone: project.status == "active" ? .green : .neutral)
                                            Text("创建者 \(project.createdBy.prefix(8))…").font(.system(size: 9)).foregroundStyle(CCPalette.faint)
                                        }
                                    }
                                    Spacer(minLength: 0)
                                }
                                .padding(11)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .background(
                                    workspace.selectedProject?.id == project.id ? CCPalette.accentWash : Color.white,
                                    in: RoundedRectangle(cornerRadius: 13, style: .continuous)
                                )
                                .overlay(
                                    RoundedRectangle(cornerRadius: 13)
                                        .stroke(workspace.selectedProject?.id == project.id ? CCPalette.sky.opacity(0.5) : CCPalette.line, lineWidth: 1)
                                )
                                .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                        }
                    }
                }
            }
            Text("共 \(workspace.projectTotal) 个当前筛选结果 · 已加载 \(workspace.projects.count) · 每页 20 条 · 当前角色 \(RoleTitle.display(profile.role))")
                .font(.system(size: 9)).foregroundStyle(CCPalette.faint)
            if workspace.projects.count < workspace.projectTotal {
                Button {
                    Task { await workspace.loadMoreProjects() }
                } label: { Label("加载更多项目", systemImage: "ellipsis.circle") }
                    .buttonStyle(CCSecondaryButtonStyle())
            }
        }
    }

    @ViewBuilder
    private var projectDetail: some View {
        if let project = workspace.selectedProject {
            VStack(alignment: .leading, spacing: 14) {
                CCCard {
                    VStack(alignment: .leading, spacing: 13) {
                        HStack(alignment: .top, spacing: 12) {
                            VStack(alignment: .leading, spacing: 5) {
                                HStack(spacing: 8) {
                                    Text(project.name).font(.system(size: 19, weight: .bold)).foregroundStyle(CCPalette.ink)
                                    CCStatusBadge(text: project.status == "active" ? "进行中" : "已归档", tone: project.status == "active" ? .green : .neutral)
                                }
                                Text(project.description.isEmpty ? "暂无项目说明" : project.description)
                                    .font(.system(size: 11)).foregroundStyle(CCPalette.muted).fixedSize(horizontal: false, vertical: true)
                                Text("项目 ID \(project.id) · 创建者 \(project.createdBy.prefix(8))… · 版本 \(project.version)")
                                    .font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.faint)
                            }
                            Spacer()
                            projectActions(project)
                        }
                    }
                }

                HStack {
                    VStack(alignment: .leading, spacing: 3) {
                        Text("视频与预算").font(.system(size: 15, weight: .bold)).foregroundStyle(CCPalette.ink)
                        Text("每个视频自动对应一个独立预算账户；归档不重置。")
                            .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                    }
                    Spacer()
                    if canManage(project) && project.status == "active" {
                        Button { showCreateVideo = true } label: { Label("新建视频", systemImage: "plus") }
                            .buttonStyle(CCPrimaryButtonStyle())
                            .disabled(workspace.isBusy)
                    }
                }

                CCStateContent(
                    phase: workspace.videosPhase,
                    loadingText: "正在读取项目视频…",
                    retry: { Task { await workspace.loadVideos() } }
                ) { videos in
                    if videos.isEmpty {
                        CCEmptyState(
                            symbol: "video.badge.plus",
                            title: "项目中还没有视频",
                            detail: canManage(project) && project.status == "active" ? "新建视频会自动创建预算账户，硬上限不超过 ¥10.00。" : "归档项目或只读角色不能新建视频。"
                        )
                    } else {
                        VStack(alignment: .leading, spacing: 9) {
                            VStack(spacing: 10) {
                                ForEach(videos) { video in videoRow(video, project: project) }
                            }
                            HStack {
                                Text("共 \(workspace.videoTotal) 个视频 · 已加载 \(workspace.videos.count) · 每页 20 条")
                                    .font(.system(size: 9)).foregroundStyle(CCPalette.faint)
                                Spacer()
                                if workspace.videos.count < workspace.videoTotal {
                                    Button {
                                        Task { await workspace.loadMoreVideos() }
                                    } label: { Label("加载更多视频", systemImage: "ellipsis.circle") }
                                        .buttonStyle(CCSecondaryButtonStyle())
                                }
                            }
                        }
                    }
                }
            }
        } else {
            CCEmptyState(
                symbol: "folder.badge.questionmark",
                title: "选择一个项目",
                detail: "从左侧选择项目查看视频与预算；或新建项目开始 M1 工作区。"
            )
        }
    }

    @ViewBuilder
    private func projectActions(_ project: ProjectDTO) -> some View {
        HStack(spacing: 8) {
            if canManage(project) && project.status == "active" {
                Button { editingProject = project } label: { Label("编辑", systemImage: "pencil") }
                    .buttonStyle(CCSecondaryButtonStyle())
                Button { pendingArchiveProject = project } label: { Label("归档", systemImage: "archivebox") }
                    .buttonStyle(CCSecondaryButtonStyle())
            } else if project.status == "archived" && WorkspacePermissions.canRestore(profile.role) {
                Button {
                    Task { await workspace.restoreProject(project) }
                } label: { Label("恢复项目", systemImage: "arrow.uturn.backward") }
                    .buttonStyle(CCPrimaryButtonStyle())
                    .disabled(workspace.isBusy)
            }
        }
    }

    private func videoRow(_ video: VideoDTO, project: ProjectDTO) -> some View {
        VStack(alignment: .leading, spacing: 11) {
            HStack(alignment: .top, spacing: 11) {
                Image(systemName: "film.fill").font(.system(size: 13, weight: .semibold)).foregroundStyle(CCPalette.accent)
                    .frame(width: 35, height: 35).background(CCPalette.accentWash, in: RoundedRectangle(cornerRadius: 10))
                VStack(alignment: .leading, spacing: 4) {
                    HStack(spacing: 7) {
                        Text(video.title).font(.system(size: 13, weight: .bold)).foregroundStyle(CCPalette.ink)
                        CCStatusBadge(text: video.status == "active" ? "进行中" : "已归档", tone: video.status == "active" ? .green : .neutral)
                        CCStatusBadge(text: video.aspectRatio, tone: .blue)
                        if video.targetDurationSeconds != nil {
                            CCStatusBadge(text: "目标 \(video.targetDurationSeconds!)s", tone: .neutral)
                        }
                    }
                    if !video.description.isEmpty {
                        Text(video.description).font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                    }
                    Text("视频 \(video.id.prefix(8))… · 预算 \(video.budgetId.prefix(8))… · 硬上限 ¥10.00 · 账户上限 \(MoneyFormat.yuan(video.limitFen))")
                        .font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.faint)
                }
                Spacer()
                if video.status == "active" && canManage(project) {
                    HStack(spacing: 7) {
                        Button { showSourcesVideo = video } label: { Label("来源", systemImage: "list.bullet.rectangle") }
                            .buttonStyle(CCSecondaryButtonStyle())
                        Button { editingVideo = video } label: { Label("编辑", systemImage: "pencil") }
                            .buttonStyle(CCSecondaryButtonStyle())
                        Button { pendingArchiveVideo = video } label: { Text("归档") }
                            .buttonStyle(CCSecondaryButtonStyle())
                    }
                } else if video.status == "archived" && WorkspacePermissions.canRestore(profile.role) {
                    HStack(spacing: 7) {
                        Button { showSourcesVideo = video } label: { Label("来源", systemImage: "list.bullet.rectangle") }
                            .buttonStyle(CCSecondaryButtonStyle())
                        Button {
                            Task {
                                await workspace.restoreVideo(video)
                                await budgets.load()
                            }
                        } label: { Text("恢复") }.buttonStyle(CCSecondaryButtonStyle())
                    }
                } else {
                    Button { showSourcesVideo = video } label: { Label("来源", systemImage: "list.bullet.rectangle") }
                        .buttonStyle(CCSecondaryButtonStyle())
                }
            }
            HStack(spacing: 17) {
                videoAmount("已花", video.spentFen, CCPalette.ink)
                videoAmount("预留", video.reservedFen, CCPalette.accent)
                videoAmount("不确定", video.uncertainFen, CCPalette.amber)
                videoAmount("剩余", video.remainingFen, CCPalette.green)
                if video.overageFen > 0 { videoAmount("超预留异常", video.overageFen, CCPalette.red) }
                Spacer()
                CCStatusBadge(
                    text: video.billingException ? "BillingException 已阻断" : budgetStatus(video.budgetStatus),
                    tone: video.billingException || video.budgetStatus == "budget_blocked" ? .red : (video.budgetStatus == "active" ? .green : .amber)
                )
            }
        }
        .padding(14)
        .background(Color.white, in: RoundedRectangle(cornerRadius: 15, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 15).stroke(CCPalette.line, lineWidth: 1))
    }

    private func videoAmount(_ title: String, _ fen: Int, _ color: Color) -> some View {
        HStack(spacing: 4) {
            Text(title).font(.system(size: 9)).foregroundStyle(CCPalette.muted)
            Text(MoneyFormat.yuan(fen)).font(.system(size: 11, weight: .bold, design: .rounded)).foregroundStyle(color)
        }
    }

    private func budgetStatus(_ value: String) -> String {
        switch value {
        case "active": "预算可用"
        case "exhausted": "额度已占满"
        case "budget_blocked": "预算已阻断"
        case "closed": "预算已关闭"
        default: value
        }
    }

    private func canManage(_ project: ProjectDTO) -> Bool {
        WorkspacePermissions.canManageProject(role: profile.role, userId: profile.user.id, createdBy: project.createdBy)
    }
}

private struct ProjectFormSheet: View {
    let title: String
    let submitTitle: String
    let onSubmit: (String, String) async -> Bool
    @Environment(\.dismiss) private var dismiss
    @State private var name: String
    @State private var detail: String
    @State private var errorMessage: String?
    @State private var isSaving = false

    init(title: String, initialName: String, initialDescription: String, submitTitle: String, onSubmit: @escaping (String, String) async -> Bool) {
        self.title = title
        self.submitTitle = submitTitle
        self.onSubmit = onSubmit
        _name = State(initialValue: initialName)
        _detail = State(initialValue: initialDescription)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(title).font(.system(size: 19, weight: .bold)).foregroundStyle(CCPalette.ink)
            VStack(alignment: .leading, spacing: 6) {
                Text("项目名称").font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.muted)
                TextField("例如：春季新品短视频", text: $name).textFieldStyle(.roundedBorder)
            }
            VStack(alignment: .leading, spacing: 6) {
                Text("项目说明").font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.muted)
                TextEditor(text: $detail)
                    .font(.system(size: 12))
                    .frame(height: 100)
                    .padding(5)
                    .background(Color.white, in: RoundedRectangle(cornerRadius: 6))
                    .overlay(RoundedRectangle(cornerRadius: 6).stroke(CCPalette.line, lineWidth: 1))
            }
            if let errorMessage { CCMessageBanner(text: errorMessage, tone: .red) }
            HStack {
                Spacer()
                Button("取消") { dismiss() }.buttonStyle(CCSecondaryButtonStyle())
                Button {
                    let clean = name.trimmingCharacters(in: .whitespacesAndNewlines)
                    guard !clean.isEmpty else { errorMessage = "项目名称不能为空"; return }
                    isSaving = true
                    Task {
                        let ok = await onSubmit(clean, detail)
                        isSaving = false
                        if ok { dismiss() } else { errorMessage = "保存失败，请检查名称或登录状态。" }
                    }
                } label: {
                    HStack(spacing: 6) {
                        if isSaving { ProgressView().controlSize(.mini).tint(.white) }
                        Text(isSaving ? "保存中…" : submitTitle)
                    }
                }
                .buttonStyle(CCPrimaryButtonStyle())
                .disabled(isSaving)
            }
        }
        .padding(24)
        .frame(width: 460)
        .background(CCPalette.canvas)
        .preferredColorScheme(.light)
    }
}

private struct VideoFormSheet: View {
    let projectName: String
    let editing: VideoDTO?
    let onSubmit: (String, String, Int?, String) async -> Bool
    @Environment(\.dismiss) private var dismiss
    @State private var title: String
    @State private var detail: String
    @State private var duration: String
    @State private var aspect: String
    @State private var errorMessage: String?
    @State private var isSaving = false

    init(projectName: String, editing: VideoDTO? = nil, onSubmit: @escaping (String, String, Int?, String) async -> Bool) {
        self.projectName = projectName
        self.editing = editing
        self.onSubmit = onSubmit
        _title = State(initialValue: editing?.title ?? "")
        _detail = State(initialValue: editing?.description ?? "")
        _duration = State(initialValue: editing.map { $0.targetDurationSeconds.map(String.init) ?? "" } ?? "30")
        _aspect = State(initialValue: editing?.aspectRatio ?? "9:16")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 15) {
            VStack(alignment: .leading, spacing: 4) {
                Text(editing == nil ? "新建视频" : "编辑视频").font(.system(size: 19, weight: .bold)).foregroundStyle(CCPalette.ink)
                Text(editing == nil ? "所属项目：\(projectName) · 创建时自动建立 ¥10.00 硬上限预算" : "所属项目：\(projectName) · 仅修改标题、说明、目标时长与画幅；原预算账户与成本不变")
                    .font(.system(size: 11)).foregroundStyle(CCPalette.muted)
            }
            VStack(alignment: .leading, spacing: 6) {
                Text("视频标题").font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.muted)
                TextField("例如：春日咖啡 15 秒短片", text: $title).textFieldStyle(.roundedBorder)
            }
            VStack(alignment: .leading, spacing: 6) {
                Text("视频说明").font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.muted)
                TextField("目标平台、内容方向等", text: $detail).textFieldStyle(.roundedBorder)
            }
            HStack(spacing: 13) {
                VStack(alignment: .leading, spacing: 6) {
                    Text("目标时长（秒）").font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.muted)
                    TextField("1–3600", text: $duration).textFieldStyle(.roundedBorder)
                }
                VStack(alignment: .leading, spacing: 6) {
                    Text("画幅").font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.muted)
                    Picker("画幅", selection: $aspect) {
                        Text("9:16 竖版").tag("9:16")
                        Text("16:9 横版").tag("16:9")
                        Text("1:1 方形").tag("1:1")
                    }.labelsHidden().pickerStyle(.segmented)
                }
            }
            if let errorMessage { CCMessageBanner(text: errorMessage, tone: .red) }
            HStack {
                Spacer()
                Button("取消") { dismiss() }.buttonStyle(CCSecondaryButtonStyle())
                Button {
                    let clean = title.trimmingCharacters(in: .whitespacesAndNewlines)
                    guard !clean.isEmpty else { errorMessage = "视频标题不能为空"; return }
                    let seconds = duration.trimmingCharacters(in: .whitespaces).isEmpty ? nil : Int(duration)
                    if !duration.trimmingCharacters(in: .whitespaces).isEmpty && (seconds == nil || !(1...3600).contains(seconds!)) {
                        errorMessage = "目标时长需为 1–3600 的整数秒，或留空"
                        return
                    }
                    isSaving = true
                    Task {
                        let ok = await onSubmit(clean, detail, seconds, aspect)
                        isSaving = false
                        if ok { dismiss() } else { errorMessage = "创建视频失败，请检查项目状态。" }
                    }
                } label: {
                    HStack(spacing: 6) {
                        if isSaving { ProgressView().controlSize(.mini).tint(.white) }
                        Text(isSaving ? "保存中…" : (editing == nil ? "创建视频与预算" : "保存视频修改"))
                    }
                }
                .buttonStyle(CCPrimaryButtonStyle())
                .disabled(isSaving)
            }
        }
        .padding(24)
        .frame(width: 520)
        .background(CCPalette.canvas)
        .preferredColorScheme(.light)
    }
}
