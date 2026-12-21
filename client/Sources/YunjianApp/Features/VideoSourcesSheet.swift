import SwiftUI
import YunjianCore

struct VideoSourcesSheet: View {
    let video: VideoDTO
    let profile: MeDTO
    @EnvironmentObject private var workspace: WorkspaceViewModel
    @Environment(\.dismiss) private var dismiss
    @State private var selectedRole = "visual"
    @State private var selectedAssetId = ""
    @State private var pendingRemove: VideoSourceDTO?

    private let roles = ["visual", "voiceover", "music", "reference"]

    private var project: ProjectDTO? {
        workspace.projects.first(where: { $0.id == video.projectId })
    }

    private var canManage: Bool {
        guard let project, video.status == "active", project.status == "active" else { return false }
        return WorkspacePermissions.canManageProject(role: profile.role, userId: profile.user.id, createdBy: project.createdBy)
    }

    private var compatibleAssets: [AssetDTO] {
        workspace.sourceAssetOptions.filter { kindAllowed(kind: $0.kind, for: selectedRole) }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            HStack(alignment: .top, spacing: 12) {
                VStack(alignment: .leading, spacing: 4) {
                    Text("视频素材来源").font(.system(size: 19, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("\(video.title) · \(video.aspectRatio) · 多对多来源表记录确切版本、角色与顺序")
                        .font(.system(size: 11)).foregroundStyle(CCPalette.muted)
                    Text("同一素材可被多个视频引用；移除来源仅解除关联，不删除素材、版本、对象或授权历史。")
                        .font(.system(size: 10)).foregroundStyle(CCPalette.faint)
                }
                Spacer()
                Button("关闭") { dismiss() }.buttonStyle(CCSecondaryButtonStyle())
            }

            if let error = workspace.sourcesError {
                CCMessageBanner(text: error, tone: .red)
            } else if let message = workspace.actionMessage, message.contains("来源") || message.contains("顺序") {
                CCMessageBanner(text: message, tone: .green)
            }

            if !canManage {
                CCMessageBanner(
                    text: video.status == "archived" || project?.status == "archived"
                        ? "归档视频或项目只读；恢复后可编辑来源。"
                        : "当前角色对此视频来源只读；Owner/Admin 或所属 Creator 可维护。",
                    tone: .blue
                )
            } else {
                addForm
            }

            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text("已登记来源").font(.system(size: 13, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("顺序决定后续时间线/渲染引用次序；角色必须与素材类型匹配。")
                        .font(.system(size: 9)).foregroundStyle(CCPalette.muted)
                }
                Spacer()
                Button { Task { await workspace.loadVideoSources(reset: true) } } label: {
                    Label("刷新来源", systemImage: "arrow.clockwise")
                }.buttonStyle(CCSecondaryButtonStyle())
            }

            ScrollView {
                VStack(spacing: 8) {
                    if workspace.videoSources.isEmpty {
                        CCEmptyState(
                            symbol: "list.bullet.rectangle",
                            title: "尚无视频来源",
                            detail: canManage ? "从上方选择素材与角色后添加；首次添加默认引用素材当前版本。" : "当前角色只读。"
                        )
                    } else {
                        ForEach(Array(workspace.videoSources.enumerated()), id: \.element.id) { index, source in
                            sourceRow(source, index: index)
                        }
                    }
                }
                .padding(.vertical, 1)
            }
            HStack {
                Text("共 \(workspace.videoSourcesTotal) 个来源 · 已加载 \(workspace.videoSources.count) · 每页 20 条")
                    .font(.system(size: 9)).foregroundStyle(CCPalette.faint)
                Spacer()
                if workspace.videoSources.count < workspace.videoSourcesTotal {
                    Button("加载更多来源") { Task { await workspace.loadMoreVideoSources() } }
                        .buttonStyle(CCSecondaryButtonStyle())
                }
            }
        }
        .padding(22)
        .frame(width: 820, height: 680)
        .background(CCPalette.canvas)
        .preferredColorScheme(.light)
        .task(id: video.id) { await workspace.openVideoSources(video) }
        .onChange(of: selectedRole) { _, _ in
            if !compatibleAssets.contains(where: { $0.id == selectedAssetId }) { selectedAssetId = "" }
        }
        .confirmationDialog(
            "移除视频来源？", isPresented: Binding(
                get: { pendingRemove != nil }, set: { if !$0 { pendingRemove = nil } }
            ), presenting: pendingRemove
        ) { source in
            Button("移除来源", role: .destructive) {
                pendingRemove = nil
                Task { await workspace.removeVideoSource(source) }
            }
            Button("取消", role: .cancel) { pendingRemove = nil }
        } message: { source in
            Text("将移除“\(source.assetName) · v\(source.versionNumber)”的\(AuthorizationLabels.sourceRole(source.role))来源关联；素材与授权历史保留。")
        }
    }

    private var addForm: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 10) {
                VStack(alignment: .leading, spacing: 4) {
                    Text("来源角色").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
                    Picker("来源角色", selection: $selectedRole) {
                        ForEach(roles, id: \.self) { role in Text(AuthorizationLabels.sourceRole(role)).tag(role) }
                    }.labelsHidden().frame(width: 126)
                }
                VStack(alignment: .leading, spacing: 4) {
                    Text("素材（当前可见 / active）").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
                    Picker("素材", selection: $selectedAssetId) {
                        Text("请选择匹配类型的素材").tag("")
                        ForEach(compatibleAssets) { asset in
                            Text("\(asset.name) · v\(asset.currentVersionNumber ?? 1) · \(kindTitle(asset.kind))").tag(asset.id)
                        }
                    }.labelsHidden()
                }
                Button {
                    let assetId = selectedAssetId
                    Task {
                        if await workspace.addVideoSource(assetId: assetId, role: selectedRole) {
                            selectedAssetId = ""
                        }
                    }
                } label: { Label("添加当前版本", systemImage: "plus.circle.fill") }
                    .buttonStyle(CCPrimaryButtonStyle())
                    .disabled(selectedAssetId.isEmpty || workspace.isBusy)
            }
            HStack {
                Text("已加载可选素材 \(workspace.sourceAssetOptions.count) / \(workspace.sourceAssetTotal) · 画面需视频/图片，配音与音乐需音频，参考任意。")
                    .font(.system(size: 9)).foregroundStyle(CCPalette.faint)
                Spacer()
                if workspace.sourceAssetOptions.count < workspace.sourceAssetTotal {
                    Button("加载更多可选素材") { Task { await workspace.loadMoreSourceAssetOptions() } }
                        .buttonStyle(CCSecondaryButtonStyle())
                }
            }
        }
        .padding(13)
        .background(Color.white, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 14).stroke(CCPalette.line, lineWidth: 1))
    }

    private func sourceRow(_ source: VideoSourceDTO, index: Int) -> some View {
        HStack(spacing: 10) {
            Text("\(source.sortOrder + 1)")
                .font(.system(size: 11, weight: .bold, design: .rounded)).foregroundStyle(CCPalette.accent)
                .frame(width: 28, height: 28).background(CCPalette.accentWash, in: RoundedRectangle(cornerRadius: 8))
            Image(systemName: kindSymbol(source.kind)).font(.system(size: 12, weight: .semibold))
                .foregroundStyle(CCPalette.violet).frame(width: 25)
            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 6) {
                    Text(source.assetName).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink).lineLimit(1)
                    CCStatusBadge(text: AuthorizationLabels.sourceRole(source.role), tone: .violet)
                    CCStatusBadge(text: "v\(source.versionNumber)", tone: .blue)
                    CCStatusBadge(text: kindTitle(source.kind), tone: .neutral)
                }
                Text("\(source.originalFilename) · \(MediaFormat.bytes(source.sizeBytes)) · SHA \(source.sha256.prefix(10))… · 素材 \(source.assetId.prefix(8))…")
                    .font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.muted).lineLimit(1)
            }
            Spacer(minLength: 4)
            if canManage {
                Button { Task { await workspace.moveVideoSource(source, offset: -1) } } label: { Image(systemName: "arrow.up") }
                    .buttonStyle(CCSecondaryButtonStyle())
                    .disabled(index == 0 || workspace.isBusy)
                    .help("上移")
                Button { Task { await workspace.moveVideoSource(source, offset: 1) } } label: { Image(systemName: "arrow.down") }
                    .buttonStyle(CCSecondaryButtonStyle())
                    .disabled(index >= workspace.videoSources.count - 1 || workspace.isBusy)
                    .help("下移")
                Menu("改角色") {
                    ForEach(roles.filter { kindAllowed(kind: source.kind, for: $0) && $0 != source.role }, id: \.self) { role in
                        Button(AuthorizationLabels.sourceRole(role)) {
                            Task { await workspace.updateVideoSourceRole(source, role: role) }
                        }
                    }
                }
                .menuStyle(.borderlessButton)
                .fixedSize()
                .disabled(workspace.isBusy)
                Button("移除") { pendingRemove = source }
                    .buttonStyle(CCSecondaryButtonStyle())
                    .disabled(workspace.isBusy)
            }
        }
        .padding(11)
        .background(Color.white, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(CCPalette.line, lineWidth: 1))
    }

    private func kindAllowed(kind: String, for role: String) -> Bool {
        switch role {
        case "visual": return ["video", "image"].contains(kind)
        case "voiceover", "music": return kind == "audio"
        default: return true
        }
    }

    private func kindTitle(_ kind: String) -> String {
        switch kind { case "video": "视频"; case "audio": "音频"; case "image": "图片"; default: kind }
    }

    private func kindSymbol(_ kind: String) -> String {
        switch kind { case "video": "film.fill"; case "audio": "waveform"; case "image": "photo.fill"; default: "doc.fill" }
    }
}
