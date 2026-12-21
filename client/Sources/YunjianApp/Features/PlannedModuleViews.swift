import SwiftUI
import YunjianCore

struct ProjectsView: View {
    @EnvironmentObject private var budgets: BudgetViewModel

    var body: some View {
        CCPageStack {
            CCPageTitle(title: "项目", subtitle: "租户隔离的项目、视频与版本库将在 M1 落地；M0 不展示旧版全局项目接口的数据。")
            CCBudgetStrip(aggregate: budgets.aggregate)
            CCStateContent(phase: budgets.phase, loadingText: "正在检查租户上下文…", retry: { Task { await budgets.load() } }) { _ in
                VStack(spacing: 14) {
                    CCEmptyState(
                        symbol: "film.stack",
                        title: "M1：项目库尚未开放",
                        detail: "下一里程碑将交付项目创建/编辑/删除/筛选、租户成员角色授权、视频创建时自动生成同一个 ¥10.00 硬上限预算账户。当前没有演示项目。"
                    )
                    HStack(spacing: 12) {
                        PlannedModuleCard(title: "项目与视频", detail: "归属当前租户，跨租户不可读写", symbol: "folder.fill", tint: CCPalette.accent)
                        PlannedModuleCard(title: "素材与版本", detail: "校验和、媒体探测、来源与版本", symbol: "square.stack.3d.up.fill", tint: CCPalette.green)
                        PlannedModuleCard(title: "访问控制", detail: "Owner / Admin / Reviewer / Creator / Operator", symbol: "person.badge.shield.checkmark.fill", tint: CCPalette.violet)
                    }
                }
            }
        }
    }
}

struct AssetsView: View {
    @EnvironmentObject private var budgets: BudgetViewModel

    var body: some View {
        CCPageStack {
            CCPageTitle(title: "素材资产", subtitle: "素材上传、本地对象存储、版本与授权状态由 M1 接入；授权不能由普通审核通过替代。")
            CCBudgetStrip(aggregate: budgets.aggregate)
            CCStateContent(phase: budgets.phase, loadingText: "正在检查租户上下文…", retry: { Task { await budgets.load() } }) { _ in
                VStack(spacing: 14) {
                    HStack(spacing: 12) {
                        assetLane("视频素材", "尚未登记", "film", CCPalette.accent)
                        assetLane("图片素材", "尚未登记", "photo", CCPalette.green)
                        assetLane("音频与音色", "尚未登记", "waveform", CCPalette.violet)
                        assetLane("品牌素材", "尚未登记", "paintpalette", CCPalette.amber)
                    }
                    CCEmptyState(
                        symbol: "photo.on.rectangle.angled",
                        title: "M1：素材与授权库尚未开放",
                        detail: "文档约束：二进制只经本地对象存储端口传输；额度按最坏用量预留；人像、音色与素材授权范围/到期/撤销必须在生产前可判定。当前不伪造素材记录。"
                    )
                }
            }
        }
    }

    private func assetLane(_ title: String, _ value: String, _ symbol: String, _ tint: Color) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Image(systemName: symbol).font(.system(size: 16, weight: .semibold)).foregroundStyle(tint)
                .frame(width: 36, height: 36).background(tint.opacity(0.10), in: RoundedRectangle(cornerRadius: 10))
            Text(title).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
            Text(value).font(.system(size: 10)).foregroundStyle(CCPalette.muted)
        }
        .padding(15)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color.white, in: RoundedRectangle(cornerRadius: 15, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 15).stroke(CCPalette.line, lineWidth: 1))
    }
}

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
