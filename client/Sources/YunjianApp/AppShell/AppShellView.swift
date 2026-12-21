import SwiftUI
import YunjianCore

struct AppShellView: View {
    @ObservedObject var session: SessionViewModel
    let services: AppServices
    let profile: MeDTO
    @State private var selection: AppSection = .overview
    @StateObject private var budgets: BudgetViewModel
    @StateObject private var workspace: WorkspaceViewModel
    @StateObject private var workflow: WorkflowViewModel
    @StateObject private var publishing: PublishingViewModel

    init(session: SessionViewModel, services: AppServices, profile: MeDTO) {
        self.session = session
        self.services = services
        self.profile = profile
        _budgets = StateObject(wrappedValue: BudgetViewModel(repository: services.budgets))
        _workspace = StateObject(wrappedValue: WorkspaceViewModel(repository: services.workspace))
        _workflow = StateObject(wrappedValue: WorkflowViewModel(repository: services.workflow))
        _publishing = StateObject(wrappedValue: PublishingViewModel(repository: services.workflow))
    }

    var body: some View {
        HStack(spacing: 0) {
            SidebarView(selection: $selection, profile: profile)
                .frame(width: 232)
            Rectangle().fill(CCPalette.line).frame(width: 1)
            VStack(spacing: 0) {
                TopBarView(session: session, profile: profile)
                Rectangle().fill(CCPalette.line).frame(height: 1)
                ScrollView {
                    ContentRouter(
                        selection: $selection,
                        profile: profile,
                        session: session,
                        services: services
                    )
                    .id(selection)
                }
                .background(CCPalette.canvas)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .background(CCPalette.canvas)
        .environmentObject(budgets)
        .environmentObject(workspace)
        .environmentObject(workflow)
        .environmentObject(publishing)
        .task(id: profile.activeTenantId) {
            workspace.reset()
            workflow.reset()
            publishing.reset()
            await budgets.load()
            await workspace.loadProjects()
            await workspace.loadAssets()
            await workspace.loadOverview()
            await workspace.loadMembers(role: profile.role)
            await workflow.reload()
            await publishing.reload()
        }
    }
}

private struct SidebarView: View {
    @Binding var selection: AppSection
    let profile: MeDTO

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 11) {
                BrandMark(size: 38)
                VStack(alignment: .leading, spacing: 2) {
                    Text("云剪 AI").font(.system(size: 17, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("CLOUDCUT STUDIO").font(.system(size: 8, weight: .bold, design: .rounded)).tracking(1.25).foregroundStyle(CCPalette.faint)
                }
            }
            .padding(.horizontal, 19)
            .padding(.top, 22)
            .padding(.bottom, 24)

            ScrollView(.vertical, showsIndicators: false) {
                VStack(alignment: .leading, spacing: 18) {
                    ForEach(SidebarGroup.allCases) { group in
                        VStack(alignment: .leading, spacing: 4) {
                            Text(group.title)
                                .font(.system(size: 9, weight: .bold))
                                .tracking(1.1)
                                .foregroundStyle(CCPalette.faint)
                                .padding(.horizontal, 20)
                                .padding(.bottom, 4)
                            ForEach(AppSection.allCases.filter { $0.group == group }) { section in
                                SidebarItem(section: section, isSelected: selection == section) {
                                    selection = section
                                }
                            }
                        }
                    }
                }
                .padding(.bottom, 14)
            }

            Spacer(minLength: 8)
            VStack(alignment: .leading, spacing: 7) {
                HStack(spacing: 7) {
                    Circle().fill(CCPalette.green).frame(width: 6, height: 6)
                    Text("M1 · 工作区与素材").font(.system(size: 11, weight: .bold)).foregroundStyle(CCPalette.ink)
                }
                Text("真实认证 · RLS · 项目/素材/授权").font(.system(size: 9)).foregroundStyle(CCPalette.muted)
                Text("当前租户：\(profile.tenant.name)").font(.system(size: 9)).foregroundStyle(CCPalette.faint).lineLimit(1)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(CCPalette.surfaceSoft, in: RoundedRectangle(cornerRadius: 13, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 13).stroke(CCPalette.line, lineWidth: 1))
            .padding(.horizontal, 13)
            .padding(.bottom, 15)
        }
        .background(Color.white)
    }
}

private struct SidebarItem: View {
    let section: AppSection
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 10) {
                Image(systemName: section.symbol)
                    .font(.system(size: 13, weight: isSelected ? .semibold : .regular))
                    .frame(width: 19)
                Text(section.title).font(.system(size: 12.5, weight: isSelected ? .bold : .medium))
                Spacer(minLength: 0)
                if isSelected {
                    Circle().fill(CCPalette.accent).frame(width: 5, height: 5)
                }
            }
            .foregroundStyle(isSelected ? CCPalette.accent : CCPalette.muted)
            .padding(.horizontal, 12)
            .frame(height: 36)
            .background(isSelected ? CCPalette.accentWash : Color.clear, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .padding(.horizontal, 11)
    }
}

private struct TopBarView: View {
    @ObservedObject var session: SessionViewModel
    let profile: MeDTO

    var body: some View {
        HStack(spacing: 18) {
            VStack(alignment: .leading, spacing: 3) {
                Text("云剪工作台").font(.system(size: 18, weight: .bold)).foregroundStyle(CCPalette.ink)
                Text("原生 SwiftUI · 当前工作区 \(profile.tenant.name)")
                    .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
            }
            Spacer()
            Menu {
                Section("切换工作区") {
                    ForEach(profile.memberships) { membership in
                        Button {
                            Task { await session.chooseTenant(membership.tenantId) }
                        } label: {
                            if membership.tenantId == profile.activeTenantId {
                                Label("\(membership.tenantName) · \(membership.roleTitle)", systemImage: "checkmark.circle.fill")
                            } else {
                                Text("\(membership.tenantName) · \(membership.roleTitle)")
                            }
                        }
                    }
                }
                Divider()
                Button("退出登录", role: .destructive) {
                    Task { await session.logout() }
                }
            } label: {
                HStack(spacing: 8) {
                    Image(systemName: "building.2.fill").font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.accent)
                    Text(profile.tenant.name).font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.ink).lineLimit(1)
                    CCStatusBadge(text: RoleTitle.display(profile.role), tone: profile.role == "owner" || profile.role == "admin" ? .violet : .blue)
                    Image(systemName: "chevron.down").font(.system(size: 8, weight: .bold)).foregroundStyle(CCPalette.muted)
                }
                .padding(.horizontal, 11)
                .frame(height: 34)
                .background(CCPalette.canvas, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
            }
            .menuStyle(.borderlessButton)
            .fixedSize()

            ZStack {
                Circle().fill(LinearGradient(colors: [CCPalette.sky.opacity(0.35), CCPalette.accent.opacity(0.22)], startPoint: .top, endPoint: .bottom))
                Text(String(profile.user.displayName.prefix(1))).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.accent)
            }
            .frame(width: 33, height: 33)
        }
        .padding(.horizontal, 27)
        .frame(height: 68)
        .background(Color.white)
    }
}

private struct ContentRouter: View {
    @Binding var selection: AppSection
    let profile: MeDTO
    @ObservedObject var session: SessionViewModel
    let services: AppServices

    @ViewBuilder
    var body: some View {
        switch selection {
        case .overview:
            OverviewView(profile: profile) { selection = $0 }
        case .projects:
            ProjectsView(profile: profile)
        case .workflows:
            WorkflowView(profile: profile)
        case .assets:
            AssetsView(profile: profile)
        case .tasks:
            TasksView()
        case .reviews:
            ReviewsView(profile: profile)
        case .publishing:
            PublishingView(profile: profile)
        case .analytics:
            AnalyticsView()
        case .capabilities:
            CapabilitiesView(system: services.system)
        case .settings:
            SettingsView(session: session, profile: profile)
        }
    }
}
