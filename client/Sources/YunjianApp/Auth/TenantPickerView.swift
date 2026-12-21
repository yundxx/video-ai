import SwiftUI
import YunjianCore

struct TenantPickerView: View {
    let profile: MeDTO
    @ObservedObject var session: SessionViewModel
    @State private var pendingTenantId: String?

    var body: some View {
        ZStack {
            LinearGradient(
                colors: [CCPalette.canvas, Color(hex: 0xE9F5FF)],
                startPoint: .topLeading, endPoint: .bottomTrailing
            )
            VStack(spacing: 24) {
                VStack(spacing: 9) {
                    BrandMark(size: 48)
                    Text("选择要进入的工作区").font(.system(size: 25, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("\(profile.user.displayName) · \(profile.user.email)")
                        .font(.system(size: 12)).foregroundStyle(CCPalette.muted)
                }
                if let error = session.errorMessage {
                    CCMessageBanner(text: error, tone: .red).frame(maxWidth: 650)
                }
                VStack(spacing: 11) {
                    ForEach(profile.memberships) { membership in
                        Button {
                            pendingTenantId = membership.tenantId
                            Task {
                                await session.chooseTenant(membership.tenantId)
                                pendingTenantId = nil
                            }
                        } label: {
                            HStack(spacing: 14) {
                                Image(systemName: "building.2.fill")
                                    .font(.system(size: 16, weight: .semibold))
                                    .foregroundStyle(CCPalette.accent)
                                    .frame(width: 42, height: 42)
                                    .background(CCPalette.accentWash, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                                VStack(alignment: .leading, spacing: 4) {
                                    Text(membership.tenantName).font(.system(size: 14, weight: .bold)).foregroundStyle(CCPalette.ink)
                                    Text("角色：\(membership.roleTitle) · 成员 ID \(membership.membershipId.prefix(8))…")
                                        .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                                }
                                Spacer()
                                if membership.tenantId == profile.activeTenantId {
                                    CCStatusBadge(text: "上次使用", tone: .blue)
                                }
                                if pendingTenantId == membership.tenantId {
                                    ProgressView().controlSize(.small)
                                } else {
                                    Image(systemName: "chevron.right").font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.faint)
                                }
                            }
                            .padding(15)
                            .background(Color.white, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
                            .overlay(RoundedRectangle(cornerRadius: 16).stroke(CCPalette.line, lineWidth: 1))
                        }
                        .buttonStyle(.plain)
                        .disabled(session.isBusy)
                    }
                }
                .frame(maxWidth: 650)
                Button("退出登录") { Task { await session.logout() } }
                    .buttonStyle(CCSecondaryButtonStyle())
            }
            .padding(36)
        }
        .ignoresSafeArea()
    }
}
