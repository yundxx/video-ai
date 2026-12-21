import XCTest
@testable import YunjianCore

final class AppModelTests: XCTestCase {
    func testDesktopNavigationKeepsTenConfirmedDestinations() {
        XCTAssertEqual(AppSection.allCases.count, 10)
        XCTAssertEqual(AppSection.allCases.map(\.title), [
            "总览", "项目", "创作工作流", "素材资产", "任务中心",
            "审核台", "发布计划", "数据复盘", "能力与连接", "设置"
        ])
        XCTAssertEqual(Set(AppSection.allCases.map(\.id)).count, 10)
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

    func testIntroPolicyIsOneLaunchAndRespectsReducedMotion() {
        XCTAssertEqual(IntroPolicy.durationSeconds, 7.8, accuracy: 0.0001)
        XCTAssertTrue(IntroPolicy.shouldShow(reduceMotion: false))
        XCTAssertFalse(IntroPolicy.shouldShow(reduceMotion: true))
        XCTAssertFalse(IntroPolicy.shouldShow(reduceMotion: false, forceSkip: true))
        XCTAssertFalse(IntroPolicy.shouldShow(reduceMotion: false, hasAlreadyPresented: true))
    }

    func testMoneyDisplayKeepsTwoDecimalYuanFromFen() {
        XCTAssertEqual(MoneyFormat.yuan(0), "¥0.00")
        XCTAssertEqual(MoneyFormat.yuan(1), "¥0.01")
        XCTAssertEqual(MoneyFormat.yuan(1000), "¥10.00")
    }

    func testTaskPayloadMatchesLegacyBackendCreateSchema() throws {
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
