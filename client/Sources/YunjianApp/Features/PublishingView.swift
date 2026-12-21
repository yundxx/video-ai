import AppKit
import CryptoKit
import SwiftUI
import UniformTypeIdentifiers
import YunjianCore

struct PublishingView: View {
    let profile: MeDTO
    @EnvironmentObject private var budgets: BudgetViewModel
    @EnvironmentObject private var workflow: WorkflowViewModel
    @EnvironmentObject private var publishing: PublishingViewModel
    @State private var runId = ""
    @State private var title = "M2 Dry-run 发布"
    @State private var detail = "本机确定性模拟；不访问平台"
    @State private var platform = "douyin_dry_run"
    @State private var schedule = "2026-12-23T10:00:00+08:00"
    @State private var editTitle = ""
    @State private var editDetail = ""
    @State private var editSchedule = ""
    @State private var showCreate = false
    @State private var exportMessage: String?
    private let platforms = ["dry_run", "douyin_dry_run", "xiaohongshu_dry_run", "bilibili_dry_run"]
    private var succeededRuns: [WorkflowRunDTO] { workflow.runs.filter { $0.status == "succeeded" } }

    var body: some View {
        CCPageStack {
            HStack {
                CCPageTitle(title: "发布计划 · Dry-run", subtitle: "排期 → 不可变发布包 → 人工确认 → 确定性回执。零网络、零浏览器、零公开发布；Owner/Admin/Creator 管理自己项目。")
                Spacer()
                Button { Task { await publishing.reload() } } label: { Label("刷新计划", systemImage: "arrow.clockwise") }.buttonStyle(CCSecondaryButtonStyle())
                Button { Task { await workflow.reload() } } label: { Label("刷新成片运行", systemImage: "arrow.triangle.2.circlepath") }.buttonStyle(CCSecondaryButtonStyle())
            }
            CCBudgetStrip(aggregate: budgets.aggregate)
            if let m = publishing.message { CCMessageBanner(text: m, tone: .green) }
            if let e = publishing.errorMessage ?? workflow.errorMessage { CCMessageBanner(text: e, tone: .red) }
            if let m = exportMessage { CCMessageBanner(text: m, tone: .blue) }
            HStack(alignment: .top, spacing: 14) {
                VStack(alignment: .leading, spacing: 9) {
                    HStack {
                        Text("计划 · \(publishing.plans.count)").font(.system(size: 13, weight: .bold)).foregroundStyle(CCPalette.ink)
                        Spacer()
                        if ["owner", "admin", "creator"].contains(profile.role) {
                            Button { showCreate = true } label: { Label("新建计划", systemImage: "plus") }.buttonStyle(CCPrimaryButtonStyle()).disabled(succeededRuns.isEmpty)
                        }
                    }
                    if publishing.plans.isEmpty { CCEmptyState(symbol: "paperplane", title: "暂无发布计划", detail: "需要先有 succeeded 且含 video_final 的工作流运行。") }
                    ForEach(publishing.plans) { plan in
                        Button { Task { await publishing.select(plan.id) } } label: {
                            VStack(alignment: .leading, spacing: 5) {
                                HStack { Text(plan.title).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink).lineLimit(1); Spacer(); CCStatusBadge(text: plan.status, tone: tone(plan.status)) }
                                Text("\(plan.platform) · v\(plan.version) · \(plan.scheduledAt ?? "无排期")").font(.system(size: 9)).foregroundStyle(CCPalette.muted)
                                if let sha = plan.packageSha256 { Text("包 SHA \(sha.prefix(16))…").font(.system(size: 8, design: .monospaced)).foregroundStyle(CCPalette.accent) }
                            }.padding(11).frame(maxWidth: .infinity, alignment: .leading)
                            .background(publishing.selected?.id == plan.id ? CCPalette.accentWash : Color.white, in: RoundedRectangle(cornerRadius: 12))
                            .overlay(RoundedRectangle(cornerRadius: 12).stroke(CCPalette.line, lineWidth: 1))
                        }.buttonStyle(.plain)
                    }
                }.frame(width: 320)
                detailPanel.frame(maxWidth: .infinity)
            }
        }
        .task { await publishing.reload(); await workflow.reload() }
        .sheet(isPresented: $showCreate) { createSheet }
    }

    private var createSheet: some View {
        VStack(alignment: .leading, spacing: 13) {
            Text("新建 Dry-run 发布计划").font(.system(size: 18, weight: .bold)).foregroundStyle(CCPalette.ink)
            Picker("已成功运行", selection: $runId) {
                Text("选择含成片的运行").tag("")
                ForEach(succeededRuns) { run in Text("\(run.title) · v\(run.definitionVersion)").tag(run.id) }
            }.labelsHidden().frame(width: 420)
            TextField("发布标题", text: $title).textFieldStyle(.roundedBorder)
            TextField("发布说明", text: $detail).textFieldStyle(.roundedBorder)
            Picker("模拟平台", selection: $platform) { ForEach(platforms, id: \.self) { Text($0).tag($0) } }.labelsHidden().frame(width: 240)
            TextField("排期 ISO8601（可留空）", text: $schedule).textFieldStyle(.roundedBorder)
            HStack { Spacer(); Button("取消") { showCreate = false }.buttonStyle(CCSecondaryButtonStyle()); Button("创建计划") {
                let clean = title.trimmingCharacters(in: .whitespacesAndNewlines)
                guard !runId.isEmpty, !clean.isEmpty else { return }
                Task { if await publishing.create(runId: runId, title: clean, description: detail, platform: platform, scheduledAt: schedule.isEmpty ? nil : schedule) { showCreate = false } }
            }.buttonStyle(CCPrimaryButtonStyle()).disabled(runId.isEmpty || title.isEmpty || publishing.isBusy) }
        }.padding(24).frame(width: 540).background(CCPalette.canvas).preferredColorScheme(.light)
    }

    @ViewBuilder
    private var detailPanel: some View {
        if let plan = publishing.selected {
            VStack(alignment: .leading, spacing: 12) {
                CCCard(padding: 14) {
                    VStack(alignment: .leading, spacing: 8) {
                        HStack { Text(plan.title).font(.system(size: 17, weight: .bold)).foregroundStyle(CCPalette.ink); Spacer(); CCStatusBadge(text: plan.status, tone: tone(plan.status)) }
                        Text("计划 \(plan.id) · 版本 \(plan.version) · 运行 \(plan.runId)").font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.muted).textSelection(.enabled)
                        Text(plan.description.isEmpty ? "无说明" : plan.description).font(.system(size: 11)).foregroundStyle(CCPalette.muted)
                        Text("平台 \(plan.platform) · 排期 \(plan.scheduledAt ?? "未排期")").font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.ink)
                    }
                }
                CCCard(padding: 14) {
                    VStack(alignment: .leading, spacing: 9) {
                        Text("1 · 计划内容（打包前可编辑）").font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                        TextField("标题", text: $editTitle).textFieldStyle(.roundedBorder)
                        TextField("说明", text: $editDetail).textFieldStyle(.roundedBorder)
                        TextField("排期 ISO8601", text: $editSchedule).textFieldStyle(.roundedBorder)
                        HStack {
                            Button("保存修改") {
                                Task { _ = await publishing.update(plan, title: editTitle, description: editDetail, platform: plan.platform, scheduledAt: editSchedule.isEmpty ? nil : editSchedule) }
                            }.buttonStyle(CCSecondaryButtonStyle()).disabled(["draft", "scheduled"].contains(plan.status) == false || publishing.isBusy)
                            Button("2 · 生成不可变发布包") { Task { await publishing.makePackage(plan) } }.buttonStyle(CCPrimaryButtonStyle()).disabled(["draft", "scheduled"].contains(plan.status) == false || publishing.isBusy)
                        }
                    }
                }
                CCCard(padding: 14) {
                    VStack(alignment: .leading, spacing: 9) {
                        Text("3 · 人工确认 Dry-run").font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                        Text("确认后不会启动浏览器或访问平台；模拟结果固定写入不可变回执。").font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                        HStack {
                            Button("模拟成功") { Task { await publishing.confirm(plan, simulate: "succeeded") } }.buttonStyle(CCPrimaryButtonStyle())
                            Button("模拟失败") { Task { await publishing.confirm(plan, simulate: "failed") } }.buttonStyle(CCSecondaryButtonStyle())
                            Button("模拟未知") { Task { await publishing.confirm(plan, simulate: "unknown") } }.buttonStyle(CCSecondaryButtonStyle())
                        }.disabled(plan.status != "ready" || publishing.isBusy)
                        if let package = plan.package {
                            Text("发布包 \(package.id) · SHA-256 \(package.packageSha256)").font(.system(size: 9, design: .monospaced)).foregroundStyle(CCPalette.accent).textSelection(.enabled)
                            Text("成片产物 \(package.artifactId) · manifest external_network=false, public_publish=false").font(.system(size: 9)).foregroundStyle(CCPalette.muted)
                        }
                        if let receipts = plan.receipts, !receipts.isEmpty {
                            ForEach(receipts) { receipt in
                                VStack(alignment: .leading, spacing: 3) {
                                    HStack { CCStatusBadge(text: receipt.outcome, tone: tone(receipt.outcome)); Text("回执 \(receipt.attemptNo) · \(receipt.createdAt)").font(.system(size: 9)).foregroundStyle(CCPalette.muted) }
                                    Text(String(describing: receipt.receiptJson)).font(.system(size: 8, design: .monospaced)).foregroundStyle(CCPalette.ink).textSelection(.enabled)
                                }.padding(9).background(CCPalette.surfaceSoft, in: RoundedRectangle(cornerRadius: 9))
                            }
                        }
                    }
                }
                CCCard(padding: 14) {
                    HStack {
                        VStack(alignment: .leading, spacing: 3) { Text("成片原生导出").font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink); Text("仅 succeeded 且有 video_final 时可用；鉴权下载 → SHA-256 校验 → NSSavePanel 保存副本。").font(.system(size: 10)).foregroundStyle(CCPalette.muted) }
                        Spacer()
                        Button { Task { await exportFinal(plan) } } label: { Label("校验并另存成片…", systemImage: "square.and.arrow.down") }.buttonStyle(CCPrimaryButtonStyle()).disabled(plan.status != "succeeded" || publishing.isBusy)
                    }
                }
            }
            .onAppear { loadFields(plan) }
            .onChange(of: plan.id) { _, _ in loadFields(plan) }
        } else { CCEmptyState(symbol: "doc.text.magnifyingglass", title: "选择一个发布计划", detail: "管理排期、不可变包、确认与回执。") }
    }

    private func loadFields(_ plan: PublishPlanDTO) {
        editTitle = plan.title; editDetail = plan.description; editSchedule = plan.scheduledAt ?? ""
    }
    private func tone(_ s: String) -> CCStatusTone {
        ["succeeded", "approved"].contains(s) ? .green : (["failed", "unknown", "cancelled"].contains(s) ? .red : (["ready", "scheduled"].contains(s) ? .blue : .amber))
    }

    @MainActor
    private func exportFinal(_ plan: PublishPlanDTO) async {
        guard let run = try? await workflow.repository.getRun(plan.runId), let artifact = run.artifacts.last(where: { $0.kind == "video_final" }) else { exportMessage = "未找到最终成片产物"; return }
        do {
            let url = try await workflow.repository.downloadArtifact(artifact)
            let digest = try sha256File(url)
            guard digest == artifact.sha256 else { exportMessage = "导出校验失败：下载文件 SHA-256 与不可变产物不一致"; return }
            let panel = NSSavePanel()
            panel.allowedContentTypes = [.mpeg4Movie]
            panel.nameFieldStringValue = "\(plan.title.replacingOccurrences(of: "/", with: "_")).mp4"
            panel.title = "保存经校验的成片副本（Dry-run）"
            guard panel.runModal() == .OK, let destination = panel.url else { exportMessage = "已取消保存"; return }
            try? FileManager.default.removeItem(at: destination)
            try FileManager.default.copyItem(at: url, to: destination)
            exportMessage = "成片副本已保存并校验 SHA-256 \(digest.prefix(12))…；发布仍为 Dry-run，未上传外部平台。"
        } catch { exportMessage = "导出失败：\(error.localizedDescription)" }
    }
    private func sha256File(_ url: URL) throws -> String {
        let handle = try FileHandle(forReadingFrom: url); defer { try? handle.close() }
        var hasher = SHA256()
        while let chunk = try handle.read(upToCount: 1024 * 1024), !chunk.isEmpty { hasher.update(data: chunk) }
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }
}
