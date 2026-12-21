import Foundation

public enum APIClientError: Error, LocalizedError, Sendable {
    case invalidBaseURL
    case nonHTTPResponse
    case httpStatus(Int, String)

    public var errorDescription: String? {
        switch self {
        case .invalidBaseURL:
            "API 地址无效，请检查协议、主机名和端口。"
        case .nonHTTPResponse:
            "服务未返回有效的 HTTP 响应。"
        case .httpStatus(let code, let detail):
            detail.isEmpty ? "API 请求失败（HTTP \(code)）。" : "API 请求失败（HTTP \(code)）：\(detail)"
        }
    }
}

/// Small URLSession client for the cloud-first desktop app contract.
/// Health is served at `/health`; product resources use the configurable API prefix.
public final class APIClient: @unchecked Sendable {
    public let configuration: APIConfiguration
    private let session: URLSession
    private let encoder = JSONEncoder()
    private let decoder = JSONDecoder()

    public init(configuration: APIConfiguration = APIConfiguration(), session: URLSession = .shared) {
        self.configuration = configuration
        self.session = session
    }

    public func health() async throws -> JSONValue {
        try await request(path: "health", method: "GET", apiScoped: false)
    }

    public func listProjects() async throws -> [JSONValue] {
        try await requestCollection(path: "projects")
    }

    public func createProject(_ payload: ProjectPayload) async throws -> JSONValue {
        try await request(path: "projects", method: "POST", body: payload)
    }

    public func getProject(id: String) async throws -> JSONValue {
        try await request(path: "projects/\(pathSegment(id))", method: "GET")
    }

    public func listProjectWorkflows(projectID: String) async throws -> [JSONValue] {
        try await requestCollection(path: "projects/\(pathSegment(projectID))/workflows")
    }

    public func createProjectWorkflow(projectID: String, payload: WorkflowPayload) async throws -> JSONValue {
        try await request(path: "projects/\(pathSegment(projectID))/workflows", method: "POST", body: payload)
    }

    public func getWorkflow(id: String) async throws -> JSONValue {
        try await request(path: "workflows/\(pathSegment(id))", method: "GET")
    }

    public func listWorkflowTasks(workflowID: String) async throws -> [JSONValue] {
        try await requestCollection(path: "workflows/\(pathSegment(workflowID))/tasks")
    }

    public func createWorkflowTask(workflowID: String, payload: TaskPayload) async throws -> JSONValue {
        try await request(path: "workflows/\(pathSegment(workflowID))/tasks", method: "POST", body: payload)
    }

    public func getTask(id: String) async throws -> JSONValue {
        try await request(path: "tasks/\(pathSegment(id))", method: "GET")
    }

    public func executeTask(id: String) async throws -> JSONValue? {
        try await requestOptional(path: "tasks/\(pathSegment(id))/run", method: "POST")
    }

    public func cancelTask(id: String) async throws {
        _ = try await perform(path: "tasks/\(pathSegment(id))/cancel", method: "POST")
    }

    public func listIntegrations() async throws -> [JSONValue] {
        try await requestCollection(path: "integrations")
    }

    public func architecture() async throws -> JSONValue {
        try await request(path: "architecture", method: "GET")
    }

    private func request(path: String, method: String, apiScoped: Bool = true) async throws -> JSONValue {
        let data = try await perform(path: path, method: method, apiScoped: apiScoped)
        return try decoder.decode(JSONValue.self, from: data)
    }

    private func request<Body: Encodable>(path: String, method: String, body: Body, apiScoped: Bool = true) async throws -> JSONValue {
        let data = try await perform(path: path, method: method, body: try encoder.encode(body), apiScoped: apiScoped)
        return try decoder.decode(JSONValue.self, from: data)
    }

    private func requestOptional(path: String, method: String) async throws -> JSONValue? {
        let data = try await perform(path: path, method: method)
        guard !data.isEmpty else { return nil }
        return try decoder.decode(JSONValue.self, from: data)
    }

    private func requestCollection(path: String) async throws -> [JSONValue] {
        let data = try await perform(path: path, method: "GET")
        let value = try decoder.decode(JSONValue.self, from: data)
        return collectionItems(in: value)
    }

    private func collectionItems(in value: JSONValue) -> [JSONValue] {
        switch value {
        case .array(let items):
            return items
        case .object(let object):
            for key in ["items", "data", "results", "projects", "workflows", "tasks", "integrations"] {
                if let nested = object[key] {
                    let items = collectionItems(in: nested)
                    if !items.isEmpty || nested == .array([]) { return items }
                }
            }
            return []
        default:
            return []
        }
    }

    private func perform(path: String, method: String, body: Data? = nil, apiScoped: Bool = true) async throws -> Data {
        var request = URLRequest(url: try makeURL(path: path, apiScoped: apiScoped))
        request.httpMethod = method
        request.timeoutInterval = 30
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if let body {
            request.httpBody = body
            request.setValue("application/json; charset=utf-8", forHTTPHeaderField: "Content-Type")
        }

        let (data, response) = try await session.data(for: request)
        guard let response = response as? HTTPURLResponse else { throw APIClientError.nonHTTPResponse }
        guard (200..<300).contains(response.statusCode) else {
            let detail = String(data: data, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            throw APIClientError.httpStatus(response.statusCode, detail)
        }
        return data
    }

    private func makeURL(path: String, apiScoped: Bool) throws -> URL {
        guard var components = URLComponents(url: configuration.baseURL, resolvingAgainstBaseURL: false),
              components.scheme != nil,
              components.host != nil else { throw APIClientError.invalidBaseURL }

        let basePath = components.path.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        let prefix = apiScoped ? configuration.apiPrefix.trimmingCharacters(in: CharacterSet(charactersIn: "/")) : ""
        let cleanPath = path.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        components.path = "/" + [basePath, prefix, cleanPath].filter { !$0.isEmpty }.joined(separator: "/")
        guard let url = components.url else { throw APIClientError.invalidBaseURL }
        return url
    }

    private func pathSegment(_ value: String) -> String {
        let allowed = CharacterSet.alphanumerics.union(CharacterSet(charactersIn: "-._~"))
        return value.addingPercentEncoding(withAllowedCharacters: allowed) ?? value
    }
}
