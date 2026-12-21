import SwiftUI
import YunjianCore

struct CapabilitiesView: View {
    @StateObject private var model: SystemStatusViewModel

    init(system: SystemRepository) {
        _model = StateObject(wrappedValue: SystemStatusViewModel(repository: system))
    }

    var body: some View {
        CCPageStack {
            HStack {
                CCPageTitle(title: "能力与连接", subtitle: "真实探测本机 M0 工具链与后端基础设施；不发起任何付费模型调用。")
                Spacer()
                Button {
                    Task { await model.load() }
                } label: {
                    Label("重新探测", systemImage: "arrow.clockwise")
                }
                .buttonStyle(CCSecondaryButtonStyle())
                .disabled(model.phase.isLoading)
            }

            CCStateContent(
                phase: model.phase,
                loadingText: "正在连接后端并探测本机工具…",
                retry: { Task { await model.load() } }
            ) { status in
                VStack(alignment: .leading, spacing: 17) {
                    HStack(spacing: 11) {
                        Image(systemName: status.status == "ok" ? "checkmark.shield.fill" : "exclamationmark.triangle.fill")
                            .font(.system(size: 19, weight: .semibold))
                            .foregroundStyle(status.status == "ok" ? CCPalette.green : CCPalette.amber)
                            .frame(width: 44, height: 44)
                            .background(status.status == "ok" ? CCPalette.greenWash : CCPalette.amberWash, in: RoundedRectangle(cornerRadius: 13))
                        VStack(alignment: .leading, spacing: 3) {
                            Text("后端 \(status.version) · \(status.environment)").font(.system(size: 14, weight: .bold)).foregroundStyle(CCPalette.ink)
                            Text("状态：\(status.status) · 付费 provider 调用开关：\(status.paidProviderCallsEnabled ? "开启" : "关闭")")
                                .font(.system(size: 11)).foregroundStyle(CCPalette.muted)
                        }
                        Spacer()
                        CCStatusBadge(text: "单视频硬上限 \(MoneyFormat.yuan(status.budgetHardCapFen))", tone: .blue)
                    }

                    LazyVGrid(columns: [GridItem(.flexible(), spacing: 12), GridItem(.flexible(), spacing: 12)], spacing: 11) {
                        capabilityRow("PostgreSQL + RLS", status.database == "ok" ? "可连接 · 租户策略生效" : "降级", symbol: "cylinder.split.1x2.fill", ok: status.database == "ok")
                        capabilityRow("Redis", status.redis == "ok" ? "可连接 · 限流/缓存" : "不可用", symbol: "bolt.horizontal.circle.fill", ok: status.redis == "ok")
                        capabilityRow("FFmpeg", status.ffmpegVersion ?? status.ffmpeg, symbol: "film.stack.fill", ok: status.ffmpeg == "available")
                        capabilityRow("Chromium", status.chromium, symbol: "globe", ok: status.chromium == "available")
                        capabilityRow("通义千问 / DashScope", providerText(status.dashscope), symbol: "text.bubble.fill", ok: false, tone: status.dashscope == "configured_not_tested" ? .amber : .neutral)
                        capabilityRow("MiniMax", providerText(status.minimax), symbol: "waveform.badge.mic", ok: false, tone: status.minimax == "configured_not_tested" ? .amber : .neutral)
                        capabilityRow("VoxCPM", "计划中的远程 GPU 阶段；未冒称本地模型已运行", symbol: "cpu.fill", ok: false, tone: .neutral)
                        capabilityRow("LongCat-Video", "计划中的远程 GPU 阶段；当前不提供本地模型推理", symbol: "sparkles.rectangle.stack.fill", ok: false, tone: .neutral)
                    }

                    VStack(alignment: .leading, spacing: 8) {
                        Text("M0 事实说明").font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                        ForEach(status.m0Notes, id: \.self) { note in
                            HStack(alignment: .top, spacing: 7) {
                                Circle().fill(CCPalette.sky).frame(width: 5, height: 5).padding(.top, 5)
                                Text(note).font(.system(size: 11)).foregroundStyle(CCPalette.muted).fixedSize(horizontal: false, vertical: true)
                            }
                        }
                    }
                }
                .padding(20)
                .background(Color.white, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
                .overlay(RoundedRectangle(cornerRadius: 18).stroke(CCPalette.line, lineWidth: 1))
            }

            CCMessageBanner(
                text: "M0 不需要 DashScope / MiniMax Key，也不调用付费接口。云 API 与九项目真实接入分别在 M3/M4 验收；即使已配置 Key，这里也只显示“已配置、未测试”。",
                tone: .blue
            )
        }
        .task { await model.load() }
    }

    private func providerText(_ value: String) -> String {
        switch value {
        case "configured_not_tested": "已检测到本地 Key · 未发起调用"
        case "not_configured": "未配置 · M3 接入"
        default: value
        }
    }

    private func capabilityRow(
        _ title: String, _ detail: String, symbol: String, ok: Bool, tone: CCStatusTone? = nil
    ) -> some View {
        let resolvedTone = tone ?? (ok ? .green : .amber)
        return HStack(spacing: 12) {
            Image(systemName: symbol)
                .font(.system(size: 15, weight: .semibold))
                .foregroundStyle(resolvedTone.foreground)
                .frame(width: 38, height: 38)
                .background(resolvedTone.background, in: RoundedRectangle(cornerRadius: 11, style: .continuous))
            VStack(alignment: .leading, spacing: 4) {
                Text(title).font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                Text(detail).font(.system(size: 10)).foregroundStyle(CCPalette.muted).lineLimit(2)
                    .help(detail)
            }
            Spacer(minLength: 0)
            CCStatusBadge(text: ok ? "可用" : (resolvedTone == .amber ? "待验证" : "未启用"), tone: resolvedTone)
        }
        .padding(13)
        .background(Color.white, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 14).stroke(CCPalette.line, lineWidth: 1))
    }
}
