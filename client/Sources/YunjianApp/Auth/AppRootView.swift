import SwiftUI
import YunjianCore

struct AppRootView: View {
    @ObservedObject var session: SessionViewModel
    let services: AppServices

    var body: some View {
        Group {
            switch session.phase {
            case .restoring:
                RestoringSessionView()
            case .restoreFailed(let message):
                RestoreFailedView(message: message, session: session)
            case .signedOut:
                AuthLandingView(session: session)
            case .choosingTenant(let profile):
                TenantPickerView(profile: profile, session: session)
            case .authenticated(let profile):
                AppShellView(session: session, services: services, profile: profile)
            }
        }
        .background(CCPalette.canvas)
        .preferredColorScheme(.light)
    }
}

private struct RestoringSessionView: View {
    var body: some View {
        ZStack {
            LinearGradient(
                colors: [CCPalette.canvas, Color(hex: 0xE7F3FF)],
                startPoint: .topLeading, endPoint: .bottomTrailing
            )
            VStack(spacing: 18) {
                BrandMark(size: 62)
                Text("云剪 AI").font(.system(size: 26, weight: .bold)).foregroundStyle(CCPalette.ink)
                HStack(spacing: 9) {
                    ProgressView().controlSize(.small).tint(CCPalette.accent)
                    Text("正在恢复安全会话…").font(.system(size: 12, weight: .medium)).foregroundStyle(CCPalette.muted)
                }
                Text("连接本机后端与 Keychain 中的工作区会话").font(.system(size: 11)).foregroundStyle(CCPalette.faint)
            }
        }
        .ignoresSafeArea()
    }
}

private struct RestoreFailedView: View {
    let message: String
    @ObservedObject var session: SessionViewModel

    var body: some View {
        ZStack {
            LinearGradient(
                colors: [CCPalette.canvas, Color(hex: 0xE7F3FF)],
                startPoint: .topLeading, endPoint: .bottomTrailing
            )
            CCCard(padding: 26) {
                VStack(spacing: 15) {
                    Image(systemName: "wifi.exclamationmark")
                        .font(.system(size: 26, weight: .semibold))
                        .foregroundStyle(CCPalette.accent)
                        .frame(width: 62, height: 62)
                        .background(CCPalette.accentWash, in: RoundedRectangle(cornerRadius: 19, style: .continuous))
                    Text("暂时连接不到云端后端").font(.system(size: 19, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text(message)
                        .font(.system(size: 12)).foregroundStyle(CCPalette.muted)
                        .multilineTextAlignment(.center).fixedSize(horizontal: false, vertical: true)
                    HStack(spacing: 10) {
                        Button("重试连接") {
                            Task { await session.retryRestore() }
                        }.buttonStyle(CCPrimaryButtonStyle())
                        Button("使用其他账号") { session.useAnotherAccount() }
                            .buttonStyle(CCSecondaryButtonStyle())
                    }
                }
                .frame(maxWidth: .infinity)
            }
            .frame(width: 480)
        }
        .ignoresSafeArea()
    }
}

struct BrandMark: View {
    var size: CGFloat = 40

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: size * 0.30, style: .continuous)
                .fill(LinearGradient(colors: [CCPalette.sky, CCPalette.accent], startPoint: .topLeading, endPoint: .bottomTrailing))
                .shadow(color: CCPalette.accent.opacity(0.24), radius: 12, y: 6)
            Image(systemName: "scissors").font(.system(size: size * 0.42, weight: .bold)).foregroundStyle(.white)
        }
        .frame(width: size, height: size)
    }
}
