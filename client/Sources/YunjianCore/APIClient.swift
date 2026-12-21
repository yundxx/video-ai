import Foundation

public enum APIClientError: Error, LocalizedError, CustomNSError, Sendable {
    case invalidBaseURL
    case nonHTTPResponse
    case transport(String)
    case decoding(String)
    case httpStatus(code: Int, message: String, apiCode: String? = nil, requestId: String? = nil)

    public var errorDescription: String? {
        switch self {
        case .invalidBaseURL:
            return "API 地址无效，请检查协议、主机名和端口。"
        case .nonHTTPResponse:
            return "服务未返回有效的 HTTP 响应。"
        case .transport(let detail):
            return "无法连接后端：\(detail)"
        case .decoding(let detail):
            return "后端响应格式无法解析：\(detail)"
        case .httpStatus(let code, let message, let apiCode, let requestId):
            var value = message.isEmpty ? "API 请求失败（HTTP \(code)）" : "\(message)（HTTP \(code)）"
            if let apiCode, !apiCode.isEmpty { value += " · \(apiCode)" }
            if let requestId, !requestId.isEmpty { value += " · \(requestId)" }
            return value
        }
    }

    public static var errorDomain: String { "CloudCut.APIClient" }

    public var errorCode: Int {
        switch self {
        case .invalidBaseURL: return 1
        case .nonHTTPResponse: return 2
        case .transport: return 3
        case .decoding: return 4
        case .httpStatus(let code, _, _, _): return code
        }
    }

    public var errorUserInfo: [String: Any] {
        [NSLocalizedDescriptionKey: errorDescription ?? "API 请求失败"]
    }
}

/// URLSession transport with Bearer injection, structured API errors and one serialized refresh + retry on 401.
public final class APIClient: @unchecked Sendable {
    public let configuration: APIConfiguration
    public let tokenStore: SessionTokenStore
    private let session: URLSession
    private let encoder: JSONEncoder
    private let decoder: JSONDecoder
    private let stateLock = NSLock()
    private var refreshTask: Task<SessionDTO, Error>?
    private var sessionRefreshedHandler: (@Sendable (SessionDTO) -> Void)?
    private var sessionInvalidatedHandler: (@Sendable () -> Void)?

    public init(
        configuration: APIConfiguration = APIConfiguration(),
        session: URLSession = .shared,
        tokenStore: SessionTokenStore = SessionTokenStore()
    ) {
        self.configuration = configuration
        self.session = session
        self.tokenStore = tokenStore
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        self.encoder = encoder
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        self.decoder = decoder
    }

    public func setSessionCallbacks(
        onRefreshed: (@Sendable (SessionDTO) -> Void)?,
        onInvalidated: (@Sendable () -> Void)?
    ) {
        stateLock.lock()
        sessionRefreshedHandler = onRefreshed
        sessionInvalidatedHandler = onInvalidated
        stateLock.unlock()
    }

    public func send<Response: Decodable>(
        path: String,
        method: String = "GET",
        queryItems: [URLQueryItem] = [],
        authenticated: Bool = true,
        apiScoped: Bool = true,
        retryOnUnauthorized: Bool = true
    ) async throws -> Response {
        let data = try await performAuthorized(
            path: path, method: method, queryItems: queryItems, body: nil,
            authenticated: authenticated, apiScoped: apiScoped, retryOnUnauthorized: retryOnUnauthorized
        )
        return try decode(Response.self, from: data)
    }

    public func send<Response: Decodable, Body: Encodable>(
        path: String,
        method: String = "POST",
        queryItems: [URLQueryItem] = [],
        body: Body,
        authenticated: Bool = true,
        apiScoped: Bool = true,
        retryOnUnauthorized: Bool = true
    ) async throws -> Response {
        let encoded = try encoder.encode(body)
        let data = try await performAuthorized(
            path: path, method: method, queryItems: queryItems, body: encoded,
            authenticated: authenticated, apiScoped: apiScoped, retryOnUnauthorized: retryOnUnauthorized
        )
        return try decode(Response.self, from: data)
    }

    public func sendWithoutResponse<Body: Encodable>(
        path: String,
        method: String = "POST",
        body: Body,
        authenticated: Bool = true,
        apiScoped: Bool = true
    ) async throws {
        let encoded = try encoder.encode(body)
        _ = try await performAuthorized(
            path: path, method: method, queryItems: [], body: encoded,
            authenticated: authenticated, apiScoped: apiScoped, retryOnUnauthorized: true
        )
    }

    private func performAuthorized(
        path: String,
        method: String,
        queryItems: [URLQueryItem],
        body: Data?,
        authenticated: Bool,
        apiScoped: Bool,
        retryOnUnauthorized: Bool
    ) async throws -> Data {
        var request = try makeRequest(
            path: path, method: method, queryItems: queryItems, body: body, apiScoped: apiScoped
        )
        if authenticated, let token = tokenStore.currentAccessToken() {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
        let (data, response) = try await network(request)
        guard let http = response as? HTTPURLResponse else { throw APIClientError.nonHTTPResponse }
        if http.statusCode == 401, authenticated, retryOnUnauthorized, tokenStore.currentRefreshToken() != nil {
            do {
                _ = try await refreshSessionOnce()
            } catch {
                tokenStore.clear()
                let handler = invalidatedHandler()
                handler?()
                throw error
            }
            // Rebuild the request from scratch so only the new bearer token is sent.
            request = try makeRequest(
                path: path, method: method, queryItems: queryItems, body: body, apiScoped: apiScoped
            )
            if let newToken = tokenStore.currentAccessToken() {
                request.setValue("Bearer \(newToken)", forHTTPHeaderField: "Authorization")
            }
            let (retryData, retryResponse) = try await network(request)
            return try validatedData(retryData, response: retryResponse)
        }
        return try validatedData(data, response: http)
    }

    private func refreshSessionOnce() async throws -> SessionDTO {
        let task: Task<SessionDTO, Error> = stateLock.withLock {
            if let existing = refreshTask { return existing }
            let newTask = Task<SessionDTO, Error> { [weak self] in
                guard let self else { throw APIClientError.transport("客户端已释放") }
                return try await self.refreshRequest()
            }
            refreshTask = newTask
            return newTask
        }
        defer {
            stateLock.withLock { refreshTask = nil }
        }
        return try await task.value
    }

    private func refreshRequest() async throws -> SessionDTO {
        guard let refreshToken = tokenStore.currentRefreshToken() else {
            throw APIClientError.httpStatus(code: 401, message: "缺少刷新令牌", apiCode: "invalid_token")
        }
        let body = try encoder.encode(RefreshRequest(refreshToken: refreshToken))
        let request = try makeRequest(path: "auth/refresh", method: "POST", queryItems: [], body: body, apiScoped: true)
        let (data, response) = try await network(request)
        let validated = try validatedData(data, response: response)
        let session = try decode(SessionDTO.self, from: validated)
        tokenStore.set(accessToken: session.accessToken, refreshToken: session.refreshToken)
        let handler = refreshedHandler()
        handler?(session)
        return session
    }

    private func refreshedHandler() -> (@Sendable (SessionDTO) -> Void)? {
        stateLock.lock(); defer { stateLock.unlock() }
        return sessionRefreshedHandler
    }

    private func invalidatedHandler() -> (@Sendable () -> Void)? {
        stateLock.lock(); defer { stateLock.unlock() }
        return sessionInvalidatedHandler
    }

    private func makeRequest(
        path: String, method: String, queryItems: [URLQueryItem], body: Data?, apiScoped: Bool
    ) throws -> URLRequest {
        var request = URLRequest(url: try makeURL(path: path, queryItems: queryItems, apiScoped: apiScoped))
        request.httpMethod = method
        request.timeoutInterval = 30
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if let body {
            request.httpBody = body
            request.setValue("application/json; charset=utf-8", forHTTPHeaderField: "Content-Type")
        }
        return request
    }

    private func network(_ request: URLRequest) async throws -> (Data, URLResponse) {
        do {
            return try await session.data(for: request)
        } catch let error as APIClientError {
            throw error
        } catch {
            throw APIClientError.transport(error.localizedDescription)
        }
    }

    private func validatedData(_ data: Data, response: URLResponse) throws -> Data {
        guard let http = response as? HTTPURLResponse else { throw APIClientError.nonHTTPResponse }
        guard (200..<300).contains(http.statusCode) else {
            let envelope = try? decoder.decode(APIErrorEnvelopeDTO.self, from: data)
            throw APIClientError.httpStatus(
                code: http.statusCode,
                message: envelope?.error.message ?? String(data: data, encoding: .utf8) ?? "",
                apiCode: envelope?.error.code,
                requestId: envelope?.error.requestId
            )
        }
        return data
    }

    private func decode<Response: Decodable>(_ type: Response.Type, from data: Data) throws -> Response {
        do { return try decoder.decode(type, from: data) }
        catch { throw APIClientError.decoding(error.localizedDescription) }
    }

    public func makeURL(path: String, queryItems: [URLQueryItem] = [], apiScoped: Bool = true) throws -> URL {
        guard var components = URLComponents(url: configuration.baseURL, resolvingAgainstBaseURL: false),
              components.scheme != nil,
              components.host != nil else { throw APIClientError.invalidBaseURL }
        let basePath = components.path.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        let prefix = apiScoped ? configuration.apiPrefix.trimmingCharacters(in: CharacterSet(charactersIn: "/")) : ""
        let cleanPath = path.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        components.path = "/" + [basePath, prefix, cleanPath].filter { !$0.isEmpty }.joined(separator: "/")
        components.queryItems = queryItems.isEmpty ? nil : queryItems
        guard let url = components.url else { throw APIClientError.invalidBaseURL }
        return url
    }

    public static func pathSegment(_ value: String) -> String {
        let allowed = CharacterSet.alphanumerics.union(CharacterSet(charactersIn: "-._~"))
        return value.addingPercentEncoding(withAllowedCharacters: allowed) ?? value
    }
}
