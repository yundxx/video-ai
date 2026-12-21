import Foundation

public enum SidebarGroup: String, CaseIterable, Identifiable, Sendable {
    case workspace
    case production
    case system

    public var id: String { rawValue }

    public var title: String {
        switch self {
        case .workspace: "工作空间"
        case .production: "生产与复盘"
        case .system: "能力与设置"
        }
    }
}

/// Canonical ten native macOS navigation destinations confirmed for CloudCut AI.
public enum AppSection: String, CaseIterable, Identifiable, Sendable {
    case overview
    case projects
    case workflows
    case assets
    case tasks
    case reviews
    case publishing
    case analytics
    case capabilities
    case settings

    public var id: String { rawValue }

    public var group: SidebarGroup {
        switch self {
        case .overview, .projects, .workflows, .assets: .workspace
        case .tasks, .reviews, .publishing, .analytics: .production
        case .capabilities, .settings: .system
        }
    }

    public var title: String {
        switch self {
        case .overview: "总览"
        case .projects: "项目"
        case .workflows: "创作工作流"
        case .assets: "素材资产"
        case .tasks: "任务中心"
        case .reviews: "审核台"
        case .publishing: "发布计划"
        case .analytics: "数据复盘"
        case .capabilities: "能力与连接"
        case .settings: "设置"
        }
    }

    public var symbol: String {
        switch self {
        case .overview: "square.grid.2x2.fill"
        case .projects: "film.stack"
        case .workflows: "point.3.connected.trianglepath.dotted"
        case .assets: "photo.on.rectangle.angled"
        case .tasks: "checklist"
        case .reviews: "checkmark.seal"
        case .publishing: "paperplane"
        case .analytics: "chart.xyaxis.line"
        case .capabilities: "link"
        case .settings: "slider.horizontal.3"
        }
    }

    public var subtitle: String {
        switch self {
        case .overview: "预算、项目与生产状态"
        case .projects: "租户级视频项目库"
        case .workflows: "N01–N19 创作工作流"
        case .assets: "素材版本、来源与授权"
        case .tasks: "真实队列、租约与回执"
        case .reviews: "脚本、毛片与成片人工决策"
        case .publishing: "排期、确认与本地草稿回执"
        case .analytics: "成本与效果复盘"
        case .capabilities: "模型路由、工具链与本地节点"
        case .settings: "账号、租户、连接与偏好"
        }
    }
}

public enum LoadPhase<Value> {
    case idle
    case loading
    case loaded(Value)
    case failed(String)

    public var isLoading: Bool {
        if case .loading = self { return true }
        return false
    }
}

public enum IntroPolicy {
    public static let durationSeconds: Double = 7.8
    public static let nativeFallbackSeconds: Double = 9.2

    /// Pure one-launch decision used by the WKWebView bridge and the CLI self-check.
    public static func shouldShow(
        reduceMotion: Bool,
        forceSkip: Bool = false,
        hasAlreadyPresented: Bool = false
    ) -> Bool {
        !reduceMotion && !forceSkip && !hasAlreadyPresented
    }
}

/// Local-first settings for the cloud API. Secret tokens live in Keychain, not here.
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

    public static func stored(defaults: UserDefaults = .standard) -> APIConfiguration {
        let rawURL = defaults.string(forKey: "api.baseURL") ?? defaultBaseURL
        let rawPrefix = defaults.string(forKey: "api.prefix") ?? defaultAPIPrefix
        let url = URL(string: rawURL) ?? URL(string: defaultBaseURL)!
        return APIConfiguration(baseURL: url, apiPrefix: rawPrefix)
    }
}

/// Retained for tolerance while the M1/M2 project DTOs replace legacy untyped payloads.
public indirect enum JSONValue: Codable, Sendable, Equatable {
    case object([String: JSONValue])
    case array([JSONValue])
    case string(String)
    case number(Double)
    case bool(Bool)
    case null

    public init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if container.decodeNil() { self = .null }
        else if let value = try? container.decode(Bool.self) { self = .bool(value) }
        else if let value = try? container.decode(Double.self) { self = .number(value) }
        else if let value = try? container.decode(String.self) { self = .string(value) }
        else if let value = try? container.decode([JSONValue].self) { self = .array(value) }
        else if let value = try? container.decode([String: JSONValue].self) { self = .object(value) }
        else { throw DecodingError.dataCorruptedError(in: container, debugDescription: "Unsupported JSON value") }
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
    enum CodingKeys: String, CodingKey { case name, description, projectID = "project_id" }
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
        case name, taskType = "task_type", inputPayload = "input_payload", adapter, timeoutSeconds = "timeout_seconds"
    }
}
