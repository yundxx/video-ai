import SwiftUI
import YunjianCore

private enum AuthMode: String, CaseIterable, Identifiable {
    case login
    case register
    case invitation

    var id: String { rawValue }
    var title: String {
        switch self {
        case .login: "登录"
        case .register: "注册"
        case .invitation: "接受邀请"
        }
    }
}

struct AuthLandingView: View {
    @ObservedObject var session: SessionViewModel
    @State private var mode: AuthMode = .login
    @State private var email = ""
    @State private var password = ""
    @State private var displayName = ""
    @State private var tenantName = ""
    @State private var invitationToken = ""

    var body: some View {
        HStack(spacing: 0) {
            brandPanel
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            ScrollView {
                VStack(alignment: .leading, spacing: 22) {
                    VStack(alignment: .leading, spacing: 7) {
                        Text("进入云剪工作台").font(.system(size: 28, weight: .bold)).foregroundStyle(CCPalette.ink)
                        Text("原生 macOS 客户端 · 多租户安全会话 · 单视频预算硬门禁")
                            .font(.system(size: 12)).foregroundStyle(CCPalette.muted)
                    }
                    modePicker
                    formFields
                    if let error = session.errorMessage {
                        CCMessageBanner(text: error, tone: .red)
                    }
                    primaryAction
                    if mode == .invitation {
                        Text("邀请令牌只用于本次兑换，不写入本地存储；需要先使用被邀请邮箱对应的账号登录。")
                            .font(.system(size: 10)).foregroundStyle(CCPalette.faint)
                    }
                    HStack(spacing: 7) {
                        Image(systemName: "key.horizontal.fill").foregroundStyle(CCPalette.green)
                        Text("登录后仅将短期访问令牌与轮换刷新令牌存入 macOS Keychain。")
                            .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                    }
                }
                .padding(.horizontal, 45)
                .padding(.vertical, 46)
                .frame(maxWidth: 570, alignment: .leading)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Color.white)
        }
        .background(Color.white)
    }

    private var brandPanel: some View {
        ZStack(alignment: .topLeading) {
            LinearGradient(
                colors: [Color(hex: 0xEAF6FF), Color(hex: 0xF7FBFF), Color(hex: 0xE3F2FF)],
                startPoint: .topLeading, endPoint: .bottomTrailing
            )
            Circle().fill(Color.white.opacity(0.55)).frame(width: 430).blur(radius: 2).offset(x: 290, y: -140)
            Circle().fill(CCPalette.sky.opacity(0.13)).frame(width: 330).offset(x: -110, y: 520)
            VStack(alignment: .leading, spacing: 0) {
                HStack(spacing: 12) {
                    BrandMark(size: 46)
                    VStack(alignment: .leading, spacing: 3) {
                        Text("云剪 AI").font(.system(size: 20, weight: .bold)).foregroundStyle(CCPalette.ink)
                        Text("CLOUDCUT STUDIO").font(.system(size: 9, weight: .bold, design: .rounded)).tracking(1.4).foregroundStyle(CCPalette.muted)
                    }
                }
                Spacer(minLength: 35)
                Text("把灵感，剪成\n可交付的作品。")
                    .font(.system(size: 40, weight: .heavy, design: .rounded))
                    .foregroundStyle(CCPalette.ink)
                    .lineSpacing(5)
                Text("云端编排创作流程，原生 Mac 承担本地执行。每一笔外部付费，都先由预算网关说“可以”。")
                    .font(.system(size: 13)).foregroundStyle(CCPalette.muted)
                    .lineSpacing(4)
                    .frame(maxWidth: 420, alignment: .leading)
                    .padding(.top, 16)
                VStack(spacing: 12) {
                    brandPoint("lock.shield.fill", "¥10.00 硬上限", "调用前原子预留，未知费率禁用，重试不重置预算")
                    brandPoint("person.2.fill", "真实多租户", "Owner / Admin / Reviewer / Creator / Operator + PostgreSQL RLS")
                    brandPoint("desktopcomputer", "原生工作区与素材", "项目、视频预算、本地素材、原生预览与授权治理均已接入真实后端")
                }
                .padding(.top, 32)
                Spacer(minLength: 30)
                Text("M1 · 工作区 / 素材 / 授权已接入真实后端").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.accent)
            }
            .padding(42)
        }
        .clipped()
    }

    private func brandPoint(_ symbol: String, _ title: String, _ detail: String) -> some View {
        HStack(alignment: .top, spacing: 11) {
            Image(systemName: symbol)
                .font(.system(size: 13, weight: .semibold))
                .foregroundStyle(CCPalette.accent)
                .frame(width: 32, height: 32)
                .background(Color.white.opacity(0.8), in: RoundedRectangle(cornerRadius: 9, style: .continuous))
            VStack(alignment: .leading, spacing: 3) {
                Text(title).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                Text(detail).font(.system(size: 10)).foregroundStyle(CCPalette.muted).fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private var modePicker: some View {
        HStack(spacing: 5) {
            ForEach(AuthMode.allCases) { item in
                Button {
                    mode = item
                    session.errorMessage = nil
                } label: {
                    Text(item.title)
                        .font(.system(size: 12, weight: .semibold))
                        .foregroundStyle(mode == item ? CCPalette.accent : CCPalette.muted)
                        .frame(maxWidth: .infinity)
                        .frame(height: 34)
                        .background(mode == item ? Color.white : Color.clear, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                        .shadow(color: mode == item ? Color.black.opacity(0.05) : .clear, radius: 5, y: 2)
                }
                .buttonStyle(.plain)
                .disabled(session.isBusy)
            }
        }
        .padding(4)
        .background(CCPalette.canvas, in: RoundedRectangle(cornerRadius: 11, style: .continuous))
    }

    @ViewBuilder
    private var formFields: some View {
        VStack(alignment: .leading, spacing: 13) {
            if mode == .invitation {
                authField("邀请令牌", placeholder: "粘贴管理员发送的邀请令牌") {
                    TextField("", text: $invitationToken).textFieldStyle(.roundedBorder)
                }
            }
            authField("邮箱", placeholder: "name@example.com") {
                TextField("name@example.com", text: $email).textFieldStyle(.roundedBorder)
            }
            authField("密码", placeholder: "至少 10 个字符") {
                SecureField("至少 10 个字符", text: $password).textFieldStyle(.roundedBorder)
            }
            if mode == .register {
                HStack(spacing: 12) {
                    authField("显示名称", placeholder: "创作者名称") {
                        TextField("创作者名称", text: $displayName).textFieldStyle(.roundedBorder)
                    }
                    authField("工作区名称", placeholder: "团队或工作室") {
                        TextField("团队或工作室", text: $tenantName).textFieldStyle(.roundedBorder)
                    }
                }
            }
        }
    }

    private func authField<Field: View>(_ title: String, placeholder: String, @ViewBuilder field: () -> Field) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title).font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.ink)
            field()
                .font(.system(size: 12))
                .disabled(session.isBusy)
        }
    }

    private var primaryAction: some View {
        Button {
            let trimmedEmail = email.trimmingCharacters(in: .whitespacesAndNewlines)
            Task {
                switch mode {
                case .login:
                    await session.login(email: trimmedEmail, password: password)
                case .register:
                    await session.register(
                        email: trimmedEmail,
                        password: password,
                        displayName: displayName.trimmingCharacters(in: .whitespacesAndNewlines),
                        tenantName: tenantName.trimmingCharacters(in: .whitespacesAndNewlines)
                    )
                case .invitation:
                    await session.acceptInvitation(
                        token: invitationToken.trimmingCharacters(in: .whitespacesAndNewlines),
                        email: trimmedEmail,
                        password: password
                    )
                }
            }
        } label: {
            HStack(spacing: 8) {
                if session.isBusy { ProgressView().controlSize(.small).tint(.white) }
                Text(session.isBusy ? "正在连接后端…" : primaryTitle)
                Spacer()
                Image(systemName: "arrow.right")
            }
            .frame(maxWidth: .infinity)
        }
        .buttonStyle(CCPrimaryButtonStyle())
        .disabled(session.isBusy)
    }

    private var primaryTitle: String {
        switch mode {
        case .login: "登录并选择工作区"
        case .register: "创建账号与工作区"
        case .invitation: "登录并接受邀请"
        }
    }
}
