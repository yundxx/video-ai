import SwiftUI
import YunjianCore

struct AnalyticsView: View {
    @EnvironmentObject private var budgets: BudgetViewModel

    var body: some View {
        CCPageStack {
            HStack {
                CCPageTitle(title: "数据复盘", subtitle: "从同一视频预算账户查看已花、预留、不确定与剩余；效果数据在 M5 回流。")
                Spacer()
                Button {
                    Task { await budgets.load() }
                } label: {
                    Label("刷新成本", systemImage: "arrow.clockwise")
                }
                .buttonStyle(CCSecondaryButtonStyle())
                .disabled(budgets.phase.isLoading)
            }
            CCHardCapHero(aggregate: budgets.aggregate)
            CCBudgetStrip(aggregate: budgets.aggregate)

            VStack(alignment: .leading, spacing: 5) {
                Text("按视频账户核对成本").font(.system(size: 15, weight: .bold)).foregroundStyle(CCPalette.ink)
                Text("当前为预算账户聚合与余额；按 stage_key / provider / attempt 的不可变流水已由后端保存，M2 起随真实调用展示。")
                    .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
            }

            CCStateContent(
                phase: budgets.phase,
                loadingText: "正在汇总租户成本…",
                retry: { Task { await budgets.load() } }
            ) { items in
                if items.isEmpty {
                    CCEmptyState(
                        symbol: "chart.xyaxis.line",
                        title: "暂无成本可复盘",
                        detail: "在总览创建预算账户后，这里会显示真实预算余额；实际结算金额只统计不可变账本中的 charge 流水。"
                    )
                } else {
                    VStack(spacing: 11) {
                        ForEach(items) { budget in BudgetAccountRow(budget: budget) }
                    }
                }
            }

            CCMessageBanner(
                text: "金额以整数分在 PostgreSQL 计算，前端只在显示时转换为两位小数；overage_fen 是供应商实际账单高于可用预算时的单列异常，不会放宽硬上限。",
                tone: .blue
            )
        }
    }
}
