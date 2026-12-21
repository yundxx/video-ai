import SwiftUI
import YunjianCore

struct TasksView: View {
    @EnvironmentObject private var budgets: BudgetViewModel

    var body: some View {
        CCPageStack {
            CCPageTitle(title: "任务中心", subtitle: "真实队列、租约、fencing 与回执将在 M2/M5 接入；付费阶段必须经预算网关预留后才能外呼。")
            CCBudgetStrip(aggregate: budgets.aggregate)
            CCStateContent(phase: budgets.phase, loadingText: "正在读取当前任务范围…", retry: { Task { await budgets.load() } }) { _ in
                VStack(spacing: 14) {
                    CCEmptyState(
                        symbol: "checklist",
                        title: "尚无真实工作流任务",
                        detail: "M0 已具备 TaskEnvelope 契约、outbox 事件和单租户 worker 雏形；M2 将接入 StageTask 状态机、失败重试、取消、人工等待与任务进度。不会用演示任务冒充实跑。"
                    )
                    HStack(spacing: 12) {
                        PlannedModuleCard(title: "状态机", detail: "queued / running / waiting_review / failed / succeeded / cancelled", symbol: "arrow.triangle.2.circlepath", tint: CCPalette.accent)
                        PlannedModuleCard(title: "任务租约", detail: "stage_key + input_revision + attempt + fencing", symbol: "key.horizontal.fill", tint: CCPalette.amber)
                        PlannedModuleCard(title: "成本可见", detail: "重试新建 hold，旧已计费继续留在同一账户", symbol: "yensign.circle.fill", tint: CCPalette.green)
                    }
                }
            }
        }
    }
}

struct ReviewsView: View {
    @EnvironmentObject private var budgets: BudgetViewModel

    var body: some View {
        CCPageStack {
            CCPageTitle(title: "审核台", subtitle: "N05 脚本、N10 毛片、N13 成片与 N15 发布前人工决策将在 M2 接入；决策绑定不可变版本。")
            CCBudgetStrip(aggregate: budgets.aggregate)
            CCStateContent(phase: budgets.phase, loadingText: "正在读取审核范围…", retry: { Task { await budgets.load() } }) { _ in
                VStack(spacing: 14) {
                    HStack(spacing: 11) {
                        reviewGate("N05", "脚本审核")
                        reviewGate("N10", "毛片质检")
                        reviewGate("N13", "成片质检")
                        reviewGate("N15", "发布前审片")
                    }
                    CCEmptyState(
                        symbol: "checkmark.seal",
                        title: "暂无待审版本",
                        detail: "审核退回会触发新版本与新预算检查，但不会重置同一视频的 ¥10.00 预算。M0 不提供虚假的批准或驳回按钮。"
                    )
                }
            }
        }
    }

    private func reviewGate(_ code: String, _ title: String) -> some View {
        HStack(spacing: 9) {
            Text(code).font(.system(size: 11, weight: .bold, design: .rounded)).foregroundStyle(CCPalette.accent)
                .frame(width: 36, height: 28).background(CCPalette.accentWash, in: RoundedRectangle(cornerRadius: 8))
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.system(size: 11, weight: .bold)).foregroundStyle(CCPalette.ink)
                Text("等待 M2 接入").font(.system(size: 9)).foregroundStyle(CCPalette.faint)
            }
            Spacer(minLength: 0)
        }
        .padding(11)
        .frame(maxWidth: .infinity)
        .background(Color.white, in: RoundedRectangle(cornerRadius: 13, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 13).stroke(CCPalette.line, lineWidth: 1))
    }
}

struct PublishingView: View {
    @EnvironmentObject private var budgets: BudgetViewModel

    var body: some View {
        CCPageStack {
            CCPageTitle(title: "发布计划", subtitle: "云端只保存发布计划与人工确认；本地 Agent 执行草稿并在最终公开投稿前停止（M5 / Dry-run）。")
            CCBudgetStrip(aggregate: budgets.aggregate)
            CCStateContent(phase: budgets.phase, loadingText: "正在读取发布计划范围…", retry: { Task { await budgets.load() } }) { _ in
                VStack(spacing: 14) {
                    CCEmptyState(
                        symbol: "paperplane",
                        title: "暂无发布计划",
                        detail: "M0 不向任何公开平台投稿，也不持有平台 Cookie 或浏览器会话。M5 才会在本地 Mac Agent 与测试账号上走真实本地草稿流程。"
                    )
                    HStack(spacing: 12) {
                        PlannedModuleCard(title: "人工确认", detail: "不可变发布包先确认，再允许投递", symbol: "hand.raised.fill", tint: CCPalette.accent)
                        PlannedModuleCard(title: "本地草稿", detail: "麦田管理 / Chrome 发布器停在最终发布前", symbol: "desktopcomputer", tint: CCPalette.green)
                        PlannedModuleCard(title: "回执与未知", detail: "超时进入 unknown_result，查询后再处理", symbol: "doc.text.magnifyingglass", tint: CCPalette.amber)
                    }
                }
            }
        }
    }
}

struct PlannedModuleCard: View {
    let title: String
    let detail: String
    let symbol: String
    let tint: Color

    var body: some View {
        HStack(alignment: .top, spacing: 11) {
            Image(systemName: symbol).font(.system(size: 14, weight: .semibold)).foregroundStyle(tint)
                .frame(width: 34, height: 34).background(tint.opacity(0.10), in: RoundedRectangle(cornerRadius: 10))
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                Text(detail).font(.system(size: 10)).foregroundStyle(CCPalette.muted).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
        }
        .padding(13)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.white, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 14).stroke(CCPalette.line, lineWidth: 1))
    }
}
