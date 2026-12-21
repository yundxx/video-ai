import SwiftUI
import YunjianCore

struct SettingsView: View {
    @ObservedObject var session: SessionViewModel
    let profile: MeDTO
    @EnvironmentObject private var budgets: BudgetViewModel
    @EnvironmentObject private var workspace: WorkspaceViewModel
    @AppStorage("api.baseURL") private var baseURL = APIConfiguration.defaultBaseURL
    @AppStorage("api.prefix") private var apiPrefix = APIConfiguration.defaultAPIPrefix

    @State private var limitValue = 1000
    @State private var limitSavedMessage: String?
    @State private var inviteEmail = ""
    @State private var inviteRole = "creator"
    @State private var issuedToken: String?
    @State private var inviteMessage: String?
    @State private var isInviting = false
    @State private var healthMessage = "尚未测试连接"
    @State private var isTesting = false
    @State private var connectionSaved = false
    @State private var pendingRemoveMember: MemberDTO?

    private var isAdmin: Bool { profile.role == "owner" || profile.role == "admin" }

    var body: some View {
        CCPageStack {
            CCPageTitle(title: "设置", subtitle: "账号、当前租户、默认预算上限、邀请成员与本地后端连接。")
            CCBudgetStrip(aggregate: budgets.aggregate)

            accountCard
            if WorkspacePermissions.canManageMembers(profile.role) { membersCard }
            budgetLimitCard
            if isAdmin { invitationCard }
            connectionCard

            CCCard {
                HStack(spacing: 13) {
                    Image(systemName: "rectangle.portrait.and.arrow.right")
                        .font(.system(size: 15, weight: .semibold)).foregroundStyle(CCPalette.red)
                        .frame(width: 36, height: 36).background(CCPalette.redWash, in: RoundedRectangle(cornerRadius: 10))
                    VStack(alignment: .leading, spacing: 3) {
                        Text("退出当前会话").font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                        Text("撤销服务端 refresh token，并清除本机 Keychain 会话。")
                            .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                    }
                    Spacer()
                    Button("退出登录") { Task { await session.logout() } }
                        .buttonStyle(CCSecondaryButtonStyle())
                        .disabled(session.isBusy)
                }
            }
        }
        .onAppear { limitValue = profile.tenant.defaultVideoLimitFen }
        .onChange(of: profile.tenant.defaultVideoLimitFen) { _, newValue in limitValue = newValue }
        .confirmationDialog(
            "移除成员？", isPresented: Binding(
                get: { pendingRemoveMember != nil },
                set: { if !$0 { pendingRemoveMember = nil } }
            ), presenting: pendingRemoveMember
        ) { member in
            Button("移除成员", role: .destructive) {
                pendingRemoveMember = nil
                Task { await workspace.disableMember(member) }
            }
            Button("取消", role: .cancel) { pendingRemoveMember = nil }
        } message: { member in
            Text("将禁用 \(member.displayName)（\(member.email)）的成员关系并撤销其刷新令牌；历史项目和素材归属保留。")
        }
    }

    private var accountCard: some View {
        CCCard {
            VStack(alignment: .leading, spacing: 13) {
                HStack {
                    Text("当前账号与租户").font(.system(size: 14, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Spacer()
                    CCStatusBadge(text: "Keychain 会话", tone: .green)
                }
                HStack(spacing: 12) {
                    settingLine("显示名称", profile.user.displayName, symbol: "person.fill")
                    settingLine("邮箱", profile.user.email, symbol: "envelope.fill")
                    settingLine("当前租户", profile.tenant.name, symbol: "building.2.fill")
                    settingLine("角色", RoleTitle.display(profile.role), symbol: "person.badge.key.fill")
                }
                Text("租户 ID \(profile.tenant.id) · 租户默认单视频上限 \(MoneyFormat.yuan(profile.tenant.defaultVideoLimitFen))")
                    .font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.faint)
            }
        }
    }

    private func settingLine(_ title: String, _ value: String, symbol: String) -> some View {
        HStack(spacing: 9) {
            Image(systemName: symbol).font(.system(size: 12, weight: .semibold)).foregroundStyle(CCPalette.accent)
                .frame(width: 30, height: 30).background(CCPalette.accentWash, in: RoundedRectangle(cornerRadius: 9))
            VStack(alignment: .leading, spacing: 3) {
                Text(title).font(.system(size: 9)).foregroundStyle(CCPalette.faint)
                Text(value).font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.ink).lineLimit(1)
            }
            Spacer(minLength: 0)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var membersCard: some View {
        CCCard {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    VStack(alignment: .leading, spacing: 3) {
                        Text("租户成员管理").font(.system(size: 14, weight: .bold)).foregroundStyle(CCPalette.ink)
                        Text("Owner 可授予/撤销 Owner；Admin 可管理非 Owner 成员；不能修改或移除自己，至少保留一名 active Owner。")
                            .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                    }
                    Spacer()
                    Button {
                        Task { await workspace.loadMembers(role: profile.role) }
                    } label: { Label("刷新成员", systemImage: "arrow.clockwise") }
                        .buttonStyle(CCSecondaryButtonStyle())
                }
                if let membersError = workspace.membersError {
                    CCMessageBanner(text: membersError, tone: .red)
                } else if workspace.members.isEmpty {
                    HStack(spacing: 8) {
                        ProgressView().controlSize(.small)
                        Text("正在读取租户成员…").font(.system(size: 11)).foregroundStyle(CCPalette.muted)
                    }
                } else {
                    VStack(spacing: 8) {
                        ForEach(workspace.members) { member in memberRow(member) }
                    }
                }
                if let message = workspace.actionMessage, message.contains("成员") || message.contains("角色") {
                    CCMessageBanner(text: message, tone: message.contains("已") ? .green : .red)
                }
            }
        }
    }

    private func memberRow(_ member: MemberDTO) -> some View {
        let isMe = member.userId == profile.user.id
        let canTouchRole = !isMe && member.status == "active" && (profile.role == "owner" || member.role != "owner")
        return HStack(spacing: 11) {
            ZStack {
                Circle().fill(LinearGradient(colors: [CCPalette.sky.opacity(0.3), CCPalette.accent.opacity(0.18)], startPoint: .top, endPoint: .bottom))
                Text(String(member.displayName.prefix(1))).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.accent)
            }.frame(width: 34, height: 34)
            VStack(alignment: .leading, spacing: 3) {
                HStack(spacing: 6) {
                    Text(member.displayName).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                    if isMe { CCStatusBadge(text: "我", tone: .blue) }
                    CCStatusBadge(text: member.status == "active" ? "有效" : "已移除", tone: member.status == "active" ? .green : .neutral)
                }
                Text("\(member.email) · 成员 \(member.membershipId.prefix(8))…").font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.muted)
            }
            Spacer()
            CCStatusBadge(text: RoleTitle.display(member.role), tone: member.role == "owner" ? .violet : .blue)
            if canTouchRole {
                Menu("修改角色") {
                    ForEach(profile.role == "owner" ? ["owner", "admin", "reviewer", "creator", "operator"] : ["admin", "reviewer", "creator", "operator"], id: \.self) { role in
                        Button(RoleTitle.display(role)) {
                            Task { await workspace.updateMemberRole(member, role: role) }
                        }
                    }
                }
                .menuStyle(.borderlessButton)
                .fixedSize()
                .disabled(workspace.isBusy)
                Button("移除") { pendingRemoveMember = member }
                    .buttonStyle(CCSecondaryButtonStyle())
                    .disabled(workspace.isBusy)
            }
        }
        .padding(11)
        .background(CCPalette.surfaceSoft, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(CCPalette.line.opacity(0.85), lineWidth: 1))
    }

    private var budgetLimitCard: some View {
        CCCard {
            VStack(alignment: .leading, spacing: 13) {
                HStack {
                    VStack(alignment: .leading, spacing: 3) {
                        Text("租户默认单视频上限").font(.system(size: 14, weight: .bold)).foregroundStyle(CCPalette.ink)
                        Text("只能调低，不能高于全局硬上限 ¥10.00；修改只影响之后新建的预算账户。")
                            .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                    }
                    Spacer()
                    Text(MoneyFormat.yuan(limitValue)).font(.system(size: 21, weight: .bold, design: .rounded)).foregroundStyle(CCPalette.accent)
                }
                HStack(spacing: 13) {
                    Text("¥0").font(.system(size: 10)).foregroundStyle(CCPalette.faint)
                    Slider(value: Binding(get: { Double(limitValue) }, set: { limitValue = Int($0) }), in: 0...1000, step: 50)
                        .tint(CCPalette.accent)
                        .disabled(!isAdmin || session.isBusy)
                    Text("¥10.00").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.ink)
                    Button("保存默认上限") {
                        Task {
                            let saved = await session.updateDefaultVideoLimit(limitValue)
                            limitSavedMessage = saved ? "已保存；仅新预算账户使用新默认上限。" : session.errorMessage
                        }
                    }
                    .buttonStyle(CCPrimaryButtonStyle())
                    .disabled(!isAdmin || session.isBusy || limitValue == profile.tenant.defaultVideoLimitFen)
                }
                if !isAdmin {
                    CCMessageBanner(text: "当前角色 \(RoleTitle.display(profile.role)) 只读；仅 Owner/Admin 可调整租户默认上限。", tone: .neutral)
                }
                if let message = limitSavedMessage ?? session.infoMessage {
                    CCMessageBanner(text: message, tone: message.contains("已保存") || message.contains("已更新") ? .green : .red)
                }
                Text("不存在提高单视频上限到 ¥10.01 以上的 API；预算表 CHECK 约束与领域层同时拒绝 limit_fen > 1000。")
                    .font(.system(size: 9)).foregroundStyle(CCPalette.faint)
            }
        }
    }

    private var invitationCard: some View {
        CCCard {
            VStack(alignment: .leading, spacing: 12) {
                VStack(alignment: .leading, spacing: 3) {
                    Text("邀请成员").font(.system(size: 14, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("令牌只在创建响应显示一次；后端仅保存哈希。Owner 角色不能通过邀请创建。")
                        .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                }
                HStack(spacing: 10) {
                    TextField("成员邮箱", text: $inviteEmail)
                        .textFieldStyle(.roundedBorder).font(.system(size: 12))
                        .disabled(isInviting)
                    Picker("角色", selection: $inviteRole) {
                        Text("管理员").tag("admin")
                        Text("审核员").tag("reviewer")
                        Text("创作者").tag("creator")
                        Text("运营").tag("operator")
                    }
                    .labelsHidden().frame(width: 112)
                    Button {
                        createInvitation()
                    } label: {
                        HStack(spacing: 6) {
                            if isInviting { ProgressView().controlSize(.mini).tint(.white) }
                            Text(isInviting ? "生成中…" : "生成邀请令牌")
                        }
                    }
                    .buttonStyle(CCPrimaryButtonStyle())
                    .disabled(isInviting || inviteEmail.trimmingCharacters(in: .whitespaces).isEmpty)
                }
                if let inviteMessage { CCMessageBanner(text: inviteMessage, tone: issuedToken == nil ? .red : .green) }
                if let issuedToken {
                    VStack(alignment: .leading, spacing: 5) {
                        Text("一次性邀请令牌（请通过可信渠道交给被邀请人）").font(.system(size: 9, weight: .semibold)).foregroundStyle(CCPalette.muted)
                        Text(issuedToken)
                            .font(.system(size: 10, design: .monospaced))
                            .foregroundStyle(CCPalette.ink)
                            .textSelection(.enabled)
                            .padding(10)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(CCPalette.canvas, in: RoundedRectangle(cornerRadius: 9))
                    }
                }
            }
        }
    }

    private var connectionCard: some View {
        CCCard {
            VStack(alignment: .leading, spacing: 13) {
                VStack(alignment: .leading, spacing: 3) {
                    Text("后端连接").font(.system(size: 14, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("服务地址保存在本机偏好；保存后重启 App 生效。会话令牌存 Keychain。")
                        .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                }
                HStack(spacing: 11) {
                    VStack(alignment: .leading, spacing: 5) {
                        Text("服务地址").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
                        TextField("http://127.0.0.1:8000", text: $baseURL)
                            .textFieldStyle(.roundedBorder).font(.system(size: 11, design: .monospaced))
                    }
                    VStack(alignment: .leading, spacing: 5) {
                        Text("API 前缀").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
                        TextField("/api/v1", text: $apiPrefix)
                            .textFieldStyle(.roundedBorder).font(.system(size: 11, design: .monospaced))
                            .frame(width: 140)
                    }
                }
                HStack(spacing: 9) {
                    Button {
                        connectionSaved = true
                    } label: {
                        Label(connectionSaved ? "已保存到本机" : "保存连接配置", systemImage: connectionSaved ? "checkmark" : "square.and.arrow.down")
                    }
                    .buttonStyle(CCPrimaryButtonStyle())
                    Button {
                        testConnection()
                    } label: {
                        HStack(spacing: 6) {
                            if isTesting { ProgressView().controlSize(.mini).tint(CCPalette.accent) }
                            Text(isTesting ? "正在测试 /health…" : "测试 /health")
                        }
                    }
                    .buttonStyle(CCSecondaryButtonStyle())
                    .disabled(isTesting)
                    Text(healthMessage).font(.system(size: 10, weight: .medium))
                        .foregroundStyle(healthMessage.hasPrefix("在线") ? CCPalette.green : CCPalette.muted)
                }
                if connectionSaved {
                    Text("已保存。当前运行中的连接不会热切换，重启 App 后使用新地址。")
                        .font(.system(size: 9)).foregroundStyle(CCPalette.faint)
                }
            }
        }
    }

    private func createInvitation() {
        guard !isInviting else { return }
        isInviting = true
        issuedToken = nil
        inviteMessage = nil
        let email = inviteEmail.trimmingCharacters(in: .whitespacesAndNewlines)
        let role = inviteRole
        Task {
            defer { isInviting = false }
            do {
                let invitation = try await session.services.auth.createInvitation(email: email, role: role)
                issuedToken = invitation.token
                inviteMessage = "已创建邀请：\(invitation.email) · \(RoleTitle.display(invitation.role))"
                inviteEmail = ""
            } catch {
                inviteMessage = error.localizedDescription
            }
        }
    }

    private func testConnection() {
        guard let url = URL(string: baseURL), url.scheme != nil, url.host != nil else {
            healthMessage = "地址格式无效"
            return
        }
        isTesting = true
        healthMessage = "正在请求 /health…"
        let configuration = APIConfiguration(baseURL: url, apiPrefix: apiPrefix)
        let temporary = APIClient(
            configuration: configuration,
            tokenStore: SessionTokenStore(store: InMemoryCredentialStore())
        )
        Task {
            defer { isTesting = false }
            do {
                let health: HealthDTO = try await temporary.send(
                    path: "health", authenticated: false, apiScoped: false
                )
                healthMessage = "在线 · \(health.service) · 数据库 \(health.database)"
            } catch {
                healthMessage = "连接失败：\(error.localizedDescription)"
            }
        }
    }
}
