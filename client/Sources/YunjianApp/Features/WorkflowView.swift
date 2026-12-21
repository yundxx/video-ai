import SwiftUI
import YunjianCore

struct WorkflowView: View {
    @StateObject private var model: ArchitectureViewModel
    @EnvironmentObject private var budgets: BudgetViewModel

    init(system: SystemRepository) {
        _model = StateObject(wrappedValue: ArchitectureViewModel(repository: system))
    }

    var body: some View {
        CCPageStack {
            HStack(alignment: .center) {
                CCPageTitle(title: "创作工作流", subtitle: "N01–N19 阶段定义来自后端契约；运行、任务、审核与 FFmpeg 执行在 M2 接入。")
                Spacer()
                Button {
                    Task { await model.load() }
                } label: {
                    Label("刷新阶段", systemImage: "arrow.clockwise")
                }
                .buttonStyle(CCSecondaryButtonStyle())
                .disabled(model.phase.isLoading)
            }
            CCBudgetStrip(aggregate: budgets.aggregate)

            CCCard {
                VStack(alignment: .leading, spacing: 13) {
                    HStack {
                        Text("阶段轨道").font(.system(size: 14, weight: .bold)).foregroundStyle(CCPalette.ink)
                        CCStatusBadge(text: "定义已读取 · 运行未接入", tone: .amber)
                        Spacer()
                        Text("单条视频共用一个 ¥10.00 预算池").font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                    }
                    CCStateContent(
                        phase: model.phase,
                        loadingText: "正在读取 N01–N19 工作流定义…",
                        retry: { Task { await model.load() } }
                    ) { stages in
                        if stages.isEmpty {
                            CCEmptyState(symbol: "point.3.connected.trianglepath.dotted", title: "后端尚未返回阶段定义", detail: "请刷新后重试。")
                        } else {
                            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8), count: 5), spacing: 8) {
                                ForEach(stages) { stage in
                                    VStack(alignment: .leading, spacing: 5) {
                                        Text(stage.code).font(.system(size: 10, weight: .bold, design: .rounded)).foregroundStyle(CCPalette.accent)
                                        Text(stage.name).font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.ink).lineLimit(2)
                                        Text(stage.layer).font(.system(size: 8)).foregroundStyle(CCPalette.faint).lineLimit(1)
                                    }
                                    .padding(10)
                                    .frame(maxWidth: .infinity, minHeight: 72, alignment: .topLeading)
                                    .background(CCPalette.surfaceSoft, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                                    .overlay(RoundedRectangle(cornerRadius: 10).stroke(CCPalette.line.opacity(0.8), lineWidth: 1))
                                }
                            }
                        }
                    }
                }
            }

            CCEmptyState(
                symbol: "play.circle",
                title: "M2：运行真实工作流",
                detail: "下一阶段将接入 WorkflowDefinition / WorkflowRun / StageTask、幂等重试、暂停恢复、人工审核点与真实 FFmpeg 渲染。当前不会伪造运行状态或产物。"
            )
        }
        .task { await model.load() }
    }
}
