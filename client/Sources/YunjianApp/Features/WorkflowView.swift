import SwiftUI
import YunjianCore

struct WorkflowView: View {
    let profile: MeDTO
    @EnvironmentObject private var workflow: WorkflowViewModel
    @EnvironmentObject private var workspace: WorkspaceViewModel
    @EnvironmentObject private var budgets: BudgetViewModel
    @State private var title = "M2 原生工作流"
    @State private var idea = "一杯咖啡的量子灵感短片"
    @State private var duration = "3"
    @State private var fps = 24
    @State private var showCanvas = false

    private var project: ProjectDTO? { workspace.selectedProject }
    private var video: VideoDTO? { workspace.videos.first(where: { $0.status == "active" }) }
    private var definition: WorkflowDefinitionDTO? { workflow.definitions.first(where: { $0.name == "default-n01-n19" && $0.status == "published" }) }

    var body: some View {
        CCPageStack {
            HStack {
                CCPageTitle(title: "创作工作流", subtitle: "真实 WorkflowRun / StageTask / 四审核门禁 / FFmpeg 草片与成片。N03 脚本字幕、N04 本地模板文案、N19 启发式策略为免费平替；N06 使用 Apple 本地语音，不冒充第三方大模型。")
                Spacer()
                Button { Task { await workflow.reload() } } label: { Label("刷新运行", systemImage: "arrow.clockwise") }
                    .buttonStyle(CCSecondaryButtonStyle()).disabled(workflow.isLoading)
            }
            CCBudgetStrip(aggregate: budgets.aggregate)
            if let message = workflow.message { CCMessageBanner(text: message, tone: .green) }
            if let error = workflow.errorMessage { CCMessageBanner(text: error, tone: .red) }
            startCard
            HStack(alignment: .top, spacing: 14) {
                runList.frame(width: 290)
                runDetail.frame(maxWidth: .infinity)
            }
        }
        .task { await workflow.reload() }
        .sheet(isPresented: $showCanvas) { WorkflowDefinitionCanvasView().environmentObject(workflow) }
    }

    private var startCard: some View {
        CCCard(padding: 14) {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Text("启动运行").font(.system(size: 13, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Spacer()
                    CCStatusBadge(text: definition.map { "定义 v\($0.version) · \($0.checksum.prefix(8))…" } ?? "加载定义", tone: .blue)
                    CCStatusBadge(text: "零金额预算路径", tone: .green)
                    if ["owner", "admin"].contains(profile.role) {
                        if workflow.editingDraft != nil {
                            Button("打开草稿画布") { showCanvas = true }.buttonStyle(CCSecondaryButtonStyle())
                        } else {
                            Button("创建草稿版本") {
                                Task {
                                    let name = "custom-\(Int(Date().timeIntervalSince1970) % 100000)"
                                    if await workflow.createDraftFromDefault(name: name) != nil { showCanvas = true }
                                }
                            }.buttonStyle(CCSecondaryButtonStyle()).disabled(workflow.isBusy)
                        }
                    }
                }
                HStack(spacing: 9) {
                    TextField("标题", text: $title).textFieldStyle(.roundedBorder).frame(width: 190)
                    TextField("创意简报", text: $idea).textFieldStyle(.roundedBorder)
                    TextField("秒", text: $duration).textFieldStyle(.roundedBorder).frame(width: 54)
                    Picker("FPS", selection: $fps) { ForEach([24, 25, 30, 60], id: \.self) { Text("\($0)fps").tag($0) } }.labelsHidden().frame(width: 88)
                    Button {
                        guard let project, let video, let seconds = Double(duration), seconds > 0, seconds <= 180 else { return }
                        Task { _ = await workflow.startRun(projectId: project.id, videoId: video.id, title: title, idea: idea, durationSeconds: seconds, fps: fps) }
                    } label: { Label("启动 N01–N19", systemImage: "play.fill") }
                        .buttonStyle(CCPrimaryButtonStyle())
                        .disabled(project == nil || video == nil || workflow.isBusy || definition == nil)
                }
                Text("项目：\(project?.name ?? "尚未选择") · 视频：\(video?.title ?? "尚无 active 视频") · 样例模式按当前项目的来源顺序与标题渲染；具体参数见下方阶段输出。")
                    .font(.system(size: 9)).foregroundStyle(CCPalette.faint)
            }
        }
    }

    private var runList: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("运行历史 · \(workflow.runs.count)").font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
            if workflow.runs.isEmpty { CCEmptyState(symbol: "play.circle", title: "暂无 M2 运行", detail: "选择项目和 active 视频后启动。") }
            ForEach(workflow.runs) { run in
                Button { Task { await workflow.selectRun(run.id) } } label: {
                    HStack(alignment: .top) {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(run.title).font(.system(size: 11, weight: .bold)).foregroundStyle(CCPalette.ink).lineLimit(1)
                            Text("v\(run.definitionVersion) · revision \(run.currentRevision) · \(run.createdAt)").font(.system(size: 8, design: .monospaced)).foregroundStyle(CCPalette.muted)
                        }
                        Spacer()
                        CCStatusBadge(text: run.status, tone: statusTone(run.status))
                    }
                    .padding(10).background(workflow.selectedRun?.id == run.id ? CCPalette.accentWash : Color.white, in: RoundedRectangle(cornerRadius: 11))
                    .overlay(RoundedRectangle(cornerRadius: 11).stroke(CCPalette.line, lineWidth: 1))
                }.buttonStyle(.plain)
            }
        }
    }

    @ViewBuilder
    private var runDetail: some View {
        if let run = workflow.selectedRun {
            VStack(alignment: .leading, spacing: 12) {
                CCCard(padding: 14) {
                    VStack(alignment: .leading, spacing: 9) {
                        HStack {
                            VStack(alignment: .leading, spacing: 3) {
                                Text(run.title).font(.system(size: 17, weight: .bold)).foregroundStyle(CCPalette.ink)
                                Text("RUN \(run.id) · 定义 v\(run.definitionVersion) · 当前 revision \(run.currentRevision)").font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.muted)
                            }
                            Spacer()
                            CCStatusBadge(text: run.status, tone: statusTone(run.status))
                            Button { Task { await workflow.refreshSelected() } } label: { Label("刷新此运行", systemImage: "arrow.clockwise") }.buttonStyle(CCSecondaryButtonStyle())
                            if !["succeeded", "failed", "cancelled"].contains(run.status) {
                                Button("取消运行") { Task { await workflow.cancelSelected() } }.buttonStyle(CCSecondaryButtonStyle()).disabled(workflow.isBusy)
                            }
                        }
                        if let err = run.errorMessage { CCMessageBanner(text: err, tone: .red) }
                        if let rev = run.revision {
                            Text("Revision \(rev.revisionNumber) · \(rev.triggerType)\(rev.triggerReason.isEmpty ? "" : " · \(rev.triggerReason)") · \(rev.createdAt)")
                                .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                        }
                    }
                }
                LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8), count: 4), spacing: 8) {
                    ForEach(run.tasks) { task in taskCard(task) }
                }
                CCCard(padding: 14) {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("不可变产物 · \(run.artifacts.count) · 审核决定 \(run.reviews.count)").font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                        if run.artifacts.isEmpty { Text("尚无产物；草片/成片由真实 FFmpeg 生成。").font(.system(size: 10)).foregroundStyle(CCPalette.muted) }
                        ForEach(run.artifacts) { artifact in
                            HStack {
                                CCStatusBadge(text: artifact.kind, tone: artifact.kind == "video_final" ? .green : .blue)
                                VStack(alignment: .leading, spacing: 2) {
                                    Text("\(artifact.name) · \(MediaFormat.bytes(artifact.sizeBytes))").font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.ink)
                                    Text("SHA-256 \(artifact.sha256) · \(artifact.mimeType)").font(.system(size: 8, design: .monospaced)).foregroundStyle(CCPalette.muted).lineLimit(1)
                                }
                                Spacer()
                                Button("下载到本机临时文件") { Task { _ = await workflow.downloadArtifact(artifact) } }.buttonStyle(CCSecondaryButtonStyle())
                            }.padding(8).background(CCPalette.surfaceSoft, in: RoundedRectangle(cornerRadius: 9))
                        }
                    }
                }
            }
        } else {
            CCEmptyState(symbol: "point.3.connected.trianglepath.dotted", title: "选择或启动一个运行", detail: "运行由独立 PostgreSQL worker 执行；人工审核门禁在 N05/N10/N13/N15 等待决策。")
        }
    }

    private func taskCard(_ task: WorkflowTaskDTO) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack {
                Text(task.stageCode).font(.system(size: 11, weight: .bold, design: .rounded)).foregroundStyle(CCPalette.accent)
                Spacer()
                CCStatusBadge(text: task.status, tone: statusTone(task.status))
            }
            Text(task.stageName).font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.ink)
            Text("rev \(task.inputRevision) · attempt \(task.attempt)/\(task.maxAttempts)").font(.system(size: 8, design: .monospaced)).foregroundStyle(CCPalette.muted)
            if let err = task.errorMessage { Text(err).font(.system(size: 8)).foregroundStyle(CCPalette.red).lineLimit(3) }
        }
        .padding(10).frame(maxWidth: .infinity, minHeight: 82, alignment: .topLeading)
        .background(Color.white, in: RoundedRectangle(cornerRadius: 11))
        .overlay(RoundedRectangle(cornerRadius: 11).stroke(task.status == "waiting_review" ? CCPalette.amber : CCPalette.line, lineWidth: 1))
    }

    private func statusTone(_ status: String) -> CCStatusTone {
        switch status {
        case "succeeded", "active": .green
        case "failed", "blocked", "cancelled": .red
        case "waiting_review", "queued", "pending": .amber
        default: .blue
        }
    }
}
