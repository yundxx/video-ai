import Foundation

public enum SidebarGroup: String, CaseIterable, Identifiable, Sendable {
    case workspace
    case studio
    case system

    public var id: String { rawValue }

    public var title: String {
        switch self {
        case .workspace: "工作空间"
        case .studio: "创作工具"
        case .system: "连接与设置"
        }
    }
}

/// The first desktop navigation shell reserves all 14 primary surfaces.
public enum AppSection: String, CaseIterable, Identifiable, Sendable {
    case home, tasks, workflows
    case projects, assets, editor, subtitles, voice, templates, renders
    case agent, api, notifications, preferences

    public var id: String { rawValue }

    public var group: SidebarGroup {
        switch self {
        case .home, .tasks, .workflows: .workspace
        case .projects, .assets, .editor, .subtitles, .voice, .templates, .renders: .studio
        case .agent, .api, .notifications, .preferences: .system
        }
    }

    public var title: String {
        switch self {
        case .home: "工作台"
        case .tasks: "任务"
        case .workflows: "工作流"
        case .projects: "项目"
        case .assets: "素材库"
        case .editor: "剪辑台"
        case .subtitles: "字幕"
        case .voice: "配音"
        case .templates: "模板"
        case .renders: "渲染队列"
        case .agent: "本地 Agent"
        case .api: "API 设置"
        case .notifications: "通知"
        case .preferences: "偏好设置"
        }
    }

    public var symbol: String {
        switch self {
        case .home: "square.grid.2x2.fill"
        case .tasks: "checklist"
        case .workflows: "point.3.connected.trianglepath.dotted"
        case .projects: "film.stack"
        case .assets: "photo.on.rectangle.angled"
        case .editor: "scissors"
        case .subtitles: "captions.bubble"
        case .voice: "waveform"
        case .templates: "square.grid.3x3"
        case .renders: "sparkles.rectangle.stack"
        case .agent: "desktopcomputer"
        case .api: "point.3.connected.trianglepath.dotted"
        case .notifications: "bell"
        case .preferences: "slider.horizontal.3"
        }
    }

    public var subtitle: String {
        switch self {
        case .home: "云端创作，一处掌握"
        case .tasks: "查看生成任务与执行进度"
        case .workflows: "编排可复用的 AI 制作流程"
        case .projects: "整理你的短片与系列内容"
        case .assets: "集中管理图片、视频与音频"
        case .editor: "预览画面并组合时间线"
        case .subtitles: "生成、校对与排版字幕"
        case .voice: "选择音色并生成旁白"
        case .templates: "复用品牌与视频样式"
        case .renders: "查看云端导出与渲染"
        case .agent: "本地 Mac 辅助节点"
        case .api: "管理云端服务连接"
        case .notifications: "任务和连接活动"
        case .preferences: "调整桌面端体验"
        }
    }
}

public enum TaskStatus: String, CaseIterable, Identifiable, Sendable {
    case running, queued, succeeded, failed

    public var id: String { rawValue }

    public var title: String {
        switch self {
        case .running: "处理中"
        case .queued: "排队中"
        case .succeeded: "已完成"
        case .failed: "需要处理"
        }
    }
}

public enum WorkflowStepState: String, Sendable {
    case complete, active, waiting
}

public enum AgentConnectionState: String, Sendable {
    case disconnected, connecting, connected

    public var title: String {
        switch self {
        case .disconnected: "未连接"
        case .connecting: "连接中"
        case .connected: "已连接"
        }
    }
}

/// Local-first settings for the cloud API. No credentials are stored here.
public struct APIConfiguration: Sendable, Equatable {
    public static let defaultBaseURL = "http://127.0.0.1:8000"
    public static let defaultAPIPrefix = "/api/v1"

    public var baseURL: URL
    public var apiPrefix: String

    public init(
        baseURL: URL = URL(string: APIConfiguration.defaultBaseURL)!,
        apiPrefix: String = APIConfiguration.defaultAPIPrefix
    ) {
        self.baseURL = baseURL
        let normalized = apiPrefix.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        self.apiPrefix = normalized.isEmpty ? "" : "/\(normalized)"
    }
}

/// JSON payloads remain schema-tolerant until the backend response DTOs are versioned.
public indirect enum JSONValue: Codable, Sendable, Equatable {
    case object([String: JSONValue])
    case array([JSONValue])
    case string(String)
    case number(Double)
    case bool(Bool)
    case null

    public init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if container.decodeNil() {
            self = .null
        } else if let value = try? container.decode(Bool.self) {
            self = .bool(value)
        } else if let value = try? container.decode(Double.self) {
            self = .number(value)
        } else if let value = try? container.decode(String.self) {
            self = .string(value)
        } else if let value = try? container.decode([JSONValue].self) {
            self = .array(value)
        } else if let value = try? container.decode([String: JSONValue].self) {
            self = .object(value)
        } else {
            throw DecodingError.dataCorruptedError(in: container, debugDescription: "Unsupported JSON value")
        }
    }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case .object(let value): try container.encode(value)
        case .array(let value): try container.encode(value)
        case .string(let value): try container.encode(value)
        case .number(let value): try container.encode(value)
        case .bool(let value): try container.encode(value)
        case .null: try container.encodeNil()
        }
    }

    public subscript(_ key: String) -> JSONValue? {
        guard case .object(let values) = self else { return nil }
        return values[key]
    }
}

public struct ProjectPayload: Encodable, Sendable {
    public var name: String
    public var description: String?

    public init(name: String, description: String? = nil) {
        self.name = name
        self.description = description
    }
}

public struct WorkflowPayload: Encodable, Sendable {
    public var name: String
    public var description: String?
    public var projectID: String?

    public init(name: String, description: String? = nil, projectID: String? = nil) {
        self.name = name
        self.description = description
        self.projectID = projectID
    }

    enum CodingKeys: String, CodingKey {
        case name, description
        case projectID = "project_id"
    }
}

public struct TaskPayload: Encodable, Sendable {
    public var name: String
    public var taskType: String
    public var inputPayload: [String: JSONValue]
    public var adapter: String?
    public var timeoutSeconds: Int?

    public init(
        name: String,
        taskType: String = "generic",
        inputPayload: [String: JSONValue] = [:],
        adapter: String? = nil,
        timeoutSeconds: Int? = nil
    ) {
        self.name = name
        self.taskType = taskType
        self.inputPayload = inputPayload
        self.adapter = adapter
        self.timeoutSeconds = timeoutSeconds
    }

    enum CodingKeys: String, CodingKey {
        case name
        case taskType = "task_type"
        case inputPayload = "input_payload"
        case adapter
        case timeoutSeconds = "timeout_seconds"
    }
}
