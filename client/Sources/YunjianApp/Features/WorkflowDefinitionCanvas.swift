import SwiftUI
import YunjianCore

private struct EditableNode: Identifiable {
    var id: String
    var stageCode: String
    var stageName: String
    var kind: String
    var x: Double
    var y: Double
    var gate: Bool
    var maxAttempts: Int
    var raw: [String: JSONValue]
}

private struct EditableEdge: Identifiable {
    var id = UUID()
    var source: String
    var target: String
    var condition: String
}

private extension JSONValue {
    var objectValue: [String: JSONValue] { if case .object(let v) = self { return v }; return [:] }
    var stringValue: String { if case .string(let v) = self { return v }; return "" }
    var numberValue: Double { if case .number(let v) = self { return v }; return 0 }
    var boolValue: Bool { if case .bool(let v) = self { return v }; return false }
}

struct WorkflowDefinitionCanvasView: View {
    @EnvironmentObject private var workflow: WorkflowViewModel
    @Environment(\.dismiss) private var dismiss
    @State private var nodes: [EditableNode] = []
    @State private var edges: [EditableEdge] = []
    @State private var selectedID: String?
    @State private var status: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 11) {
            HStack {
                VStack(alignment: .leading, spacing: 3) {
                    Text("可视化工序编排器 · 草稿").font(.system(size: 19, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("拖拽节点保存布局；选择节点可改人工门禁与最大重试。已发布版本不可变；图仍受 DAG/环路/N01–N19/规模校验。")
                        .font(.system(size: 10)).foregroundStyle(CCPalette.muted)
                }
                Spacer()
                if let draft = workflow.editingDraft {
                    CCStatusBadge(text: "\(draft.name) · v\(draft.version) · \(draft.status)", tone: .blue)
                    Button("保存草稿") { Task { if await workflow.saveDraft(buildDefinition()) { status = "已保存草稿，checksum 已更新。" } else { status = workflow.errorMessage } } }
                        .buttonStyle(CCSecondaryButtonStyle()).disabled(workflow.isBusy)
                    Button("发布此版本") { Task { await workflow.publishEditingDraft(); if workflow.editingDraft == nil { dismiss() } } }
                        .buttonStyle(CCPrimaryButtonStyle()).disabled(workflow.isBusy)
                }
                Button("关闭") { dismiss() }.buttonStyle(CCSecondaryButtonStyle())
            }
            if let status { CCMessageBanner(text: status, tone: status.hasPrefix("已") ? .green : .red) }
            HStack(alignment: .top, spacing: 12) {
                ScrollView([.horizontal, .vertical]) {
                    ZStack(alignment: .topLeading) {
                        Color(hex: 0xF8FAFF)
                        Canvas { context, _ in
                            let byID = Dictionary(uniqueKeysWithValues: nodes.map { ($0.id, $0) })
                            for edge in edges {
                                guard let a = byID[edge.source], let b = byID[edge.target] else { continue }
                                var path = Path()
                                path.move(to: CGPoint(x: a.x + 150, y: a.y + 34))
                                path.addCurve(to: CGPoint(x: b.x, y: b.y + 34),
                                              control1: CGPoint(x: a.x + 190, y: a.y + 34),
                                              control2: CGPoint(x: b.x - 40, y: b.y + 34))
                                context.stroke(path, with: .color(edge.condition == "always" ? CCPalette.sky.opacity(0.65) : CCPalette.amber.opacity(0.85)), lineWidth: 2)
                                context.draw(Text(edge.condition).font(.system(size: 8)).foregroundColor(CCPalette.muted), at: CGPoint(x: (a.x + b.x) / 2 + 75, y: (a.y + b.y) / 2 + 25))
                            }
                        }
                        ForEach($nodes) { $node in
                            VStack(alignment: .leading, spacing: 4) {
                                HStack {
                                    Text(node.stageCode == "CUSTOM" ? "CUSTOM" : node.stageCode).font(.system(size: 10, weight: .bold, design: .rounded)).foregroundStyle(CCPalette.accent)
                                    Spacer()
                                    if node.gate { Image(systemName: "hand.raised.fill").font(.system(size: 9)).foregroundStyle(CCPalette.amber) }
                                }
                                Text(node.stageName).font(.system(size: 10, weight: .semibold)).foregroundStyle(CCPalette.ink).lineLimit(1)
                                Text("\(node.kind) · retry \(node.maxAttempts)").font(.system(size: 8)).foregroundStyle(CCPalette.muted)
                            }
                            .padding(8).frame(width: 150, height: 68, alignment: .topLeading)
                            .background(Color.white, in: RoundedRectangle(cornerRadius: 11))
                            .overlay(RoundedRectangle(cornerRadius: 11).stroke(selectedID == node.id ? CCPalette.accent : (node.gate ? CCPalette.amber.opacity(0.8) : CCPalette.line), lineWidth: selectedID == node.id ? 2 : 1))
                            .shadow(color: CCPalette.accent.opacity(0.08), radius: 4, y: 2)
                            .position(x: node.x + 80, y: node.y + 40)
                            .onTapGesture { selectedID = node.id }
                            .gesture(
                                DragGesture(minimumDistance: 2)
                                    .onChanged { value in
                                        selectedID = node.id
                                        node.x = max(0, node.x + value.translation.width)
                                        node.y = max(0, node.y + value.translation.height)
                                    }
                            )
                        }
                    }.frame(width: 2050, height: 1050)
                }
                .background(Color.white, in: RoundedRectangle(cornerRadius: 13))
                .overlay(RoundedRectangle(cornerRadius: 13).stroke(CCPalette.line, lineWidth: 1))
                inspector.frame(width: 238)
            }
        }
        .padding(22).frame(width: 1320, height: 820).background(CCPalette.canvas).preferredColorScheme(.light)
        .onAppear { load() }
    }

    @ViewBuilder
    private var inspector: some View {
        if let idx = nodes.firstIndex(where: { $0.id == selectedID }) {
            let binding = Binding<EditableNode>(get: { nodes[idx] }, set: { nodes[idx] = $0 })
            CCCard(padding: 14) {
                VStack(alignment: .leading, spacing: 11) {
                    Text("节点配置").font(.system(size: 13, weight: .bold)).foregroundStyle(CCPalette.ink)
                    Text("\(binding.wrappedValue.stageCode) · \(binding.wrappedValue.stageName)").font(.system(size: 11, weight: .semibold)).foregroundStyle(CCPalette.accent)
                    Text("内部 key：\(binding.wrappedValue.id)").font(.system(size: 8, design: .monospaced)).foregroundStyle(CCPalette.muted).textSelection(.enabled)
                    Toggle("人工审核门禁", isOn: binding.gate).font(.system(size: 11, weight: .semibold))
                    Stepper("最大尝试 \(binding.wrappedValue.maxAttempts)", value: binding.maxAttempts, in: 1...20).font(.system(size: 11))
                    Text("拖动节点更新布局位置；其他条件边、循环、Map、Python/HTTP配置通过版本化图 JSON 保留并在保存时统一校验。")
                        .font(.system(size: 9)).foregroundStyle(CCPalette.muted)
                }
            }
        } else {
            CCCard(padding: 14) { Text("选择画布中的节点查看门禁、重试配置与位置。").font(.system(size: 11)).foregroundStyle(CCPalette.muted) }
        }
    }

    private func load() {
        guard let definition = workflow.editingDraft?.definition else { return }
        var parsed: [EditableNode] = []
        if case .array(let rows)? = definition["nodes"] {
            for row in rows {
                let raw = row.objectValue
                let pos = (raw["position"] ?? .object([:])).objectValue
                parsed.append(EditableNode(
                    id: raw["id"]?.stringValue ?? "", stageCode: raw["stage_code"]?.stringValue ?? "CUSTOM",
                    stageName: raw["stage_name"]?.stringValue ?? raw["id"]?.stringValue ?? "",
                    kind: raw["kind"]?.stringValue ?? "stage", x: max(0, pos["x"]?.numberValue ?? 0),
                    y: max(0, pos["y"]?.numberValue ?? 0), gate: raw["gate"]?.boolValue ?? false,
                    maxAttempts: max(1, Int(raw["max_attempts"]?.numberValue ?? 3)), raw: raw))
            }
        }
        nodes = parsed
        var parsedEdges: [EditableEdge] = []
        if case .array(let rows)? = definition["edges"] {
            for row in rows {
                let raw = row.objectValue
                parsedEdges.append(EditableEdge(source: raw["source"]?.stringValue ?? "", target: raw["target"]?.stringValue ?? "", condition: raw["condition"]?.stringValue ?? "always"))
            }
        }
        edges = parsedEdges
        selectedID = nodes.first?.id
    }

    private func buildDefinition() -> [String: JSONValue] {
        var definition = workflow.editingDraft?.definition ?? [:]
        definition["nodes"] = .array(nodes.map { node in
            var raw = node.raw
            raw["position"] = .object(["x": .number(node.x), "y": .number(node.y)])
            raw["gate"] = .bool(node.gate)
            raw["max_attempts"] = .number(Double(node.maxAttempts))
            return .object(raw)
        })
        return definition
    }
}
