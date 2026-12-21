import SwiftUI
import YunjianCore

enum CCPalette {
    static let canvas = Color(red: 0.957, green: 0.973, blue: 0.996)
    static let surface = Color.white
    static let surfaceSoft = Color(red: 0.975, green: 0.986, blue: 1.0)
    static let ink = Color(red: 0.078, green: 0.137, blue: 0.235)
    static let muted = Color(red: 0.376, green: 0.463, blue: 0.592)
    static let faint = Color(red: 0.557, green: 0.635, blue: 0.741)
    static let line = Color(red: 0.867, green: 0.910, blue: 0.965)
    static let accent = Color(red: 0.145, green: 0.388, blue: 0.922)
    static let sky = Color(red: 0.322, green: 0.655, blue: 1.0)
    static let accentWash = Color(red: 0.918, green: 0.957, blue: 1.0)
    static let skyWash = Color(red: 0.886, green: 0.963, blue: 1.0)
    static let green = Color(red: 0.071, green: 0.518, blue: 0.365)
    static let greenWash = Color(red: 0.900, green: 0.973, blue: 0.941)
    static let amber = Color(red: 0.651, green: 0.408, blue: 0.055)
    static let amberWash = Color(red: 1.0, green: 0.957, blue: 0.863)
    static let red = Color(red: 0.737, green: 0.224, blue: 0.275)
    static let redWash = Color(red: 1.0, green: 0.937, blue: 0.945)
    static let violet = Color(red: 0.420, green: 0.337, blue: 0.824)
    static let violetWash = Color(red: 0.945, green: 0.937, blue: 0.996)
}

extension Color {
    init(hex: UInt32, opacity: Double = 1) {
        self.init(
            .sRGB,
            red: Double((hex >> 16) & 0xff) / 255,
            green: Double((hex >> 8) & 0xff) / 255,
            blue: Double(hex & 0xff) / 255,
            opacity: opacity
        )
    }
}

struct CCCard<Content: View>: View {
    private let padding: CGFloat
    private let content: Content

    init(padding: CGFloat = 18, @ViewBuilder content: () -> Content) {
        self.padding = padding
        self.content = content()
    }

    var body: some View {
        content
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(CCPalette.surface, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 18, style: .continuous)
                    .stroke(CCPalette.line.opacity(0.9), lineWidth: 1)
            )
            .shadow(color: Color(hex: 0x2856A6, opacity: 0.055), radius: 18, x: 0, y: 8)
    }
}

struct CCPrimaryButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12, weight: .semibold))
            .foregroundStyle(.white)
            .padding(.horizontal, 15)
            .frame(minHeight: 36)
            .background(
                LinearGradient(colors: [CCPalette.accent, Color(hex: 0x2A78F0)], startPoint: .topLeading, endPoint: .bottomTrailing),
                in: RoundedRectangle(cornerRadius: 10, style: .continuous)
            )
            .opacity(isEnabled ? (configuration.isPressed ? 0.82 : 1) : 0.42)
            .scaleEffect(configuration.isPressed ? 0.985 : 1)
    }
}

struct CCSecondaryButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 12, weight: .semibold))
            .foregroundStyle(CCPalette.accent)
            .padding(.horizontal, 14)
            .frame(minHeight: 36)
            .background(CCPalette.accentWash, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 10, style: .continuous).stroke(CCPalette.sky.opacity(0.25), lineWidth: 1))
            .opacity(isEnabled ? (configuration.isPressed ? 0.75 : 1) : 0.42)
    }
}

enum CCStatusTone {
    case blue, green, amber, red, neutral, violet

    var foreground: Color {
        switch self {
        case .blue: CCPalette.accent
        case .green: CCPalette.green
        case .amber: CCPalette.amber
        case .red: CCPalette.red
        case .neutral: CCPalette.muted
        case .violet: CCPalette.violet
        }
    }

    var background: Color {
        switch self {
        case .blue: CCPalette.accentWash
        case .green: CCPalette.greenWash
        case .amber: CCPalette.amberWash
        case .red: CCPalette.redWash
        case .neutral: CCPalette.canvas
        case .violet: CCPalette.violetWash
        }
    }
}

struct CCStatusBadge: View {
    let text: String
    let tone: CCStatusTone

    var body: some View {
        HStack(spacing: 5) {
            Circle().fill(tone.foreground).frame(width: 5, height: 5)
            Text(text).font(.system(size: 10, weight: .semibold)).foregroundStyle(tone.foreground)
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 5)
        .background(tone.background, in: Capsule())
        .fixedSize()
    }
}

struct CCPageTitle: View {
    let title: String
    let subtitle: String

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(title).font(.system(size: 25, weight: .bold)).foregroundStyle(CCPalette.ink)
            Text(subtitle).font(.system(size: 12)).foregroundStyle(CCPalette.muted)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct CCMetricCard: View {
    let title: String
    let value: String
    let note: String
    let symbol: String
    let tint: Color
    let wash: Color

    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            HStack {
                Text(title).font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.muted)
                Spacer()
                Image(systemName: symbol)
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundStyle(tint)
                    .frame(width: 29, height: 29)
                    .background(wash, in: RoundedRectangle(cornerRadius: 9, style: .continuous))
            }
            Text(value).font(.system(size: 25, weight: .bold, design: .rounded)).foregroundStyle(CCPalette.ink)
            Text(note).font(.system(size: 10)).foregroundStyle(CCPalette.muted).lineLimit(2)
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(CCPalette.surface, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 16, style: .continuous).stroke(CCPalette.line.opacity(0.9), lineWidth: 1))
    }
}

struct CCLoadingState: View {
    let text: String

    var body: some View {
        HStack(spacing: 11) {
            ProgressView().controlSize(.small).tint(CCPalette.accent)
            Text(text).font(.system(size: 12, weight: .medium)).foregroundStyle(CCPalette.muted)
            Spacer()
        }
        .padding(22)
        .background(CCPalette.surface, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 16).stroke(CCPalette.line, lineWidth: 1))
    }
}

struct CCErrorState: View {
    let message: String
    let retry: () -> Void

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: "exclamationmark.triangle.fill")
                .font(.system(size: 16, weight: .semibold))
                .foregroundStyle(CCPalette.red)
                .padding(10)
                .background(CCPalette.redWash, in: RoundedRectangle(cornerRadius: 10))
            VStack(alignment: .leading, spacing: 5) {
                Text("加载失败").font(.system(size: 13, weight: .bold)).foregroundStyle(CCPalette.ink)
                Text(message).font(.system(size: 11)).foregroundStyle(CCPalette.muted).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 8)
            Button("重试", action: retry).buttonStyle(CCSecondaryButtonStyle())
        }
        .padding(16)
        .background(CCPalette.surface, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 16).stroke(CCPalette.red.opacity(0.23), lineWidth: 1))
    }
}

struct CCEmptyState: View {
    let symbol: String
    let title: String
    let detail: String
    var actionTitle: String? = nil
    var action: (() -> Void)? = nil
    var isBusy: Bool = false

    var body: some View {
        VStack(spacing: 12) {
            Image(systemName: symbol)
                .font(.system(size: 25, weight: .medium))
                .foregroundStyle(CCPalette.accent)
                .frame(width: 58, height: 58)
                .background(CCPalette.accentWash, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
            Text(title).font(.system(size: 15, weight: .bold)).foregroundStyle(CCPalette.ink)
            Text(detail)
                .font(.system(size: 12))
                .foregroundStyle(CCPalette.muted)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: 540)
            if let actionTitle, let action {
                Button(action: action) {
                    HStack(spacing: 7) {
                        if isBusy { ProgressView().controlSize(.mini).tint(.white) }
                        Text(isBusy ? "处理中…" : actionTitle)
                    }
                }
                .buttonStyle(CCPrimaryButtonStyle())
                .disabled(isBusy)
                .padding(.top, 4)
            }
        }
        .padding(.vertical, 28)
        .padding(.horizontal, 22)
        .frame(maxWidth: .infinity)
        .background(CCPalette.surface, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 18).stroke(CCPalette.line, lineWidth: 1))
    }
}

struct CCStateContent<Value, Content: View>: View {
    let phase: LoadPhase<Value>
    let loadingText: String
    let retry: () -> Void
    @ViewBuilder let content: (Value) -> Content

    var body: some View {
        switch phase {
        case .idle, .loading:
            CCLoadingState(text: loadingText)
        case .failed(let message):
            CCErrorState(message: message, retry: retry)
        case .loaded(let value):
            content(value)
        }
    }
}

struct CCMessageBanner: View {
    let text: String
    let tone: CCStatusTone

    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: tone == .red ? "exclamationmark.circle.fill" : "info.circle.fill")
                .foregroundStyle(tone.foreground)
            Text(text).font(.system(size: 11, weight: .medium)).foregroundStyle(tone.foreground)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
        }
        .padding(11)
        .background(tone.background, in: RoundedRectangle(cornerRadius: 11, style: .continuous))
    }
}

struct CCHardCapHero: View {
    let aggregate: BudgetAggregateDTO

    var body: some View {
        HStack(spacing: 22) {
            VStack(alignment: .leading, spacing: 7) {
                HStack(spacing: 7) {
                    Image(systemName: "lock.shield.fill").foregroundStyle(CCPalette.accent)
                    Text("单视频预算硬约束").font(.system(size: 11, weight: .bold)).foregroundStyle(CCPalette.accent)
                }
                Text("¥10.00").font(.system(size: 36, weight: .heavy, design: .rounded)).foregroundStyle(CCPalette.ink)
                Text("每条视频全生命周期上限 1000 分，任何角色与重试都不能提高。")
                    .font(.system(size: 11)).foregroundStyle(CCPalette.muted)
            }
            Spacer(minLength: 10)
            HStack(spacing: 22) {
                capMetric("已花", aggregate.spentFen, CCPalette.ink)
                capMetric("预留", aggregate.reservedFen, CCPalette.accent)
                capMetric("不确定", aggregate.uncertainFen, CCPalette.amber)
                capMetric("剩余", aggregate.remainingFen, CCPalette.green)
            }
        }
        .padding(22)
        .background(
            LinearGradient(
                colors: [Color.white, Color(hex: 0xEAF5FF), Color(hex: 0xDFF4FF)],
                startPoint: .topLeading, endPoint: .bottomTrailing
            ),
            in: RoundedRectangle(cornerRadius: 20, style: .continuous)
        )
        .overlay(RoundedRectangle(cornerRadius: 20).stroke(CCPalette.sky.opacity(0.25), lineWidth: 1))
    }

    private func capMetric(_ title: String, _ fen: Int, _ color: Color) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title).font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.muted)
            Text(MoneyFormat.yuan(fen)).font(.system(size: 18, weight: .bold, design: .rounded)).foregroundStyle(color)
        }
        .frame(minWidth: 64, alignment: .leading)
    }
}

struct CCBudgetStrip: View {
    let aggregate: BudgetAggregateDTO

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 9) {
                Image(systemName: "lock.shield.fill").foregroundStyle(CCPalette.accent)
                Text("单视频硬上限 ¥10.00").font(.system(size: 12, weight: .bold)).foregroundStyle(CCPalette.ink)
                CCStatusBadge(text: aggregate.budgetCount == 0 ? "尚无预算账户" : "\(aggregate.budgetCount) 个账户合计", tone: .blue)
                Spacer()
                Text("任何重试不重置预算").font(.system(size: 10)).foregroundStyle(CCPalette.muted)
            }
            HStack(spacing: 18) {
                stripMetric("已花", aggregate.spentFen, CCPalette.ink)
                stripMetric("预留", aggregate.reservedFen, CCPalette.accent)
                stripMetric("不确定", aggregate.uncertainFen, CCPalette.amber)
                stripMetric("剩余", aggregate.remainingFen, CCPalette.green)
                if aggregate.overageFen > 0 {
                    stripMetric("超预留异常", aggregate.overageFen, CCPalette.red)
                }
                Spacer(minLength: 0)
                Text("账户合计展示；单个视频账户始终 ≤ ¥10.00").font(.system(size: 10)).foregroundStyle(CCPalette.faint)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 13)
        .background(CCPalette.surface, in: RoundedRectangle(cornerRadius: 15, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 15).stroke(CCPalette.line, lineWidth: 1))
    }

    private func stripMetric(_ title: String, _ fen: Int, _ color: Color) -> some View {
        HStack(spacing: 5) {
            Text(title).font(.system(size: 10, weight: .medium)).foregroundStyle(CCPalette.muted)
            Text(MoneyFormat.yuan(fen)).font(.system(size: 12, weight: .bold, design: .rounded)).foregroundStyle(color)
        }
    }
}

struct CCPageStack<Content: View>: View {
    @ViewBuilder let content: () -> Content

    var body: some View {
        VStack(alignment: .leading, spacing: 18) { content() }
            .frame(maxWidth: 1220, alignment: .leading)
            .frame(maxWidth: .infinity, alignment: .center)
            .padding(.horizontal, 30)
            .padding(.vertical, 26)
    }
}
