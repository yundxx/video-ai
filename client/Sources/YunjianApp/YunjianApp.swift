import SwiftUI
import YunjianCore

@main
struct YunjianDesktopApp: App {
    var body: some Scene {
        WindowGroup {
            AppShellView()
                .frame(minWidth: 1080, minHeight: 720)
        }
        .defaultSize(width: 1320, height: 860)
    }
}

private enum AppPalette {
    static let canvas = Color(red: 0.953, green: 0.961, blue: 0.977)
    static let surface = Color.white
    static let ink = Color(red: 0.105, green: 0.145, blue: 0.224)
    static let muted = Color(red: 0.435, green: 0.478, blue: 0.553)
    static let line = Color(red: 0.882, green: 0.902, blue: 0.930)
    static let accent = Color(red: 0.247, green: 0.400, blue: 0.929)
    static let accentWash = Color(red: 0.918, green: 0.941, blue: 1.000)
    static let green = Color(red: 0.102, green: 0.620, blue: 0.435)
    static let greenWash = Color(red: 0.890, green: 0.965, blue: 0.929)
    static let amber = Color(red: 0.800, green: 0.482, blue: 0.090)
    static let amberWash = Color(red: 1.000, green: 0.957, blue: 0.875)
    static let red = Color(red: 0.800, green: 0.278, blue: 0.290)
    static let sidebar = Color(red: 0.075, green: 0.098, blue: 0.153)
    static let sidebarMuted = Color(red: 0.620, green: 0.671, blue: 0.765)
}

private struct AppShellView: View {
    @State private var selection: AppSection = .home

    var body: some View {
        HStack(spacing: 0) {
            SidebarView(selection: $selection)
                .frame(width: 238)
            Rectangle()
                .fill(AppPalette.line)
                .frame(width: 1)
            VStack(spacing: 0) {
                TopBarView(selection: $selection)
                Rectangle().fill(AppPalette.line).frame(height: 1)
                ScrollView {
                    ContentRouter(section: selection, selection: $selection)
                        .frame(maxWidth: 1120, alignment: .leading)
                        .frame(maxWidth: .infinity, alignment: .center)
                        .padding(.horizontal, 34)
                        .padding(.vertical, 30)
                }
                .background(AppPalette.canvas)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
        }
        .background(AppPalette.canvas)
        .preferredColorScheme(.light)
    }
}

private struct SidebarView: View {
    @Binding var selection: AppSection

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 11) {
                ZStack {
                    RoundedRectangle(cornerRadius: 12, style: .continuous).fill(AppPalette.accent)
                    Image(systemName: "scissors")
                        .font(.system(size: 16, weight: .bold))
                        .foregroundStyle(.white)
                }
                .frame(width: 38, height: 38)
                VStack(alignment: .leading, spacing: 2) {
                    Text("云剪 AI").font(.system(size: 16, weight: .bold)).foregroundStyle(.white)
                    Text("DESKTOP STUDIO").font(.system(size: 9, weight: .semibold, design: .rounded)).tracking(1.0).foregroundStyle(AppPalette.sidebarMuted)
                }
            }
            .padding(.horizontal, 20)
            .padding(.top, 23)
            .padding(.bottom, 28)

            ForEach(SidebarGroup.allCases) { group in
                VStack(alignment: .leading, spacing: 5) {
                    Text(group.title.uppercased())
                        .font(.system(size: 10, weight: .bold))
                        .tracking(1.0)
                        .foregroundStyle(AppPalette.sidebarMuted.opacity(0.75))
                        .padding(.horizontal, 20)
                        .padding(.bottom, 4)
                    ForEach(AppSection.allCases.filter { $0.group == group }) { section in
                        SidebarItem(section: section, isSelected: selection == section) {
                            selection = section
                        }
                    }
                }
                .padding(.bottom, 20)
            }

            Spacer(minLength: 12)
            LocalNodeBadge()
                .padding(.horizontal, 14)
                .padding(.bottom, 16)
        }
        .background(AppPalette.sidebar)
    }
}

private struct SidebarItem: View {
    let section: AppSection
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 11) {
                Image(systemName: section.symbol)
                    .font(.system(size: 14, weight: isSelected ? .semibold : .regular))
                    .frame(width: 18)
                Text(section.title).font(.system(size: 13, weight: isSelected ? .semibold : .medium))
                Spacer(minLength: 0)
                if section == .tasks {
                    Text("3")
                        .font(.system(size: 10, weight: .bold, design: .rounded))
                        .padding(.horizontal, 6).padding(.vertical, 3)
                        .background(isSelected ? Color.white.opacity(0.18) : Color.white.opacity(0.09), in: Capsule())
                }
            }
            .foregroundStyle(isSelected ? .white : AppPalette.sidebarMuted)
            .padding(.horizontal, 12)
            .frame(height: 36)
            .background(isSelected ? AppPalette.accent : .clear, in: RoundedRectangle(cornerRadius: 9, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .padding(.horizontal, 12)
    }
}

private struct LocalNodeBadge: View {
    var body: some View {
        HStack(spacing: 10) {
            ZStack {
                RoundedRectangle(cornerRadius: 9, style: .continuous).fill(Color.white.opacity(0.09))
                Image(systemName: "desktopcomputer").font(.system(size: 13, weight: .medium)).foregroundStyle(AppPalette.sidebarMuted)
            }
            .frame(width: 32, height: 32)
            VStack(alignment: .leading, spacing: 3) {
                Text("本地 Mac 节点").font(.system(size: 11, weight: .semibold)).foregroundStyle(.white)
                HStack(spacing: 5) {
                    Circle().fill(Color(red: 0.96, green: 0.69, blue: 0.28)).frame(width: 5, height: 5)
                    Text("未连接 · 可选辅助").font(.system(size: 10)).foregroundStyle(AppPalette.sidebarMuted)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(10)
        .background(Color.white.opacity(0.06), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
    }
}

private struct TopBarView: View {
    @Binding var selection: AppSection
    @State private var searchText = ""

    var body: some View {
        HStack(spacing: 20) {
            VStack(alignment: .leading, spacing: 3) {
                Text(selection.title).font(.system(size: 19, weight: .bold)).foregroundStyle(AppPalette.ink)
                Text(selection.subtitle).font(.system(size: 11, weight: .regular)).foregroundStyle(AppPalette.muted)
            }
            Spacer()
            HStack(spacing: 8) {
                Image(systemName: "magnifyingglass").font(.system(size: 12, weight: .medium)).foregroundStyle(AppPalette.muted)
                TextField("搜索项目、任务…", text: $searchText)
                    .textFieldStyle(.plain)
                    .font(.system(size: 12))
                    .frame(width: 160)
                Text("⌘ K").font(.system(size: 10, weight: .medium, design: .rounded)).foregroundStyle(AppPalette.muted)
            }
            .padding(.horizontal, 11).frame(height: 34)
            .background(AppPalette.canvas, in: RoundedRectangle(cornerRadius: 9, style: .continuous))
            HStack(spacing: 7) {
                Circle().fill(AppPalette.green).frame(width: 6, height: 6)
                Text("云端就绪").font(.system(size: 11, weight: .medium)).foregroundStyle(AppPalette.ink)
            }
            .padding(.horizontal, 10).frame(height: 30)
            .background(AppPalette.greenWash, in: Capsule())
            Button { selection = .notifications } label: {
                Image(systemName: "bell.badge")
                    .font(.system(size: 15, weight: .medium))
                    .foregroundStyle(AppPalette.muted)
                    .frame(width: 34, height: 34)
                    .background(AppPalette.canvas, in: Circle())
            }
            .buttonStyle(.plain)
            ZStack {
                Circle().fill(Color(red: 0.82, green: 0.87, blue: 1.0))
                Text("YC").font(.system(size: 10, weight: .bold)).foregroundStyle(AppPalette.accent)
            }
            .frame(width: 32, height: 32)
        }
        .padding(.horizontal, 29)
        .frame(height: 76)
        .background(AppPalette.surface)
    }
}

private struct ContentRouter: View {
    let section: AppSection
    @Binding var selection: AppSection

    @ViewBuilder
    var body: some View {
        switch section {
        case .home:
            DashboardView(selection: $selection)
        case .tasks:
            TaskBoardView()
        case .workflows:
            WorkflowBoardView()
        case .projects:
            FeatureView(section: .projects, cards: ["最近打开", "团队项目", "草稿箱"])
        case .assets:
            FeatureView(section: .assets, cards: ["图片", "视频", "音频", "品牌素材"])
        case .editor:
            EditorWorkspaceView()
        case .subtitles:
            FeatureView(section: .subtitles, cards: ["自动转录", "字幕样式", "语言与校对"])
        case .voice:
            FeatureView(section: .voice, cards: ["音色库", "旁白生成", "语音历史"])
        case .templates:
            FeatureView(section: .templates, cards: ["品牌模板", "短视频结构", "我的收藏"])
        case .renders:
            FeatureView(section: .renders, cards: ["渲染队列", "导出历史", "交付设置"])
        case .agent:
            AgentView()
        case .api:
            APISettingsView()
        case .notifications:
            FeatureView(section: .notifications, cards: ["任务动态", "系统消息", "连接状态"])
        case .preferences:
            FeatureView(section: .preferences, cards: ["外观", "快捷键", "存储与缓存"])
        }
    }
}

private struct DashboardView: View {
    @Binding var selection: AppSection

    var body: some View {
        VStack(alignment: .leading, spacing: 23) {
            HStack(alignment: .center) {
                VStack(alignment: .leading, spacing: 6) {
                    Text("早上好，创作者 👋").font(.system(size: 24, weight: .bold)).foregroundStyle(AppPalette.ink)
                    Text("你的创作进度都在这里。今天继续做点好内容吧。").font(.system(size: 13)).foregroundStyle(AppPalette.muted)
                }
                Spacer()
                Button { selection = .tasks } label: {
                    Label("创建新任务", systemImage: "plus")
                        .font(.system(size: 12, weight: .semibold))
                        .foregroundStyle(.white)
                        .padding(.horizontal, 15).frame(height: 36)
                        .background(AppPalette.accent, in: RoundedRectangle(cornerRadius: 9, style: .continuous))
                }
                .buttonStyle(.plain)
            }

            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible()), GridItem(.flexible()), GridItem(.flexible())], spacing: 14) {
                MetricCard(title: "本周生成", value: "28", note: "+ 18% 较上周", symbol: "sparkles", tint: AppPalette.accent, wash: AppPalette.accentWash)
                MetricCard(title: "正在处理", value: "3", note: "云端队列运行中", symbol: "arrow.trianglehead.2.clockwise.rotate.90", tint: AppPalette.amber, wash: AppPalette.amberWash)
                MetricCard(title: "已完成", value: "24", note: "平均 2 分 18 秒", symbol: "checkmark", tint: AppPalette.green, wash: AppPalette.greenWash)
                MetricCard(title: "云端空间", value: "68%", note: "剩余 32.4 GB", symbol: "cloud", tint: Color(red: 0.49, green: 0.36, blue: 0.78), wash: Color(red: 0.95, green: 0.93, blue: 0.99))
            }

            HStack(alignment: .top, spacing: 16) {
                WorkflowSummaryCard { selection = .workflows }
                    .frame(maxWidth: .infinity)
                RecentTasksCard { selection = .tasks }
                    .frame(maxWidth: .infinity)
            }

            HStack(spacing: 14) {
                QuickAction(title: "新建项目", detail: "从空白画布开始", symbol: "film.stack", tint: AppPalette.accent) { selection = .projects }
                QuickAction(title: "整理素材", detail: "浏览云端媒体库", symbol: "photo.on.rectangle.angled", tint: AppPalette.green) { selection = .assets }
                QuickAction(title: "配置连接", detail: "API 与本地节点", symbol: "slider.horizontal.3", tint: AppPalette.amber) { selection = .api }
            }
        }
    }
}

private struct MetricCard: View {
    let title: String
    let value: String
    let note: String
    let symbol: String
    let tint: Color
    let wash: Color

    var body: some View {
        VStack(alignment: .leading, spacing: 15) {
            HStack {
                Text(title).font(.system(size: 11, weight: .medium)).foregroundStyle(AppPalette.muted)
                Spacer()
                Image(systemName: symbol).font(.system(size: 12, weight: .semibold)).foregroundStyle(tint)
                    .frame(width: 27, height: 27).background(wash, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
            }
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                Text(value).font(.system(size: 25, weight: .bold, design: .rounded)).foregroundStyle(AppPalette.ink)
                Text(note).font(.system(size: 9, weight: .medium)).foregroundStyle(AppPalette.muted).lineLimit(1)
            }
        }
        .padding(15)
        .background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 13, style: .continuous).stroke(AppPalette.line.opacity(0.7), lineWidth: 1))
    }
}

private struct WorkflowSummaryCard: View {
    let openWorkflows: () -> Void
    private let steps: [(String, String, Bool)] = [("素材分析", "已完成", true), ("脚本与分镜", "正在生成", false), ("配音与字幕", "等待中", false), ("云端渲染", "等待中", false)]

    var body: some View {
        VStack(alignment: .leading, spacing: 17) {
            HStack {
                VStack(alignment: .leading, spacing: 4) {
                    Text("工作流进度").font(.system(size: 14, weight: .bold)).foregroundStyle(AppPalette.ink)
                    Text("产品上新短片 · 自动化制作").font(.system(size: 10)).foregroundStyle(AppPalette.muted)
                }
                Spacer()
                Button("查看全部") { openWorkflows() }.font(.system(size: 10, weight: .semibold)).foregroundStyle(AppPalette.accent).buttonStyle(.plain)
            }
            ForEach(Array(steps.enumerated()), id: \.offset) { index, step in
                HStack(spacing: 10) {
                    ZStack {
                        Circle().fill(step.2 ? AppPalette.greenWash : (index == 1 ? AppPalette.accentWash : AppPalette.canvas)).frame(width: 24, height: 24)
                        if step.2 {
                            Image(systemName: "checkmark").font(.system(size: 10, weight: .bold)).foregroundStyle(AppPalette.green)
                        } else if index == 1 {
                            ProgressView().controlSize(.mini).tint(AppPalette.accent).scaleEffect(0.75)
                        } else {
                            Circle().fill(AppPalette.line).frame(width: 5, height: 5)
                        }
                    }
                    Text(step.0).font(.system(size: 11, weight: .medium)).foregroundStyle(AppPalette.ink)
                    Spacer()
                    Text(step.1).font(.system(size: 10)).foregroundStyle(step.2 ? AppPalette.green : (index == 1 ? AppPalette.accent : AppPalette.muted))
                }
            }
        }
        .padding(17)
        .background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 13, style: .continuous).stroke(AppPalette.line.opacity(0.7), lineWidth: 1))
    }
}

private struct RecentTasksCard: View {
    let openTasks: () -> Void
    private let tasks = DemoContent.tasks.prefix(3)

    var body: some View {
        VStack(alignment: .leading, spacing: 15) {
            HStack {
                Text("最近任务").font(.system(size: 14, weight: .bold)).foregroundStyle(AppPalette.ink)
                Spacer()
                Button("任务列表") { openTasks() }.font(.system(size: 10, weight: .semibold)).foregroundStyle(AppPalette.accent).buttonStyle(.plain)
            }
            ForEach(Array(tasks)) { task in
                HStack(spacing: 10) {
                    ZStack {
                        RoundedRectangle(cornerRadius: 8, style: .continuous).fill(task.wash)
                        Image(systemName: task.symbol).font(.system(size: 11, weight: .semibold)).foregroundStyle(task.tint)
                    }.frame(width: 30, height: 30)
                    VStack(alignment: .leading, spacing: 3) {
                        Text(task.title).font(.system(size: 11, weight: .semibold)).foregroundStyle(AppPalette.ink).lineLimit(1)
                        Text("\(task.project) · \(task.age)").font(.system(size: 9)).foregroundStyle(AppPalette.muted)
                    }
                    Spacer(minLength: 4)
                    TaskStatusBadge(status: task.status)
                }
            }
        }
        .padding(17)
        .background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 13, style: .continuous).stroke(AppPalette.line.opacity(0.7), lineWidth: 1))
    }
}

private struct QuickAction: View {
    let title: String
    let detail: String
    let symbol: String
    let tint: Color
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 11) {
                Image(systemName: symbol).font(.system(size: 14, weight: .semibold)).foregroundStyle(tint)
                    .frame(width: 34, height: 34).background(tint.opacity(0.10), in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                VStack(alignment: .leading, spacing: 3) {
                    Text(title).font(.system(size: 11, weight: .semibold)).foregroundStyle(AppPalette.ink)
                    Text(detail).font(.system(size: 9)).foregroundStyle(AppPalette.muted)
                }
                Spacer(minLength: 0)
                Image(systemName: "arrow.up.right").font(.system(size: 9, weight: .semibold)).foregroundStyle(AppPalette.muted)
            }
            .padding(12)
            .background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(AppPalette.line.opacity(0.7), lineWidth: 1))
        }
        .buttonStyle(.plain)
    }
}

private struct DemoTask: Identifiable {
    let id: String
    let title: String
    let project: String
    let status: TaskStatus
    let progress: Double
    let age: String
    let symbol: String
    let tint: Color
    let wash: Color
}

private enum DemoContent {
    static let tasks = [
        DemoTask(id: "t-01", title: "春日咖啡上新 · 15 秒短片", project: "春日上新", status: .running, progress: 0.68, age: "2 分钟前", symbol: "sparkles", tint: AppPalette.accent, wash: AppPalette.accentWash),
        DemoTask(id: "t-02", title: "品牌故事竖版剪辑", project: "品牌内容", status: .queued, progress: 0.12, age: "8 分钟前", symbol: "film", tint: AppPalette.amber, wash: AppPalette.amberWash),
        DemoTask(id: "t-03", title: "周末灵感 · 自动字幕", project: "灵感存档", status: .succeeded, progress: 1, age: "昨天", symbol: "captions.bubble", tint: AppPalette.green, wash: AppPalette.greenWash),
        DemoTask(id: "t-04", title: "产品细节特写分镜", project: "春日上新", status: .succeeded, progress: 1, age: "昨天", symbol: "viewfinder", tint: AppPalette.green, wash: AppPalette.greenWash)
    ]
}

private struct TaskBoardView: View {
    @State private var selectedFilter: TaskFilter = .all
    private var visibleTasks: [DemoTask] {
        switch selectedFilter {
        case .all: DemoContent.tasks
        case .active: DemoContent.tasks.filter { $0.status == .running || $0.status == .queued }
        case .completed: DemoContent.tasks.filter { $0.status == .succeeded }
    }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            HStack {
                VStack(alignment: .leading, spacing: 5) {
                    Text("任务中心").font(.system(size: 22, weight: .bold)).foregroundStyle(AppPalette.ink)
                    Text("云端优先执行；本地 Mac 可选参与素材与桌面工作流。").font(.system(size: 12)).foregroundStyle(AppPalette.muted)
                }
                Spacer()
                Button {} label: { Label("新建任务", systemImage: "plus").font(.system(size: 11, weight: .semibold)).foregroundStyle(.white).padding(.horizontal, 14).frame(height: 35).background(AppPalette.accent, in: RoundedRectangle(cornerRadius: 9)) }.buttonStyle(.plain)
            }
            HStack(spacing: 6) {
                ForEach(TaskFilter.allCases) { filter in
                    Button { selectedFilter = filter } label: {
                        Text(filter.title).font(.system(size: 11, weight: .semibold))
                            .foregroundStyle(selectedFilter == filter ? AppPalette.accent : AppPalette.muted)
                            .padding(.horizontal, 13).frame(height: 31)
                            .background(selectedFilter == filter ? AppPalette.accentWash : .clear, in: Capsule())
                    }.buttonStyle(.plain)
                }
                Spacer()
                Text("\(visibleTasks.count) 项").font(.system(size: 10)).foregroundStyle(AppPalette.muted)
            }
            VStack(spacing: 0) {
                HStack {
                    Text("任务名称").frame(maxWidth: .infinity, alignment: .leading)
                    Text("项目").frame(width: 125, alignment: .leading)
                    Text("状态 / 进度").frame(width: 155, alignment: .leading)
                    Text("最近更新").frame(width: 95, alignment: .leading)
                    Text("").frame(width: 30)
                }
                .font(.system(size: 10, weight: .semibold)).foregroundStyle(AppPalette.muted)
                .padding(.horizontal, 16).frame(height: 39)
                Rectangle().fill(AppPalette.line).frame(height: 1)
                ForEach(visibleTasks) { task in
                    TaskTableRow(task: task)
                    if task.id != visibleTasks.last?.id { Rectangle().fill(AppPalette.line.opacity(0.65)).frame(height: 1).padding(.leading, 16) }
                }
            }
            .background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 13, style: .continuous).stroke(AppPalette.line.opacity(0.7), lineWidth: 1))
            InfoBanner(symbol: "cloud", title: "云端优先", detail: "任务排队与生成由后端调度器管理。当前显示演示任务；服务接通后由 /api/v1/tasks 返回真实状态。", tint: AppPalette.accent)
        }
    }
}

private enum TaskFilter: String, CaseIterable, Identifiable {
    case all, active, completed
    var id: String { rawValue }
    var title: String {
        switch self {
        case .all: "全部任务"
        case .active: "进行中"
        case .completed: "已完成"
        }
    }
}

private struct TaskTableRow: View {
    let task: DemoTask
    var body: some View {
        HStack(spacing: 0) {
            HStack(spacing: 11) {
                RoundedRectangle(cornerRadius: 8, style: .continuous).fill(task.wash)
                    .overlay(Image(systemName: task.symbol).font(.system(size: 12, weight: .semibold)).foregroundStyle(task.tint))
                    .frame(width: 32, height: 32)
                VStack(alignment: .leading, spacing: 3) {
                    Text(task.title).font(.system(size: 11, weight: .semibold)).foregroundStyle(AppPalette.ink).lineLimit(1)
                    Text("任务 ID · \(task.id)").font(.system(size: 9, design: .monospaced)).foregroundStyle(AppPalette.muted)
                }
                Spacer(minLength: 0)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            Text(task.project).font(.system(size: 10, weight: .medium)).foregroundStyle(AppPalette.muted).frame(width: 125, alignment: .leading)
            VStack(alignment: .leading, spacing: 6) {
                HStack { TaskStatusBadge(status: task.status); Spacer(); Text("\(Int(task.progress * 100))%").font(.system(size: 9, weight: .semibold, design: .rounded)).foregroundStyle(AppPalette.muted) }
                ProgressView(value: task.progress).tint(task.status == .succeeded ? AppPalette.green : AppPalette.accent).scaleEffect(x: 1, y: 0.7, anchor: .center)
            }.frame(width: 155, alignment: .leading)
            Text(task.age).font(.system(size: 10)).foregroundStyle(AppPalette.muted).frame(width: 95, alignment: .leading)
            Menu {
                Button("查看详情", systemImage: "info.circle") {}
                if task.status == .running || task.status == .queued { Button("取消任务", systemImage: "xmark.circle") {} }
            } label: {
                Image(systemName: "ellipsis").font(.system(size: 13, weight: .semibold)).foregroundStyle(AppPalette.muted).frame(width: 30, height: 32)
            }.menuStyle(.borderlessButton)
        }
        .padding(.horizontal, 16).frame(height: 62)
        .contentShape(Rectangle())
    }
}

private struct TaskStatusBadge: View {
    let status: TaskStatus
    private var color: Color {
        switch status {
        case .running: AppPalette.accent
        case .queued: AppPalette.amber
        case .succeeded: AppPalette.green
        case .failed: AppPalette.red
        }
    }
    private var wash: Color {
        switch status {
        case .running: AppPalette.accentWash
        case .queued: AppPalette.amberWash
        case .succeeded: AppPalette.greenWash
        case .failed: Color(red: 1, green: 0.92, blue: 0.92)
        }
    }
    var body: some View {
        HStack(spacing: 5) {
            Circle().fill(color).frame(width: 5, height: 5)
            Text(status.title).font(.system(size: 9, weight: .semibold)).foregroundStyle(color)
        }
        .padding(.horizontal, 7).padding(.vertical, 4).background(wash, in: Capsule())
    }
}

private struct WorkflowBoardView: View {
    private let workflows: [(String, String, String, [WorkflowStepState])] = [
        ("商品短片 · 快速上新", "9:16 竖版 · 素材到成片", "最近运行 · 12 分钟前", [.complete, .complete, .active, .waiting]),
        ("品牌故事 · 标准流程", "16:9 横版 · 旁白与字幕", "最近运行 · 今天 09:42", [.complete, .active, .waiting, .waiting]),
        ("灵感切片 · 社媒发布", "多平台裁切 · 自动打包", "尚未运行", [.waiting, .waiting, .waiting, .waiting])
    ]
    private let stepTitles = ["素材理解", "脚本分镜", "编辑包装", "渲染交付"]

    var body: some View {
        VStack(alignment: .leading, spacing: 19) {
            HStack {
                VStack(alignment: .leading, spacing: 5) {
                    Text("工作流").font(.system(size: 22, weight: .bold)).foregroundStyle(AppPalette.ink)
                    Text("把创作步骤组合成可重复运行的流程。").font(.system(size: 12)).foregroundStyle(AppPalette.muted)
                }
                Spacer()
                Button {} label: { Label("创建工作流", systemImage: "plus").font(.system(size: 11, weight: .semibold)).foregroundStyle(.white).padding(.horizontal, 14).frame(height: 35).background(AppPalette.accent, in: RoundedRectangle(cornerRadius: 9)) }.buttonStyle(.plain)
            }
            ForEach(workflows.indices, id: \.self) { index in
                let workflow = workflows[index]
                WorkflowCard(name: workflow.0, detail: workflow.1, updated: workflow.2, states: workflow.3, steps: stepTitles)
            }
            InfoBanner(symbol: "arrow.trianglehead.2.clockwise.rotate.90", title: "调度器可插拔", detail: "工作流状态由 API 返回；后端可使用 inline、Celery 或 Temporal 调度，桌面 UI 不绑定具体队列实现。", tint: AppPalette.accent)
        }
    }
}

private struct WorkflowCard: View {
    let name: String
    let detail: String
    let updated: String
    let states: [WorkflowStepState]
    let steps: [String]

    var body: some View {
        VStack(alignment: .leading, spacing: 17) {
            HStack {
                VStack(alignment: .leading, spacing: 4) {
                    Text(name).font(.system(size: 13, weight: .bold)).foregroundStyle(AppPalette.ink)
                    Text(detail).font(.system(size: 10)).foregroundStyle(AppPalette.muted)
                }
                Spacer()
                Text(updated).font(.system(size: 10)).foregroundStyle(AppPalette.muted)
                Menu { Button("运行工作流", systemImage: "play.fill") {}; Button("编辑", systemImage: "pencil") {}; Button("复制", systemImage: "doc.on.doc") {} } label: {
                    Image(systemName: "ellipsis").font(.system(size: 13, weight: .semibold)).foregroundStyle(AppPalette.muted).frame(width: 30, height: 30)
                }.menuStyle(.borderlessButton)
            }
            HStack(spacing: 0) {
                ForEach(Array(steps.enumerated()), id: \.offset) { index, title in
                    HStack(spacing: 7) {
                        ZStack {
                            Circle().fill(states[index] == .complete ? AppPalette.greenWash : (states[index] == .active ? AppPalette.accentWash : AppPalette.canvas)).frame(width: 22, height: 22)
                            if states[index] == .complete { Image(systemName: "checkmark").font(.system(size: 9, weight: .bold)).foregroundStyle(AppPalette.green) }
                            else { Text("\(index + 1)").font(.system(size: 9, weight: .bold)).foregroundStyle(states[index] == .active ? AppPalette.accent : AppPalette.muted) }
                        }
                        Text(title).font(.system(size: 10, weight: states[index] == .active ? .semibold : .medium)).foregroundStyle(states[index] == .active ? AppPalette.accent : AppPalette.muted).lineLimit(1)
                    }
                    if index < steps.count - 1 {
                        Rectangle().fill(states[index] == .complete ? AppPalette.green.opacity(0.45) : AppPalette.line).frame(height: 1).frame(maxWidth: .infinity).padding(.horizontal, 9)
                    }
                }
            }
        }
        .padding(17)
        .background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 13, style: .continuous).stroke(AppPalette.line.opacity(0.7), lineWidth: 1))
    }
}

private struct EditorWorkspaceView: View {
    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            HStack {
                VStack(alignment: .leading, spacing: 5) {
                    Text("剪辑台").font(.system(size: 22, weight: .bold)).foregroundStyle(AppPalette.ink)
                    Text("原生桌面工作区 · 时间线和预览画布接入点").font(.system(size: 12)).foregroundStyle(AppPalette.muted)
                }
                Spacer()
                Button {} label: { Label("导出预览", systemImage: "square.and.arrow.up").font(.system(size: 11, weight: .semibold)).foregroundStyle(AppPalette.ink).padding(.horizontal, 13).frame(height: 34).background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 9)).overlay(RoundedRectangle(cornerRadius: 9).stroke(AppPalette.line, lineWidth: 1)) }.buttonStyle(.plain)
            }
            HStack(spacing: 14) {
                VStack(spacing: 12) {
                    HStack { Text("预览画布").font(.system(size: 11, weight: .semibold)); Spacer(); Text("9:16").font(.system(size: 10, design: .monospaced)).foregroundStyle(AppPalette.muted) }
                    ZStack {
                        RoundedRectangle(cornerRadius: 12).fill(Color(red: 0.10, green: 0.13, blue: 0.20))
                        VStack(spacing: 9) {
                            Image(systemName: "play.fill").font(.system(size: 17)).foregroundStyle(.white).frame(width: 46, height: 46).background(.white.opacity(0.14), in: Circle())
                            Text("预览渲染将在这里显示").font(.system(size: 10, weight: .medium)).foregroundStyle(.white.opacity(0.72))
                            Text("选择素材或运行工作流").font(.system(size: 9)).foregroundStyle(.white.opacity(0.44))
                        }
                    }.frame(height: 280)
                }
                .padding(15).frame(maxWidth: .infinity).background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13)).overlay(RoundedRectangle(cornerRadius: 13).stroke(AppPalette.line, lineWidth: 1))
                VStack(alignment: .leading, spacing: 14) {
                    Text("检查器").font(.system(size: 11, weight: .semibold)).foregroundStyle(AppPalette.ink)
                    InspectorLine(title: "画布比例", value: "竖版 · 9:16")
                    InspectorLine(title: "输出分辨率", value: "1080 × 1920")
                    InspectorLine(title: "帧率", value: "30 fps")
                    InspectorLine(title: "项目状态", value: "草稿")
                    Spacer(minLength: 0)
                    InfoBanner(symbol: "info.circle", title: "首轮工程占位", detail: "时间线、媒体解码与导出器通过独立模块接入。", tint: AppPalette.accent)
                }
                .padding(15).frame(width: 245, height: 312, alignment: .topLeading).background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13)).overlay(RoundedRectangle(cornerRadius: 13).stroke(AppPalette.line, lineWidth: 1))
            }
            VStack(alignment: .leading, spacing: 12) {
                HStack { Text("时间线").font(.system(size: 11, weight: .semibold)); Spacer(); Text("00:00 / 00:15").font(.system(size: 10, design: .monospaced)).foregroundStyle(AppPalette.muted) }
                TimelineLane(title: "视频", symbol: "film", color: AppPalette.accent, width: 0.75)
                TimelineLane(title: "旁白", symbol: "waveform", color: AppPalette.green, width: 0.58)
                TimelineLane(title: "字幕", symbol: "captions.bubble", color: AppPalette.amber, width: 0.42)
            }
            .padding(15).background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13)).overlay(RoundedRectangle(cornerRadius: 13).stroke(AppPalette.line, lineWidth: 1))
        }
    }
}

private struct InspectorLine: View {
    let title: String
    let value: String
    var body: some View { HStack { Text(title).font(.system(size: 10)).foregroundStyle(AppPalette.muted); Spacer(); Text(value).font(.system(size: 10, weight: .medium)).foregroundStyle(AppPalette.ink) } }
}

private struct TimelineLane: View {
    let title: String
    let symbol: String
    let color: Color
    let width: CGFloat
    var body: some View {
        HStack(spacing: 9) {
            Image(systemName: symbol).font(.system(size: 10)).foregroundStyle(AppPalette.muted).frame(width: 36, height: 24).background(AppPalette.canvas, in: RoundedRectangle(cornerRadius: 5))
            Text(title).font(.system(size: 9, weight: .medium)).foregroundStyle(AppPalette.muted).frame(width: 37, alignment: .leading)
            GeometryReader { geometry in
                RoundedRectangle(cornerRadius: 5).fill(color.opacity(0.18)).overlay(alignment: .leading) {
                    RoundedRectangle(cornerRadius: 5).fill(color.opacity(0.6)).frame(width: geometry.size.width * width)
                }.overlay(alignment: .leading) { Text("素材片段").font(.system(size: 8, weight: .semibold)).foregroundStyle(color).padding(.leading, 8) }
            }.frame(height: 24)
        }
    }
}

private struct FeatureView: View {
    let section: AppSection
    let cards: [String]
    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            HStack(spacing: 13) {
                Image(systemName: section.symbol).font(.system(size: 18, weight: .semibold)).foregroundStyle(AppPalette.accent).frame(width: 46, height: 46).background(AppPalette.accentWash, in: RoundedRectangle(cornerRadius: 13))
                VStack(alignment: .leading, spacing: 4) {
                    Text(section.title).font(.system(size: 22, weight: .bold)).foregroundStyle(AppPalette.ink)
                    Text(section.subtitle).font(.system(size: 12)).foregroundStyle(AppPalette.muted)
                }
                Spacer()
                Button {} label: { Label("新建", systemImage: "plus").font(.system(size: 11, weight: .semibold)).foregroundStyle(.white).padding(.horizontal, 14).frame(height: 35).background(AppPalette.accent, in: RoundedRectangle(cornerRadius: 9)) }.buttonStyle(.plain)
            }
            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible()), GridItem(.flexible())], spacing: 14) {
                ForEach(Array(cards.enumerated()), id: \.offset) { index, card in
                    VStack(alignment: .leading, spacing: 15) {
                        Image(systemName: section.symbol).font(.system(size: 15, weight: .semibold)).foregroundStyle(index == 0 ? AppPalette.accent : AppPalette.green).frame(width: 34, height: 34).background(index == 0 ? AppPalette.accentWash : AppPalette.greenWash, in: RoundedRectangle(cornerRadius: 10))
                        VStack(alignment: .leading, spacing: 5) {
                            Text(card).font(.system(size: 12, weight: .semibold)).foregroundStyle(AppPalette.ink)
                            Text("通过云端 API 管理，内容在接入服务后同步显示。").font(.system(size: 10)).foregroundStyle(AppPalette.muted).fixedSize(horizontal: false, vertical: true)
                        }
                        Spacer(minLength: 0)
                        HStack { Text("准备接入").font(.system(size: 9, weight: .semibold)).foregroundStyle(AppPalette.muted); Spacer(); Image(systemName: "arrow.up.right").font(.system(size: 9)).foregroundStyle(AppPalette.muted) }
                    }
                    .padding(15).frame(height: 150, alignment: .topLeading)
                    .background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13))
                    .overlay(RoundedRectangle(cornerRadius: 13).stroke(AppPalette.line.opacity(0.7), lineWidth: 1))
                }
            }
            InfoBanner(symbol: "cloud", title: "云端优先架构", detail: "项目、工作流、任务与集成数据通过 /api/v1 获取；本地 Mac 节点仅在需要桌面侧处理时参与。", tint: AppPalette.accent)
        }
    }
}

private struct AgentView: View {
    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            VStack(alignment: .leading, spacing: 5) {
                Text("本地 Agent").font(.system(size: 22, weight: .bold)).foregroundStyle(AppPalette.ink)
                Text("本机辅助节点为可选能力；云端任务可独立排队和运行。").font(.system(size: 12)).foregroundStyle(AppPalette.muted)
            }
            HStack(spacing: 16) {
                ZStack {
                    RoundedRectangle(cornerRadius: 16).fill(AppPalette.canvas)
                    Image(systemName: "desktopcomputer").font(.system(size: 27, weight: .regular)).foregroundStyle(AppPalette.muted)
                }.frame(width: 82, height: 82)
                VStack(alignment: .leading, spacing: 7) {
                    Text("这台 Mac 尚未连接 Agent").font(.system(size: 15, weight: .bold)).foregroundStyle(AppPalette.ink)
                    Text("桌面采集、指定目录访问和本机预览将在 Agent 接入后启用。当前页面保留节点状态与操作入口。")
                        .font(.system(size: 11)).foregroundStyle(AppPalette.muted).fixedSize(horizontal: false, vertical: true)
                    HStack(spacing: 6) { Circle().fill(AppPalette.amber).frame(width: 6, height: 6); Text("未连接 · 云端工作流不受影响").font(.system(size: 10, weight: .semibold)).foregroundStyle(AppPalette.amber) }
                }
                Spacer(minLength: 0)
            }
            .padding(20).background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 14)).overlay(RoundedRectangle(cornerRadius: 14).stroke(AppPalette.line, lineWidth: 1))
            HStack(spacing: 14) {
                AgentCapability(title: "本地素材", detail: "读取用户选择的媒体文件", symbol: "folder", enabled: false)
                AgentCapability(title: "桌面预览", detail: "本机快速预览生成结果", symbol: "rectangle.inset.filled", enabled: false)
                AgentCapability(title: "本地转码", detail: "按需调用本机媒体工具", symbol: "cpu", enabled: false)
            }
            InfoBanner(symbol: "lock.shield", title: "明确的本地边界", detail: "后续接入需由用户选择目录并显示 Agent 在线状态；不会默认扫描其他本机路径。", tint: AppPalette.green)
        }
    }
}

private struct AgentCapability: View {
    let title: String
    let detail: String
    let symbol: String
    let enabled: Bool
    var body: some View {
        VStack(alignment: .leading, spacing: 11) {
            Image(systemName: symbol).font(.system(size: 15, weight: .semibold)).foregroundStyle(enabled ? AppPalette.green : AppPalette.muted).frame(width: 34, height: 34).background(AppPalette.canvas, in: RoundedRectangle(cornerRadius: 10))
            Text(title).font(.system(size: 11, weight: .semibold)).foregroundStyle(AppPalette.ink)
            Text(detail).font(.system(size: 9)).foregroundStyle(AppPalette.muted)
            Text(enabled ? "可用" : "等待 Agent 接入").font(.system(size: 9, weight: .semibold)).foregroundStyle(AppPalette.muted)
        }
        .padding(15).frame(maxWidth: .infinity, minHeight: 132, alignment: .topLeading)
        .background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13)).overlay(RoundedRectangle(cornerRadius: 13).stroke(AppPalette.line, lineWidth: 1))
    }
}

private struct APISettingsView: View {
    @AppStorage("api.baseURL") private var baseURL = APIConfiguration.defaultBaseURL
    @AppStorage("api.prefix") private var apiPrefix = APIConfiguration.defaultAPIPrefix
    @State private var healthMessage = "尚未测试连接"
    @State private var isTesting = false
    @State private var didSave = false

    var body: some View {
        VStack(alignment: .leading, spacing: 19) {
            VStack(alignment: .leading, spacing: 5) {
                Text("API 连接").font(.system(size: 22, weight: .bold)).foregroundStyle(AppPalette.ink)
                Text("云端优先：项目与任务由 API 服务管理，本地 Agent 为可选节点。").font(.system(size: 12)).foregroundStyle(AppPalette.muted)
            }
            VStack(alignment: .leading, spacing: 17) {
                SettingsField(title: "服务地址", detail: "默认指向本机开发 API。") {
                    TextField("http://127.0.0.1:8000", text: $baseURL).textFieldStyle(.roundedBorder).font(.system(size: 11, design: .monospaced))
                }
                SettingsField(title: "API 前缀", detail: "项目、工作流和任务路由使用此版本前缀。") {
                    TextField("/api/v1", text: $apiPrefix).textFieldStyle(.roundedBorder).font(.system(size: 11, design: .monospaced))
                }
                HStack(spacing: 9) {
                    Button { didSave = true } label: {
                        Label(didSave ? "配置已保存" : "保存配置", systemImage: didSave ? "checkmark" : "square.and.arrow.down")
                            .font(.system(size: 11, weight: .semibold)).foregroundStyle(.white).padding(.horizontal, 14).frame(height: 34).background(AppPalette.accent, in: RoundedRectangle(cornerRadius: 8))
                    }.buttonStyle(.plain)
                    Button { testConnection() } label: {
                        HStack(spacing: 6) { if isTesting { ProgressView().controlSize(.small) }; Text(isTesting ? "测试中…" : "测试 /health") }
                            .font(.system(size: 11, weight: .semibold)).foregroundStyle(AppPalette.ink).padding(.horizontal, 13).frame(height: 34).background(AppPalette.canvas, in: RoundedRectangle(cornerRadius: 8))
                    }.buttonStyle(.plain).disabled(isTesting)
                    Text(healthMessage).font(.system(size: 10, weight: .medium)).foregroundStyle(healthMessage.hasPrefix("在线") ? AppPalette.green : AppPalette.muted)
                }
            }
            .padding(18).background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13)).overlay(RoundedRectangle(cornerRadius: 13).stroke(AppPalette.line, lineWidth: 1))

            VStack(alignment: .leading, spacing: 12) {
                Text("服务能力").font(.system(size: 12, weight: .bold)).foregroundStyle(AppPalette.ink)
                ContractRow(path: "GET /health", purpose: "服务状态与可用性")
                ContractRow(path: "GET / POST /api/v1/projects", purpose: "项目列表与创建")
                ContractRow(path: "POST /api/v1/projects/{id}/workflows", purpose: "在项目下创建工作流")
                ContractRow(path: "GET /api/v1/projects/{id}/workflows", purpose: "列出项目工作流")
                ContractRow(path: "GET /api/v1/workflows/{id}", purpose: "工作流详情")
                ContractRow(path: "POST / GET /api/v1/workflows/{id}/tasks", purpose: "工作流任务创建与列表")
                ContractRow(path: "GET /api/v1/tasks/{id}", purpose: "任务详情")
                ContractRow(path: "POST /api/v1/tasks/{id}/run", purpose: "执行任务")
                ContractRow(path: "POST /api/v1/tasks/{id}/cancel", purpose: "取消任务")
                ContractRow(path: "GET /api/v1/integrations", purpose: "查看已配置服务集成")
                ContractRow(path: "GET /api/v1/architecture", purpose: "读取架构能力信息")
            }
            .padding(18).background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 13)).overlay(RoundedRectangle(cornerRadius: 13).stroke(AppPalette.line, lineWidth: 1))
            InfoBanner(symbol: "externaldrive", title: "存储与调度由后端决定", detail: "客户端不绑定持久化和队列实现；后端可以使用 SQLite / SQLAlchemy / Alembic、local / S3 存储，以及 inline / Celery / Temporal 调度。", tint: AppPalette.accent)
        }
    }

    private func testConnection() {
        guard let url = URL(string: baseURL), url.scheme != nil, url.host != nil else {
            healthMessage = "地址格式无效"
            return
        }
        isTesting = true
        healthMessage = "正在请求 /health"
        let client = APIClient(configuration: APIConfiguration(baseURL: url, apiPrefix: apiPrefix))
        Task {
            do {
                _ = try await client.health()
                healthMessage = "在线 · /health 响应正常"
            } catch {
                healthMessage = error.localizedDescription
            }
            isTesting = false
        }
    }
}

private struct SettingsField<Field: View>: View {
    let title: String
    let detail: String
    @ViewBuilder let field: () -> Field

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(title).font(.system(size: 11, weight: .semibold)).foregroundStyle(AppPalette.ink)
            field()
            Text(detail).font(.system(size: 9)).foregroundStyle(AppPalette.muted)
        }
    }
}

private struct ContractRow: View {
    let path: String
    let purpose: String
    var body: some View {
        HStack(spacing: 10) {
            Text(path).font(.system(size: 10, weight: .semibold, design: .monospaced)).foregroundStyle(AppPalette.accent).frame(width: 305, alignment: .leading)
            Text(purpose).font(.system(size: 10)).foregroundStyle(AppPalette.muted)
            Spacer()
        }
    }
}

private struct InfoBanner: View {
    let symbol: String
    let title: String
    let detail: String
    let tint: Color
    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            Image(systemName: symbol).font(.system(size: 13, weight: .semibold)).foregroundStyle(tint).padding(.top, 1)
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.system(size: 10, weight: .semibold)).foregroundStyle(AppPalette.ink)
                Text(detail).font(.system(size: 9)).foregroundStyle(AppPalette.muted).fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(13).frame(maxWidth: .infinity, alignment: .leading)
        .background(AppPalette.surface, in: RoundedRectangle(cornerRadius: 11))
        .overlay(RoundedRectangle(cornerRadius: 11).stroke(AppPalette.line.opacity(0.7), lineWidth: 1))
    }
}
