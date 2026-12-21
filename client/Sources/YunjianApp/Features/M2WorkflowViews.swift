import SwiftUI
import YunjianCore

struct TasksView: View {
    @EnvironmentObject private var workflow: WorkflowViewModel
    @EnvironmentObject private var budgets: BudgetViewModel
    var body: some View {
        CCPageStack {
            HStack {
                CCPageTitle(title: "任务中心", subtitle: "PostgreSQL 租约任务、attempt、fencing 与不可变产物；由独立 worker 真实执行。")
                Spacer()
                Button { Task { await workflow.refreshSelected(); await workflow.reload() } } label: { Label("刷新任务", systemImage: "arrow.clockwise") }.buttonStyle(CCSecondaryButtonStyle())
            }
            CCBudgetStrip(aggregate: budgets.aggregate)
            if let error = workflow.errorMessage { CCMessageBanner(text: error, tone: .red) }
            if let run = workflow.selectedRun {
                CCCard(padding: 14) {
                    HStack {
                        VStack(alignment: .leading, spacing: 3) {
                            Text(run.title).font(.system(size: 15, weight: .bold)).foregroundStyle(CCPalette.ink)
                            Text("run \(run.id) · revision \(run.currentRevision) · \(run.status)").font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.muted)
                        }
                        Spacer()
                        Button("刷新此运行") { Task { await workflow.refreshSelected() } }.buttonStyle(CCSecondaryButtonStyle())
                    }
                }
                VStack(spacing: 7) {
                    ForEach(run.tasks) { task in
                        HStack(spacing: 10) {
                            Text(task.stageCode).font(.system(size: 11, weight: .bold, design: .rounded)).foregroundStyle(CCPalette.accent).frame(width: 38)
                            Text(task.stageName).font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.ink)
                            Spacer()
                            Text("输入版本 \(task.inputRevision) · attempt \(task.attempt)/\(task.maxAttempts) · \(task.status)").font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.muted)
                            CCStatusBadge(text: task.status, tone: task.status == "succeeded" ? .green : (["failed", "blocked", "cancelled"].contains(task.status) ? .red : .amber))
                        }.padding(11).background(Color.white, in: RoundedRectangle(cornerRadius: 11)).overlay(RoundedRectangle(cornerRadius: 11).stroke(CCPalette.line, lineWidth: 1))
                    }
                }
            } else {
                CCEmptyState(symbol: "checklist", title: "请在“创作工作流”选择或启动运行", detail: "任务中心展示该运行当前 revision 的 N01–N19 StageTask。")
            }
        }
    }
}

struct ReviewsView: View {
    let profile: MeDTO
    @EnvironmentObject private var workflow: WorkflowViewModel
    @EnvironmentObject private var budgets: BudgetViewModel
    @State private var rejecting: WorkflowTaskDTO?
    @State private var rejectReason = ""
    private var canReview: Bool { ["owner", "admin", "reviewer"].contains(profile.role) }

    var body: some View {
        CCPageStack {
            HStack {
                CCPageTitle(title: "审核台", subtitle: "批准绑定确切 revision 与产物；退回需理由并创建新 revision，旧批准失效且预算账户不重置。")
                Spacer()
                Button { Task { await workflow.reload() } } label: { Label("刷新待审", systemImage: "arrow.clockwise") }.buttonStyle(CCSecondaryButtonStyle())
            }
            CCBudgetStrip(aggregate: budgets.aggregate)
            if let message = workflow.message { CCMessageBanner(text: message, tone: .green) }
            if let error = workflow.errorMessage { CCMessageBanner(text: error, tone: .red) }
            if !canReview { CCMessageBanner(text: "当前角色为 \(RoleTitle.display(profile.role))，审核台只读。", tone: .blue) }
            if workflow.pendingReviews.isEmpty {
                CCEmptyState(symbol: "checkmark.seal", title: "暂无等待人工审核的任务", detail: "在“创作工作流”启动运行并由 worker 推进到 N05/N10/N13/N15。")
            } else {
                VStack(spacing: 10) {
                    ForEach(workflow.pendingReviews) { task in
                        CCCard(padding: 14) {
                            VStack(alignment: .leading, spacing: 9) {
                                HStack {
                                    CCStatusBadge(text: task.stageCode, tone: .amber)
                                    VStack(alignment: .leading, spacing: 2) {
                                        Text("\(task.runTitle ?? "运行") · \(task.stageName)").font(.system(size: 13, weight: .bold)).foregroundStyle(CCPalette.ink)
                                        Text("task \(task.id) · revision \(task.inputRevision) · attempt \(task.attempt)").font(.system(size: 8, design: .monospaced)).foregroundStyle(CCPalette.muted)
                                    }
                                    Spacer()
                                    if canReview {
                                        Button { Task { _ = await workflow.approve(task, artifactId: nil) } } label: { Label("批准", systemImage: "checkmark.seal.fill") }.buttonStyle(CCPrimaryButtonStyle()).disabled(workflow.isBusy)
                                        Button("退回") { rejecting = task; rejectReason = "" }.buttonStyle(CCSecondaryButtonStyle()).disabled(workflow.isBusy)
                                    }
                                }
                                if let artifactId = task.outputJson["artifact_id"], case .string(let id) = artifactId {
                                    Text("绑定产物：\(id)").font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.accent).textSelection(.enabled)
                                }
                            }
                        }
                    }
                }
            }
        }
        .task { await workflow.reload() }
        .sheet(item: $rejecting) { task in
            VStack(alignment: .leading, spacing: 14) {
                Text("退回 \(task.stageCode) · \(task.stageName)").font(.system(size: 18, weight: .bold)).foregroundStyle(CCPalette.ink)
                Text("退回会创建新的不可变 revision，旧批准失效；同一视频预算不重置。").font(.system(size: 11)).foregroundStyle(CCPalette.muted)
                TextField("退回原因（必填）", text: $rejectReason).textFieldStyle(.roundedBorder)
                HStack {
                    Spacer()
                    Button("取消") { rejecting = nil }.buttonStyle(CCSecondaryButtonStyle())
                    Button("确认退回并创建新 revision") {
                        let reason = rejectReason.trimmingCharacters(in: .whitespacesAndNewlines)
                        guard !reason.isEmpty else { return }
                        Task {
                            if await workflow.reject(task, reason: reason) { rejecting = nil }
                        }
                    }.buttonStyle(CCPrimaryButtonStyle()).disabled(rejectReason.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || workflow.isBusy)
                }
            }.padding(24).frame(width: 500).background(CCPalette.canvas).preferredColorScheme(.light)
        }
    }
}
