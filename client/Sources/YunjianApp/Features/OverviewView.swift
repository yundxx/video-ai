import SwiftUI
import YunjianCore

struct OverviewView: View {
    let profile: MeDTO
    let onNavigate: (AppSection) -> Void
    @EnvironmentObject private var budgets: BudgetViewModel
    @EnvironmentObject private var workspace: WorkspaceViewModel

    var body: some View {
        CCPageStack {
            HStack(alignment: .center, spacing: 14) {
                VStack(alignment: .leading, spacing: 5) {
                    Text("\(greeting)，\(profile.user.displayName)")
                        .font(.system(size: 25, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("这里是 \(profile.tenant.name) 的真实预算与工程底座状态。")
                        .font(.system(size: 12)).foregroundStyle(CCPalette.muted)
                }
                Spacer()
                Button {
                    Task { await budgets.load() }
                } label: {
                    Label("刷新预算", systemImage: "arrow.clockwise")
                }
                .buttonStyle(CCSecondaryButtonStyle())
                .disabled(budgets.phase.isLoading)
                Button {
                    Task { await budgets.createBudget() }
                } label: {
                    Label("新建视频预算", systemImage: "plus")
                }
                .buttonStyle(CCPrimaryButtonStyle())
                .disabled(budgets.isCreating)
            }

            CCHardCapHero(aggregate: budgets.aggregate)

            HStack(spacing: 13) {
                CCMetricCard(
                    title: "已花", value: MoneyFormat.yuan(budgets.aggregate.spentFen),
                    note: "已结算的 charge 流水合计",
                    symbol: "yensign.circle.fill", tint: CCPalette.accent, wash: CCPalette.accentWash
                )
                CCMetricCard(
                    title: "预留", value: MoneyFormat.yuan(budgets.aggregate.reservedFen),
                    note: "已授权但尚未结算，不能再次使用",
                    symbol: "lock.fill", tint: CCPalette.sky, wash: CCPalette.skyWash
                )
                CCMetricCard(
                    title: "不确定", value: MoneyFormat.yuan(budgets.aggregate.uncertainFen),
                    note: "超时或无回执，核对前保持占用",
                    symbol: "questionmark.circle.fill", tint: CCPalette.amber, wash: CCPalette.amberWash
                )
                CCMetricCard(
                    title: "账户剩余", value: MoneyFormat.yuan(budgets.aggregate.remainingFen),
                    note: budgets.aggregate.budgetCount == 0 ? "尚无预算账户" : "仅当前可见视频账户合计",
                    symbol: "checkmark.shield.fill", tint: CCPalette.green, wash: CCPalette.greenWash
                )
            }

            CCBudgetStrip(aggregate: budgets.aggregate)
            workspaceSummary

            if let message = budgets.actionMessage {
                CCMessageBanner(text: message, tone: message.contains("已创建") ? .green : .red)
            }

            HStack {
                VStack(alignment: .leading, spacing: 3) {
                    Text("视频预算账户").font(.system(size: 15, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("从 N01 创建到最终交付，失败重试与退回重做都继续使用同一个账户。")
                        .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                }
                Spacer()
                Text("共 \(budgets.aggregate.budgetCount) 条").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
            }

            CCStateContent(
                phase: budgets.phase,
                loadingText: "正在读取租户预算摘要…",
                retry: { Task { await budgets.load() } }
            ) { items in
                if items.isEmpty {
                    CCEmptyState(
                        symbol: "banknote",
                        title: "还没有视频预算账户",
                        detail: "可先创建预算账户验证后端闭环：上限固定不超过 ¥10.00；在“项目”中新建视频时也会在同一事务中自动建立账户。",
                        actionTitle: "创建首个预算账户",
                        action: { Task { await budgets.createBudget() } },
                        isBusy: budgets.isCreating
                    )
                } else {
                    VStack(spacing: 11) {
                        ForEach(items) { budget in
                            BudgetAccountRow(budget: budget)
                        }
                    }
                }
            }

            VStack(alignment: .leading, spacing: 10) {
                Text("接下来").font(.system(size: 15, weight: .bold)).foregroundStyle(CCPalette.ink)
                HStack(spacing: 13) {
                    quickLink(
                        "项目库", "M1 · 创建项目与登记素材", "film.stack", CCPalette.accent, CCPalette.accentWash, .projects
                    )
                    quickLink(
                        "素材与授权", "M1 · 版本、授权范围与到期", "photo.on.rectangle.angled", CCPalette.green, CCPalette.greenWash, .assets
                    )
                    quickLink(
                        "创作工作流", "N01–N19 · 19 个真实阶段", "point.3.connected.trianglepath.dotted", CCPalette.violet, CCPalette.violetWash, .workflows
                    )
                }
            }
        }
    }

    private var greeting: String {
        let hour = Calendar.current.component(.hour, from: Date())
        switch hour {
        case 5..<12: return "上午好"
        case 12..<18: return "下午好"
        default: return "晚上好"
        }
    }

    @ViewBuilder
    private var workspaceSummary: some View {
        CCCard(padding: 15) {
            if let overview = workspace.overview {
                HStack(spacing: 18) {
                    VStack(alignment: .leading, spacing: 3) {
                        Text("工作空间实时概况").font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                        Text("来自 PostgreSQL RLS 作用域的真实项目数据").font(.system(size: 9)).foregroundStyle(CCPalette.muted)
                    }
                    Spacer()
                    summaryMetric("进行中项目", overview.projects.active, "folder.fill", CCPalette.accent)
                    summaryMetric("进行中视频", overview.videos.active, "film.fill", CCPalette.violet)
                    summaryMetric("生效素材", overview.assets.active, "photo.fill", CCPalette.green)
                    summaryMetric("有效授权", overview.activeAuthorizations, "checkmark.seal.fill", CCPalette.amber)
                    Button { onNavigate(.projects) } label: { Label("进入项目库", systemImage: "arrow.right") }
                        .buttonStyle(CCSecondaryButtonStyle())
                }
            } else if let error = workspace.overviewError {
                CCMessageBanner(text: "工作空间概况加载失败：\(error)", tone: .red)
            } else {
                HStack(spacing: 9) {
                    ProgressView().controlSize(.small)
                    Text("正在读取项目、视频、素材与授权概况…").font(.system(size: 11)).foregroundStyle(CCPalette.muted)
                }
            }
        }
    }

    private func summaryMetric(_ title: String, _ value: Int, _ symbol: String, _ tint: Color) -> some View {
        HStack(spacing: 8) {
            Image(systemName: symbol).font(.system(size: 11, weight: .semibold)).foregroundStyle(tint)
                .frame(width: 28, height: 28).background(tint.opacity(0.10), in: RoundedRectangle(cornerRadius: 8))
            VStack(alignment: .leading, spacing: 1) {
                Text("\(value)").font(.system(size: 16, weight: .bold, design: .rounded)).foregroundStyle(CCPalette.ink)
                Text(title).font(.system(size: 9)).foregroundStyle(CCPalette.muted)
            }
        }
    }

    private func quickLink(
        _ title: String, _ detail: String, _ symbol: String, _ tint: Color, _ wash: Color, _ target: AppSection
    ) -> some View {
        Button { onNavigate(target) } label: {
            HStack(spacing: 11) {
                Image(systemName: symbol)
                    .font(.system(size: 14, weight: .semibold)).foregroundStyle(tint)
                    .frame(width: 36, height: 36).background(wash, in: RoundedRectangle(cornerRadius: 10))
                VStack(alignment: .leading, spacing: 3) {
                    Text(title).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text(detail).font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                }
                Spacer(minLength: 0)
                Image(systemName: "arrow.up.right").font(.system(size: 9, weight: .bold)).foregroundStyle(CCPalette.faint)
            }
            .padding(13)
            .frame(maxWidth: .infinity)
            .background(Color.white, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(CCPalette.line, lineWidth: 1))
        }
        .buttonStyle(.plain)
    }
}

struct BudgetAccountRow: View {
    let budget: BudgetSummaryDTO

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 11) {
                Image(systemName: "film.fill")
                    .font(.system(size: 13, weight: .semibold)).foregroundStyle(CCPalette.accent)
                    .frame(width: 35, height: 35).background(CCPalette.accentWash, in: RoundedRectangle(cornerRadius: 10))
                VStack(alignment: .leading, spacing: 3) {
                    Text("视频 \(String(budget.videoId.prefix(13)))\(budget.videoId.count > 13 ? "…" : "")")
                        .font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("预算 ID \(String(budget.id.prefix(8)))… · 每账户硬上限 ¥10.00 · 本账户上限 \(MoneyFormat.yuan(budget.limitFen))")
                        .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                }
                Spacer()
                CCStatusBadge(text: statusTitle, tone: statusTone)
                if budget.billingException {
                    CCStatusBadge(text: "BillingException", tone: .red)
                }
            }
            HStack(spacing: 18) {
                amount("已花", budget.spentFen, CCPalette.ink)
                amount("预留", budget.reservedFen, CCPalette.accent)
                amount("不确定", budget.uncertainFen, CCPalette.amber)
                amount("剩余", budget.remainingFen, CCPalette.green)
                if budget.overageFen > 0 { amount("超预留异常", budget.overageFen, CCPalette.red) }
                Spacer()
                Text("实际账单 \(MoneyFormat.yuan(budget.totalBilledFen))").font(.system(size: 10, weight: .medium)).foregroundStyle(CCPalette.muted)
            }
            GeometryReader { geometry in
                ZStack(alignment: .leading) {
                    Capsule().fill(CCPalette.canvas)
                    Capsule().fill(statusTone == .red || statusTone == .amber ? statusTone.foreground.opacity(0.75) : CCPalette.accent)
                        .frame(width: geometry.size.width * usageRatio)
                }
            }
            .frame(height: 5)
            if budget.billingException, let reason = budget.billingExceptionReason {
                Text("已阻断后续付费调用：\(reason)").font(.system(size: 10, weight: .medium)).foregroundStyle(CCPalette.red)
            }
        }
        .padding(15)
        .background(Color.white, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 16).stroke(CCPalette.line, lineWidth: 1))
    }

    private var usageRatio: Double {
        guard budget.limitFen > 0 else { return 0 }
        return min(1, Double(budget.committedFen) / Double(budget.limitFen))
    }

    private var statusTitle: String {
        switch budget.status {
        case "active": "可用"
        case "exhausted": "额度已占满"
        case "budget_blocked": "已阻断"
        case "closed": "已关闭"
        default: budget.status
        }
    }

    private var statusTone: CCStatusTone {
        switch budget.status {
        case "active": .green
        case "exhausted": .amber
        case "budget_blocked": .red
        default: .neutral
        }
    }

    private func amount(_ title: String, _ fen: Int, _ color: Color) -> some View {
        HStack(spacing: 4) {
            Text(title).font(.system(size: 10)).foregroundStyle(CCPalette.muted)
            Text(MoneyFormat.yuan(fen)).font(.system(size: 11, weight: .bold, design: .rounded)).foregroundStyle(color)
        }
    }
}
