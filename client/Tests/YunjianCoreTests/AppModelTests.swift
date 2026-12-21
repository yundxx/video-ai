import XCTest
@testable import YunjianCore

final class AppModelTests: XCTestCase {
    func testDesktopNavigationKeepsFourteenPlannedSurfaces() {
        XCTAssertEqual(AppSection.allCases.count, 14)
        XCTAssertEqual(Set(AppSection.allCases.map(\.id)).count, 14)
    }

    func testDefaultAPIConfigurationMatchesLocalBackendContract() {
        let configuration = APIConfiguration()
        XCTAssertEqual(configuration.baseURL.absoluteString, "http://127.0.0.1:8000")
        XCTAssertEqual(configuration.apiPrefix, "/api/v1")
    }

    func testAPIConfigurationNormalizesPrefixSlashes() {
        let configuration = APIConfiguration(baseURL: URL(string: "http://localhost:8000")!, apiPrefix: "///api/v1//")
        XCTAssertEqual(configuration.apiPrefix, "/api/v1")
    }

    func testTaskPayloadMatchesBackendCreateSchema() throws {
        let payload = TaskPayload(
            name: "parse source",
            taskType: "video.breakdown",
            inputPayload: ["uri": .string("demo://video")],
            timeoutSeconds: 120
        )
        let data = try JSONEncoder().encode(payload)
        let object = try JSONSerialization.jsonObject(with: data) as? [String: Any]
        XCTAssertEqual(object?["name"] as? String, "parse source")
        XCTAssertEqual(object?["task_type"] as? String, "video.breakdown")
        XCTAssertEqual((object?["input_payload"] as? [String: String])?["uri"], "demo://video")
        XCTAssertEqual(object?["timeout_seconds"] as? Int, 120)
        XCTAssertNil(object?["prompt"])
    }

    func testJSONValueRoundTripsNestedPayloads() throws {
        let value: JSONValue = .object([
            "ok": .bool(true),
            "count": .number(3),
            "data": .array([.string("ready"), .null])
        ])
        let data = try JSONEncoder().encode(value)
        let decoded = try JSONDecoder().decode(JSONValue.self, from: data)
        XCTAssertEqual(decoded, value)
    }
}
