import AVKit
import AppKit
import SwiftUI
import UniformTypeIdentifiers
import YunjianCore

private enum AssetImportMode {
    case newAsset(projectId: String)
    case newVersion(AssetDTO)
}

struct AssetsView: View {
    let profile: MeDTO
    @EnvironmentObject private var workspace: WorkspaceViewModel
    @EnvironmentObject private var budgets: BudgetViewModel
    @State private var showImporter = false
    @State private var importMode: AssetImportMode?
    @State private var uploadProjectId = ""
    @State private var pendingArchiveAsset: AssetDTO?
    @State private var renamingAsset: AssetDTO?
    @State private var pendingRevokeGrant: AuthorizationGrantDTO?
    @State private var showGrantSheet = false

    private var canManageRights: Bool { WorkspacePermissions.canManageRights(profile.role) }

    var body: some View {
        CCPageStack {
            HStack(alignment: .center, spacing: 12) {
                CCPageTitle(title: "素材资产", subtitle: "本地流式上传 · FFprobe 探测 · SHA-256 去重 · 原生预览 · Rights & Consent 授权与撤销。")
                Spacer()
                Button {
                    Task { await workspace.loadAssets(); await workspace.loadOverview() }
                } label: { Label("刷新", systemImage: "arrow.clockwise") }
                    .buttonStyle(CCSecondaryButtonStyle())
                    .disabled(workspace.assetsPhase.isLoading)
            }
            CCBudgetStrip(aggregate: budgets.aggregate)
            uploadBar
            if let message = workspace.actionMessage, !message.hasPrefix("已创建项目") {
                CCMessageBanner(text: message, tone: message.contains("已") || message.contains("正在") ? (message.contains("正在") ? .blue : .green) : .red)
            }
            HStack(alignment: .top, spacing: 15) {
                assetBrowser.frame(width: 385)
                assetDetail.frame(maxWidth: .infinity)
            }
        }
        .task(id: "\(workspace.assetProjectId)|\(workspace.assetKind)|\(workspace.assetStatus)|\(workspace.assetSearch)") {
            try? await Task.sleep(nanoseconds: 280_000_000)
            if !Task.isCancelled { await workspace.loadAssets() }
        }
        .onAppear {
            if uploadProjectId.isEmpty {
                uploadProjectId = workspace.selectedProject?.id ?? workspace.projects.first(where: { $0.status == "active" })?.id ?? ""
            }
        }
        .onChange(of: workspace.projects.count) { _, _ in
            if uploadProjectId.isEmpty || !workspace.projects.contains(where: { $0.id == uploadProjectId }) {
                uploadProjectId = workspace.selectedProject?.id ?? workspace.projects.first(where: { $0.status == "active" })?.id ?? ""
            }
        }
        .fileImporter(
            isPresented: $showImporter,
            allowedContentTypes: importerAllowedTypes,
            allowsMultipleSelection: false
        ) { result in
            guard let mode = importMode else { return }
            switch result {
            case .success(let urls):
                guard let url = urls.first else { return }
                switch mode {
                case .newAsset(let projectId): workspace.startUpload(projectId: projectId, fileURL: url)
                case .newVersion(let target): workspace.startAssetVersionUpload(asset: target, fileURL: url)
                }
            case .failure(let error):
                workspace.actionMessage = "选择媒体文件失败：\(error.localizedDescription)"
            }
            importMode = nil
        }
        .sheet(isPresented: $showGrantSheet) {
            if let asset = workspace.selectedAsset {
                GrantFormSheet(assetName: asset.name)
            }
        }
        .sheet(item: $renamingAsset) { asset in
            AssetRenameSheet(asset: asset)
        }
        .confirmationDialog(
            "归档素材？", isPresented: Binding(
                get: { pendingArchiveAsset != nil },
                set: { if !$0 { pendingArchiveAsset = nil } }
            ), presenting: pendingArchiveAsset
        ) { asset in
            Button("归档素材", role: .destructive) {
                pendingArchiveAsset = nil
                Task { await workspace.archiveAsset(asset) }
            }
            Button("取消", role: .cancel) { pendingArchiveAsset = nil }
        } message: { asset in
            Text("将归档“\(asset.name)”。本地对象、预算账户和授权历史继续保留，Owner/Admin 可恢复。")
        }
        .confirmationDialog(
            "撤销这项授权？", isPresented: Binding(
                get: { pendingRevokeGrant != nil },
                set: { if !$0 { pendingRevokeGrant = nil } }
            ), presenting: pendingRevokeGrant
        ) { grant in
            Button("确认撤销授权", role: .destructive) {
                pendingRevokeGrant = nil
                Task { await workspace.revokeAuthorization(grant, reason: "通过 macOS 素材资产页人工撤销") }
            }
            Button("取消", role: .cancel) { pendingRevokeGrant = nil }
        } message: { grant in
            Text("将撤销“\(grant.subjectName)”的授权；原授权信息与 granted/revoked 事件会永久保留，不会删除历史。")
        }
    }

    private var activeProjects: [ProjectDTO] {
        workspace.projects.filter { $0.status == "active" }
    }

    private var uploadBar: some View {
        VStack(alignment: .leading, spacing: 9) {
        HStack(spacing: 10) {
            Image(systemName: "arrow.up.circle.fill")
                .font(.system(size: 18, weight: .semibold))
                .foregroundStyle(CCPalette.accent)
            VStack(alignment: .leading, spacing: 2) {
                Text("上传到项目").font(.system(size: 11, weight: .bold)).foregroundStyle(CCPalette.ink)
                Text("mp4/mov/m4v · mp3/wav/m4a · jpg/jpeg/png/webp · 单文件上限 2GB")
                    .font(.system(size: 9)).foregroundStyle(CCPalette.muted)
            }
            Spacer()
            Picker("上传到项目", selection: $uploadProjectId) {
                Text("选择已加载的项目").tag("")
                ForEach(activeProjects) { project in
                    Text(project.name).tag(project.id)
                }
            }
            .labelsHidden()
            .frame(width: 220)
            .disabled(workspace.isUploading)
            if workspace.isUploading {
                Button { workspace.cancelUpload() } label: {
                    Label("取消上传", systemImage: "xmark.circle")
                }
                .buttonStyle(CCSecondaryButtonStyle())
            } else {
                Button {
                    importMode = .newAsset(projectId: uploadProjectId)
                    showImporter = true
                } label: {
                    Label("选择本地文件上传", systemImage: "arrow.up.doc")
                }
                .buttonStyle(CCPrimaryButtonStyle())
                .disabled(uploadProjectId.isEmpty)
            }
        }
        if workspace.isUploading {
            HStack(spacing: 10) {
                ProgressView(value: workspace.uploadProgress ?? 0)
                    .progressViewStyle(.linear)
                    .tint(CCPalette.accent)
                Text("\(Int(((workspace.uploadProgress ?? 0) * 100).rounded()))% · \(MediaFormat.bytes(Int(workspace.uploadSentBytes))) / \(workspace.uploadTotalBytes > 0 ? MediaFormat.bytes(Int(workspace.uploadTotalBytes)) : "准备中")")
                    .font(.system(size: 10, weight: .semibold, design: .monospaced))
                    .foregroundStyle(CCPalette.accent)
                    .frame(width: 190, alignment: .trailing)
            }
        }
        }
        .padding(.horizontal, 15).padding(.vertical, 12)
        .background(Color.white, in: RoundedRectangle(cornerRadius: 15, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 15).stroke(CCPalette.line, lineWidth: 1))
    }

    private func allowedTypes(for kind: String) -> [UTType] {
        switch kind {
        case "video": return [.movie]
        case "audio": return [.audio]
        case "image": return [.image]
        default: return [.movie, .audio, .image]
        }
    }

    private var importerAllowedTypes: [UTType] {
        switch importMode {
        case .newVersion(let target): return allowedTypes(for: target.kind)
        case .newAsset, .none: return [.movie, .audio, .image]
        }
    }

    private var assetBrowser: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 7) {
                Image(systemName: "magnifyingglass").foregroundStyle(CCPalette.faint)
                TextField("搜索素材名称或文件名", text: $workspace.assetSearch)
                    .textFieldStyle(.plain).font(.system(size: 12))
                if !workspace.assetSearch.isEmpty {
                    Button { workspace.assetSearch = "" } label: {
                        Image(systemName: "xmark.circle.fill").foregroundStyle(CCPalette.faint)
                    }.buttonStyle(.plain)
                }
            }
            .padding(.horizontal, 11).frame(height: 36)
            .background(Color.white, in: RoundedRectangle(cornerRadius: 11))
            .overlay(RoundedRectangle(cornerRadius: 11).stroke(CCPalette.line, lineWidth: 1))
            HStack(spacing: 7) {
                Picker("项目", selection: $workspace.assetProjectId) {
                    Text("全部项目").tag("")
                    ForEach(workspace.projects) { project in Text(project.name).tag(project.id) }
                }.labelsHidden().frame(maxWidth: .infinity)
                Picker("类型", selection: $workspace.assetKind) {
                    Text("全部类型").tag("")
                    Text("视频").tag("video")
                    Text("音频").tag("audio")
                    Text("图片").tag("image")
                }.labelsHidden().frame(width: 105)
                Picker("状态", selection: $workspace.assetStatus) {
                    Text("生效").tag("active")
                    Text("全部").tag("all")
                    Text("归档").tag("archived")
                }.labelsHidden().frame(width: 84)
            }
            CCStateContent(
                phase: workspace.assetsPhase,
                loadingText: "正在读取素材资产…",
                retry: { Task { await workspace.loadAssets() } }
            ) { items in
                if items.isEmpty {
                    CCEmptyState(
                        symbol: "photo.on.rectangle.angled",
                        title: workspace.assetSearch.isEmpty ? "暂无素材" : "没有匹配的素材",
                        detail: activeProjects.isEmpty ? "先到“项目”页创建项目，再回到这里上传本地素材。" : "选择项目后点击“选择本地文件上传”，后端会真实探测并保存素材。"
                    )
                } else {
                    VStack(spacing: 8) {
                        ForEach(items) { asset in assetCard(asset) }
                    }
                }
            }
            Text("共 \(workspace.assetTotal) 个当前筛选结果 · 已加载 \(workspace.assets.count) · 每页 20 条 · Creator 仅见自己的项目/素材")
                .font(.system(size: 9)).foregroundStyle(CCPalette.faint)
            if workspace.assets.count < workspace.assetTotal {
                Button {
                    Task { await workspace.loadMoreAssets() }
                } label: { Label("加载更多素材", systemImage: "ellipsis.circle") }
                    .buttonStyle(CCSecondaryButtonStyle())
            }
        }
    }

    private func assetCard(_ asset: AssetDTO) -> some View {
        Button {
            Task { await workspace.selectAsset(asset) }
        } label: {
            HStack(alignment: .top, spacing: 10) {
                Image(systemName: kindSymbol(asset.kind))
                    .font(.system(size: 15, weight: .semibold))
                    .foregroundStyle(kindTint(asset.kind))
                    .frame(width: 36, height: 36)
                    .background(kindWash(asset.kind), in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                VStack(alignment: .leading, spacing: 4) {
                    Text(asset.name).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink).lineLimit(1)
                    Text("\(asset.originalFilename) · \(MediaFormat.bytes(asset.sizeBytes))")
                        .font(.system(size: 9)).foregroundStyle(CCPalette.muted).lineLimit(1)
                    HStack(spacing: 5) {
                        CCStatusBadge(text: asset.status == "active" ? "生效" : "已归档", tone: asset.status == "active" ? .green : .neutral)
                        CCStatusBadge(text: kindTitle(asset.kind), tone: .blue)
                        if asset.activeAuthorizationCount > 0 {
                            CCStatusBadge(text: "授权 \(asset.activeAuthorizationCount)", tone: .violet)
                        } else {
                            CCStatusBadge(text: "未授权", tone: .amber)
                        }
                    }
                    Text("项目 \(asset.projectId.prefix(8))… · SHA \(asset.sha256.prefix(8))…")
                        .font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.faint)
                }
                Spacer(minLength: 0)
            }
            .padding(11)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(workspace.selectedAsset?.id == asset.id ? CCPalette.accentWash : Color.white, in: RoundedRectangle(cornerRadius: 13, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 13)
                    .stroke(workspace.selectedAsset?.id == asset.id ? CCPalette.sky.opacity(0.5) : CCPalette.line, lineWidth: 1)
            )
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }

    @ViewBuilder
    private var assetDetail: some View {
        if let asset = workspace.selectedAsset {
            VStack(alignment: .leading, spacing: 14) {
                assetHeader(asset)
                versionsSection(asset)
                previewCard(asset)
                metadataCard(asset)
                authorizationSection(asset)
            }
        } else {
            CCEmptyState(
                symbol: "play.rectangle.on.rectangle",
                title: "选择一个素材查看原生预览与授权",
                detail: "支持图片（NSImage）、视频（AVKit）与音频（AVKit）原生预览；授权登记/撤销仅 Owner/Admin/Reviewer 可操作。"
            )
        }
    }

    private func canManage(_ asset: AssetDTO) -> Bool {
        let projectCreator = workspace.projects.first(where: { $0.id == asset.projectId })?.createdBy ?? ""
        return WorkspacePermissions.canManageAsset(
            role: profile.role, userId: profile.user.id, assetCreatedBy: asset.createdBy, projectCreatedBy: projectCreator
        )
    }

    private func versionsSection(_ asset: AssetDTO) -> some View {
        let manageable = canManage(asset)
        return CCCard(padding: 14) {
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 10) {
                    VStack(alignment: .leading, spacing: 3) {
                        Text("素材版本").font(.system(size: 13, weight: .bold)).foregroundStyle(CCPalette.ink)
                        Text("版本快照不可变；授权只对其绑定的确切版本生效。新版本初始未授权，切回仍有效旧版本会恢复该版授权判断。")
                            .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                    }
                    Spacer()
                    if manageable && asset.status == "active" {
                        Button {
                            importMode = .newVersion(asset)
                            showImporter = true
                        } label: { Label("上传新版本", systemImage: "plus.square.on.square") }
                            .buttonStyle(CCSecondaryButtonStyle())
                            .disabled(workspace.isUploading || workspace.isBusy)
                    }
                }
                if workspace.assetVersions.isEmpty {
                    HStack(spacing: 8) {
                        ProgressView().controlSize(.small)
                        Text("正在读取版本历史…").font(.system(size: 11)).foregroundStyle(CCPalette.muted)
                    }
                } else {
                    VStack(spacing: 7) {
                        ForEach(workspace.assetVersions) { version in versionRow(version, asset: asset, manageable: manageable) }
                    }
                    HStack {
                        Text("共 \(workspace.assetVersionTotal) 个不可变版本 · 已加载 \(workspace.assetVersions.count)")
                            .font(.system(size: 9)).foregroundStyle(CCPalette.faint)
                        Spacer()
                        if workspace.assetVersions.count < workspace.assetVersionTotal {
                            Button("加载更多版本") { Task { await workspace.loadMoreAssetVersions() } }
                                .buttonStyle(CCSecondaryButtonStyle())
                        }
                    }
                }
            }
        }
    }

    private func versionRow(_ version: AssetVersionDTO, asset: AssetDTO, manageable: Bool) -> some View {
        HStack(spacing: 9) {
            CCStatusBadge(text: "v\(version.versionNumber)", tone: version.isCurrent ? .blue : .neutral)
            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 6) {
                    Text(version.name).font(.system(size: 11, weight: .bold)).foregroundStyle(CCPalette.ink).lineLimit(1)
                    if version.isCurrent { CCStatusBadge(text: "当前版本", tone: .green) }
                    CCStatusBadge(
                        text: version.activeAuthorizationCount > 0 ? "本版授权 \(version.activeAuthorizationCount)" : "本版未授权",
                        tone: version.activeAuthorizationCount > 0 ? .violet : .amber
                    )
                }
                Text("\(version.originalFilename) · \(MediaFormat.bytes(version.sizeBytes)) · SHA \(version.sha256.prefix(10))… · \(version.createdAt)")
                    .font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.muted).lineLimit(1)
            }
            Spacer()
            if !version.isCurrent && manageable && asset.status == "active" {
                Button("设为当前") { Task { await workspace.activateAssetVersion(version) } }
                    .buttonStyle(CCSecondaryButtonStyle())
                    .disabled(workspace.isBusy || workspace.isUploading)
            }
        }
        .padding(9)
        .background(version.isCurrent ? CCPalette.accentWash.opacity(0.7) : CCPalette.surfaceSoft, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(CCPalette.line.opacity(0.85), lineWidth: 1))
    }

    private func assetHeader(_ asset: AssetDTO) -> some View {
        let manageable = canManage(asset)
        return CCCard {
            HStack(alignment: .top, spacing: 12) {
                VStack(alignment: .leading, spacing: 5) {
                    HStack(spacing: 7) {
                        Text(asset.name).font(.system(size: 19, weight: .bold)).foregroundStyle(CCPalette.ink)
                        CCStatusBadge(text: asset.status == "active" ? "生效" : "已归档", tone: asset.status == "active" ? .green : .neutral)
                        CCStatusBadge(text: kindTitle(asset.kind), tone: .blue)
                    }
                    Text("原文件 \(asset.originalFilename) · \(asset.mediaType) · \(MediaFormat.bytes(asset.sizeBytes))")
                        .font(.system(size: 11)).foregroundStyle(CCPalette.muted)
                    Text("素材 ID \(asset.id) · 项目 \(asset.projectId.prefix(8))… · 上传者 \(asset.createdBy.prefix(8))…")
                        .font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.faint)
                }
                Spacer()
                if asset.status == "active" && manageable {
                    HStack(spacing: 7) {
                        Button { renamingAsset = asset } label: { Label("重命名", systemImage: "pencil") }
                            .buttonStyle(CCSecondaryButtonStyle())
                        Button { pendingArchiveAsset = asset } label: { Label("归档", systemImage: "archivebox") }
                            .buttonStyle(CCSecondaryButtonStyle())
                    }
                } else if asset.status == "archived" && WorkspacePermissions.canRestore(profile.role) {
                    Button { Task { await workspace.restoreAsset(asset) } } label: { Label("恢复素材", systemImage: "arrow.uturn.backward") }
                        .buttonStyle(CCPrimaryButtonStyle())
                        .disabled(workspace.isBusy)
                }
            }
        }
    }

    private func previewCard(_ asset: AssetDTO) -> some View {
        CCCard(padding: 14) {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Text("原生预览").font(.system(size: 13, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Spacer()
                    Text("AVKit / NSImage · 不使用 WebView").font(.system(size: 9)).foregroundStyle(CCPalette.faint)
                }
                Group {
                    switch workspace.previewState {
                    case .idle, .loading:
                        CCLoadingState(text: "正在通过鉴权内容端点下载到本机临时文件…")
                    case .failed(let message):
                        CCErrorState(message: message, retry: { Task { await workspace.selectAsset(asset) } })
                    case .loaded(let url):
                        NativeAssetPreview(asset: asset, url: url)
                    case .streaming(let media):
                        NativeAssetPreview(asset: asset, media: media)
                    }
                }
            }
        }
    }

    private func metadataCard(_ asset: AssetDTO) -> some View {
        CCCard(padding: 14) {
            VStack(alignment: .leading, spacing: 11) {
                HStack {
                    Text("媒体元数据与对象证据").font(.system(size: 13, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Spacer()
                    Text("FFprobe 真实探测").font(.system(size: 9)).foregroundStyle(CCPalette.faint)
                }
                HStack(alignment: .top, spacing: 12) {
                    metaBox("SHA-256", String(asset.sha256.prefix(24)) + "…", "number")
                    metaBox("尺寸", dimensions(asset), "rectangle.dashed")
                    metaBox("时长", duration(asset), "clock")
                    metaBox("编码", codec(asset), "waveform")
                }
                HStack(alignment: .top, spacing: 12) {
                    metaBox("对象 Key", asset.objectKey, "shippingbox")
                    metaBox("上传时间", asset.createdAt, "calendar")
                }
            }
        }
    }

    private func metaBox(_ title: String, _ value: String, _ symbol: String) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 5) {
                Image(systemName: symbol).font(.system(size: 9, weight: .semibold)).foregroundStyle(CCPalette.accent)
                Text(title).font(.system(size: 9, weight: .semibold)).foregroundStyle(CCPalette.faint)
            }
            Text(value).font(.system(size: 10, weight: .medium, design: .monospaced)).foregroundStyle(CCPalette.ink)
                .lineLimit(2).textSelection(.enabled)
        }
        .padding(9)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(CCPalette.surfaceSoft, in: RoundedRectangle(cornerRadius: 9, style: .continuous))
    }

    private func authorizationSection(_ asset: AssetDTO) -> some View {
        CCCard(padding: 15) {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    VStack(alignment: .leading, spacing: 3) {
                        Text("授权与同意 · 当前版本 v\(asset.currentVersionNumber ?? 1)").font(.system(size: 13, weight: .bold)).foregroundStyle(CPaletteInk)
                        Text("仅显示绑定该确切版本的授权；状态由服务端按生效/到期/撤销时间计算，授予与撤销写入只追加事件。")
                            .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                    }
                    Spacer()
                    if canManageRights && asset.status == "active" {
                        Button { showGrantSheet = true } label: { Label("登记授权", systemImage: "plus") }
                            .buttonStyle(CCPrimaryButtonStyle())
                            .disabled(workspace.isBusy)
                    } else if !canManageRights {
                        CCStatusBadge(text: "当前角色只读", tone: .neutral)
                    }
                }
                if workspace.authorizations.isEmpty {
                    Text("当前版本 v\(asset.currentVersionNumber ?? 1) 尚未登记任何授权。生产/发布前将因缺少有效授权被阻断。")
                        .font(.system(size: 11)).foregroundStyle(CCPalette.amber)
                        .padding(12).frame(maxWidth: .infinity, alignment: .leading)
                        .background(CCPalette.amberWash, in: RoundedRectangle(cornerRadius: 11))
                } else {
                    VStack(spacing: 9) {
                        ForEach(workspace.authorizations) { grant in authorizationRow(grant) }
                    }
                }
            }
        }
    }

    private func authorizationRow(_ grant: AuthorizationGrantDTO) -> some View {
        let tone: CCStatusTone = grant.status == "active" ? .green : (grant.status == "pending" ? .amber : (grant.status == "revoked" ? .red : .neutral))
        return VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .top, spacing: 9) {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 7) {
                        Text(grant.subjectName).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                        CCStatusBadge(text: "v\(grant.versionNumber ?? 1)", tone: .blue)
                        CCStatusBadge(text: AuthorizationLabels.subjectType(grant.subjectType), tone: .violet)
                        CCStatusBadge(text: AuthorizationLabels.status(grant.status), tone: tone)
                    }
                    Text("生效 \(grant.validFrom)\(grant.validUntil.map { " · 到期 \($0)" } ?? " · 长期有效")")
                        .font(.system(size: 9, design: .monospaced)).foregroundStyle(CPaletteMuted)
                }
                Spacer()
                if canManageRights && grant.recordStatus == "active" {
                    Button { pendingRevokeGrant = grant } label: { Text("撤销") }
                        .buttonStyle(CCSecondaryButtonStyle())
                        .disabled(workspace.isBusy)
                }
            }
            HStack(spacing: 6) {
                ForEach(grant.scopes, id: \.self) { scope in
                    Text(AuthorizationLabels.scope(scope))
                        .font(.system(size: 9, weight: .semibold)).foregroundStyle(CCPalette.accent)
                        .padding(.horizontal, 8).padding(.vertical, 4)
                        .background(CCPalette.accentWash, in: Capsule())
                }
            }
            Text("证据：\(grant.evidenceRef)").font(.system(size: 10, weight: .medium)).foregroundStyle(CCPalette.ink).textSelection(.enabled)
            if !grant.notes.isEmpty {
                Text(grant.notes).font(.system(size: 10)).foregroundStyle(CCPalette.muted).fixedSize(horizontal: false, vertical: true)
            }
            if let revokedAt = grant.revokedAt {
                Text("撤销时间 \(revokedAt)\(grant.revokeReason.map { " · 原因：\($0)" } ?? "")")
                    .font(.system(size: 9)).foregroundStyle(CCPalette.red)
            }
        }
        .padding(12)
        .background(CCPalette.surfaceSoft, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(CCPalette.line.opacity(0.85), lineWidth: 1))
    }

    private func kindTitle(_ kind: String) -> String {
        switch kind { case "video": "视频"; case "audio": "音频"; case "image": "图片"; default: kind }
    }
    private func kindSymbol(_ kind: String) -> String {
        switch kind { case "video": "film.fill"; case "audio": "waveform"; case "image": "photo.fill"; default: "doc.fill" }
    }
    private func kindTint(_ kind: String) -> Color {
        switch kind { case "video": CCPalette.accent; case "audio": CCPalette.violet; case "image": CCPalette.green; default: CCPalette.muted }
    }
    private func kindWash(_ kind: String) -> Color {
        switch kind { case "video": CCPalette.accentWash; case "audio": CCPalette.violetWash; case "image": CCPalette.greenWash; default: CCPalette.canvas }
    }
    private func metaNumber(_ asset: AssetDTO, _ key: String) -> Double? {
        if case .number(let value)? = asset.mediaMetadata[key] { return value }
        return nil
    }
    private func metaString(_ asset: AssetDTO, _ key: String) -> String {
        if case .string(let value)? = asset.mediaMetadata[key] { return value }
        return "—"
    }
    private func dimensions(_ asset: AssetDTO) -> String {
        if let width = metaNumber(asset, "width"), let height = metaNumber(asset, "height") {
            return "\(Int(width)) × \(Int(height))"
        }
        return "—"
    }
    private func duration(_ asset: AssetDTO) -> String {
        metaNumber(asset, "duration_seconds").map { String(format: "%.2f s", $0) } ?? "— (静态图)"
    }
    private func codec(_ asset: AssetDTO) -> String {
        let value = metaString(asset, "codec_name")
        if let rate = metaNumber(asset, "sample_rate") { return "\(value) · \(Int(rate)) Hz" }
        return value
    }
}

private let CPaletteInk = CCPalette.ink
private let CPaletteMuted = CCPalette.muted

private enum NativePreviewSource: Equatable {
    case file(URL)
    case stream(AuthenticatedMedia)

    var imageURL: URL? {
        if case .file(let url) = self { return url }
        return nil
    }
}

private struct NativeAssetPreview: View {
    let asset: AssetDTO
    let source: NativePreviewSource
    @State private var player: AVPlayer?

    init(asset: AssetDTO, url: URL) {
        self.asset = asset
        self.source = .file(url)
    }

    init(asset: AssetDTO, media: AuthenticatedMedia) {
        self.asset = asset
        self.source = .stream(media)
    }

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Color(hex: 0x071426))
            if asset.kind == "image" {
                if let url = source.imageURL, let image = NSImage(contentsOf: url) {
                    Image(nsImage: image).resizable().scaledToFit().padding(10)
                } else {
                    Text("图片无法解码").font(.system(size: 11)).foregroundStyle(.white.opacity(0.7))
                }
            } else {
                NativePlayerView(player: player)
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                if case .stream = source {
                    Text("HTTP Range 206 流式读取 · 不整文件下载")
                        .font(.system(size: 9, weight: .semibold)).foregroundStyle(.white.opacity(0.9))
                        .padding(.horizontal, 9).padding(.vertical, 5)
                        .background(Color.black.opacity(0.5), in: Capsule())
                        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                        .padding(12)
                        .allowsHitTesting(false)
                }
                if asset.kind == "audio" {
                    HStack(spacing: 8) {
                        Image(systemName: "waveform").foregroundStyle(CCPalette.sky)
                        Text("音频原生预览 · \(asset.originalFilename) · \(asset.mediaType)")
                            .font(.system(size: 11, weight: .semibold)).foregroundStyle(.white)
                    }
                    .padding(.horizontal, 12).padding(.vertical, 8)
                    .background(Color.black.opacity(0.55), in: Capsule())
                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottom)
                    .padding(.bottom, 52)
                    .allowsHitTesting(false)
                }
            }
        }
        .frame(height: 245)
        .onAppear { preparePlayer() }
        .onChange(of: source) { _, _ in preparePlayer() }
        .onDisappear { player?.pause() }
    }

    private func preparePlayer() {
        guard asset.kind != "image" else { return }
        switch source {
        case .file(let url):
            player = AVPlayer(url: url)
        case .stream(let media):
            let urlAsset = AVURLAsset(
                url: media.url,
                options: ["AVURLAssetHTTPHeaderFieldsKey": media.headers]
            )
            player = AVPlayer(playerItem: AVPlayerItem(asset: urlAsset))
        }
        player?.play()
    }
}

/// AppKit AVPlayerView avoids the macOS 14 AVKit_SwiftUI metadata crash seen in the CLT runtime.
private struct NativePlayerView: NSViewRepresentable {
    let player: AVPlayer?

    func makeNSView(context: Context) -> AVPlayerView {
        let view = AVPlayerView()
        view.player = player
        view.controlsStyle = .inline
        view.showsFullScreenToggleButton = true
        return view
    }

    func updateNSView(_ nsView: AVPlayerView, context: Context) {
        if nsView.player !== player { nsView.player = player }
    }
}

private struct AssetRenameSheet: View {
    let asset: AssetDTO
    @EnvironmentObject private var workspace: WorkspaceViewModel
    @Environment(\.dismiss) private var dismiss
    @State private var name: String
    @State private var errorMessage: String?
    @State private var isSaving = false

    init(asset: AssetDTO) {
        self.asset = asset
        _name = State(initialValue: asset.name)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 15) {
            VStack(alignment: .leading, spacing: 4) {
                Text("重命名素材").font(.system(size: 18, weight: .bold)).foregroundStyle(CCPalette.ink)
                Text("原文件 \(asset.originalFilename) · 只改显示名称，不变更对象、哈希或授权历史")
                    .font(.system(size: 11)).foregroundStyle(CCPalette.muted)
            }
            TextField("素材名称", text: $name).textFieldStyle(.roundedBorder)
            if let errorMessage { CCMessageBanner(text: errorMessage, tone: .red) }
            HStack {
                Spacer()
                Button("取消") { dismiss() }.buttonStyle(CCSecondaryButtonStyle())
                Button {
                    let clean = name.trimmingCharacters(in: .whitespacesAndNewlines)
                    guard !clean.isEmpty else { errorMessage = "素材名称不能为空"; return }
                    isSaving = true
                    Task {
                        let ok = await workspace.updateAssetName(asset, name: clean)
                        isSaving = false
                        if ok { dismiss() } else { errorMessage = workspace.actionMessage ?? "重命名失败" }
                    }
                } label: {
                    HStack(spacing: 6) {
                        if isSaving { ProgressView().controlSize(.mini).tint(.white) }
                        Text(isSaving ? "保存中…" : "保存名称")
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

private struct GrantFormSheet: View {
    let assetName: String
    @EnvironmentObject private var workspace: WorkspaceViewModel
    @Environment(\.dismiss) private var dismiss
    @State private var subjectType = "person"
    @State private var subjectName = ""
    @State private var scopes: Set<String> = ["internal_review", "edit"]
    @State private var validFrom = Date()
    @State private var hasExpiry = true
    @State private var validUntil = Date().addingTimeInterval(30 * 86400)
    @State private var evidenceRef = ""
    @State private var notes = ""
    @State private var errorMessage: String?
    @State private var isSaving = false

    private let allScopes = ["internal_review", "commercial_use", "edit", "publish"]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 15) {
                VStack(alignment: .leading, spacing: 4) {
                    Text("登记素材授权").font(.system(size: 19, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("素材：\(assetName) · 授权生效/到期状态由服务端实时计算")
                        .font(.system(size: 11)).foregroundStyle(CCPalette.muted)
                }
                HStack(spacing: 12) {
                    VStack(alignment: .leading, spacing: 5) {
                        Text("主体类型").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
                        Picker("主体类型", selection: $subjectType) {
                            Text("人物 / 肖像").tag("person")
                            Text("音色 / 配音").tag("voice")
                            Text("素材版权").tag("asset")
                            Text("其他").tag("other")
                        }.labelsHidden().frame(width: 160)
                    }
                    VStack(alignment: .leading, spacing: 5) {
                        Text("主体名称").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
                        TextField("姓名、音色或版权方", text: $subjectName).textFieldStyle(.roundedBorder)
                    }
                }
                VStack(alignment: .leading, spacing: 7) {
                    Text("授权用途范围").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
                    HStack(spacing: 8) {
                        ForEach(allScopes, id: \.self) { scope in
                            Toggle(isOn: Binding(
                                get: { scopes.contains(scope) },
                                set: { enabled in if enabled { scopes.insert(scope) } else { scopes.remove(scope) } }
                            )) {
                                Text(AuthorizationLabels.scope(scope)).font(.system(size: 11, weight: .medium))
                            }
                            .toggleStyle(.checkbox)
                        }
                    }
                }
                HStack(spacing: 14) {
                    VStack(alignment: .leading, spacing: 5) {
                        Text("生效时间").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
                        DatePicker("", selection: $validFrom, displayedComponents: [.date, .hourAndMinute]).labelsHidden()
                    }
                    VStack(alignment: .leading, spacing: 5) {
                        Toggle("设置到期时间", isOn: $hasExpiry).font(.system(size: 11, weight: .semibold))
                        if hasExpiry {
                            DatePicker("", selection: $validUntil, displayedComponents: [.date, .hourAndMinute]).labelsHidden()
                        }
                    }
                }
                VStack(alignment: .leading, spacing: 5) {
                    Text("证据引用（必填）").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
                    TextField("例如 vault://consent/2026-model-a.pdf 或合同编号", text: $evidenceRef)
                        .textFieldStyle(.roundedBorder)
                }
                VStack(alignment: .leading, spacing: 5) {
                    Text("授权备注").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
                    TextField("使用范围、地区、平台或限制条件", text: $notes).textFieldStyle(.roundedBorder)
                }
                if let errorMessage { CCMessageBanner(text: errorMessage, tone: .red) }
                HStack {
                    Spacer()
                    Button("取消") { dismiss() }.buttonStyle(CCSecondaryButtonStyle())
                    Button {
                        guard !subjectName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                            errorMessage = "主体名称不能为空"; return
                        }
                        guard !scopes.isEmpty else { errorMessage = "至少选择一个授权用途"; return }
                        guard !evidenceRef.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                            errorMessage = "证据引用为必填项"; return
                        }
                        if hasExpiry && validUntil <= validFrom {
                            errorMessage = "到期时间必须晚于生效时间"; return
                        }
                        isSaving = true
                        Task {
                            let ok = await workspace.createAuthorization(
                                subjectType: subjectType, subjectName: subjectName, scopes: scopes,
                                validFrom: validFrom, validUntil: hasExpiry ? validUntil : nil,
                                evidenceRef: evidenceRef, notes: notes
                            )
                            isSaving = false
                            if ok { dismiss() } else { errorMessage = workspace.actionMessage ?? "登记授权失败" }
                        }
                    } label: {
                        HStack(spacing: 6) {
                            if isSaving { ProgressView().controlSize(.mini).tint(.white) }
                            Text(isSaving ? "登记中…" : "登记授权并写入事件")
                        }
                    }
                    .buttonStyle(CCPrimaryButtonStyle())
                    .disabled(isSaving)
                }
            }
            .padding(24)
        }
        .frame(width: 590, height: 610)
        .background(CCPalette.canvas)
        .preferredColorScheme(.light)
    }
}
