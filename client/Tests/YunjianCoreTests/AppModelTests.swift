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

    func testWorkspacePermissionsMatchConfirmedM1Matrix() {
        XCTAssertTrue(WorkspacePermissions.canCreateProject("creator"))
        XCTAssertFalse(WorkspacePermissions.canCreateProject("reviewer"))
        XCTAssertTrue(WorkspacePermissions.canManageProject(role: "admin", userId: "a", createdBy: "x"))
        XCTAssertTrue(WorkspacePermissions.canManageProject(role: "creator", userId: "c", createdBy: "c"))
        XCTAssertFalse(WorkspacePermissions.canManageProject(role: "creator", userId: "c", createdBy: "x"))
        XCTAssertTrue(WorkspacePermissions.canManageRights("reviewer"))
        XCTAssertFalse(WorkspacePermissions.canManageRights("operator"))
        XCTAssertFalse(WorkspacePermissions.canManageAsset(role: "creator", userId: "c", assetCreatedBy: "x", projectCreatedBy: "y"))
        XCTAssertTrue(WorkspacePermissions.canRestore("owner"))
        XCTAssertFalse(WorkspacePermissions.canRestore("creator"))
        XCTAssertTrue(WorkspacePermissions.canManageMembers("admin"))
        XCTAssertFalse(WorkspacePermissions.canAssignOwner("admin"))
        XCTAssertTrue(WorkspacePermissions.canAssignOwner("owner"))
    }

    func testWorkspaceProjectVideoAssetAndGrantDTOsDecode() throws {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        let projectJSON = #"{"id":"p1","name":"项目","description":"说明","status":"active","created_by":"u1","updated_by":"u1","archived_by":null,"archived_at":null,"created_at":"t0","updated_at":"t1","version":1}"#
        let project = try decoder.decode(ProjectDTO.self, from: Data(projectJSON.utf8))
        XCTAssertEqual(project.name, "项目")
        XCTAssertEqual(project.createdBy, "u1")
        let videoJSON = #"{"id":"v1","project_id":"p1","title":"视频","description":"","target_duration_seconds":30,"aspect_ratio":"9:16","status":"active","created_by":"u1","archived_by":null,"archived_at":null,"created_at":"t0","updated_at":"t1","version":1,"budget_id":"b1","limit_fen":700,"spent_fen":0,"reserved_fen":0,"uncertain_fen":0,"overage_fen":0,"remaining_fen":700,"budget_status":"active","billing_exception":false,"hard_cap_fen":1000}"#
        let video = try decoder.decode(VideoDTO.self, from: Data(videoJSON.utf8))
        XCTAssertEqual(video.budgetId, "b1")
        XCTAssertEqual(video.limitFen, 700)
        XCTAssertEqual(video.status, "active")
        XCTAssertEqual(video.budgetStatus, "active")
        let assetJSON = #"{"id":"a1","project_id":"p1","video_id":"v1","name":"图片","original_filename":"image.png","media_type":"image/png","kind":"image","size_bytes":162,"sha256":"abc","object_key":"tenants/t/assets/ab/abc.png","media_metadata":{"width":64,"height":48},"status":"active","source":"local_upload","created_by":"u1","archived_by":null,"archived_at":null,"created_at":"t0","updated_at":"t1","version":1,"active_authorization_count":1,"expiring_authorization_count":0,"authorization_state":"authorized"}"#
        let asset = try decoder.decode(AssetDTO.self, from: Data(assetJSON.utf8))
        XCTAssertEqual(asset.kind, "image")
        XCTAssertEqual(asset.mediaMetadata["width"], .number(64))
        XCTAssertEqual(asset.activeAuthorizationCount, 1)
        let grantJSON = #"{"id":"g1","asset_id":"a1","subject_type":"person","subject_name":"模特甲","scopes":["edit","publish"],"valid_from":"t0","valid_until":null,"evidence_ref":"vault://x","notes":"","status":"active","record_status":"active","granted_by":"u1","revoked_by":null,"revoked_at":null,"revoke_reason":null,"created_at":"t0","updated_at":"t0"}"#
        let grant = try decoder.decode(AuthorizationGrantDTO.self, from: Data(grantJSON.utf8))
        XCTAssertEqual(grant.scopes, ["edit", "publish"])
        XCTAssertEqual(AuthorizationLabels.status(grant.status), "生效中")
        XCTAssertEqual(MediaFormat.bytes(1024), "1 KB")
        XCTAssertEqual(MediaFormat.bytes(162), "162 B")
    }

    func testVideoUpdateEncodingOmitsNilFieldsAndEncodesExplicitDurationClear() throws {
        let request = VideoUpdateRequest(
            title: "新标题", description: nil, targetDurationSeconds: nil, aspectRatio: nil,
            clearsTargetDuration: true
        )
        let data = try JSONEncoder().encode(request)
        let object = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        XCTAssertEqual(object["title"] as? String, "新标题")
        XCTAssertNil(object["description"])
        XCTAssertNil(object["aspectRatio"])
        XCTAssertTrue(object["targetDurationSeconds"] is NSNull)
    }
}
