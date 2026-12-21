import XCTest

// The active CLT ships no XCTest SDK. This runner is compiled together with the real XCTestCase
// source against Swift.org's swift-corelibs-xctest so the same seven XCTest methods execute.
extension AppModelTests {
    static var allTests: [(String, (AppModelTests) -> () throws -> Void)] {
        [
            ("testDesktopNavigationKeepsTenConfirmedDestinations", testDesktopNavigationKeepsTenConfirmedDestinations),
            ("testDefaultAPIConfigurationMatchesLocalBackendContract", testDefaultAPIConfigurationMatchesLocalBackendContract),
            ("testAPIConfigurationNormalizesPrefixSlashes", testAPIConfigurationNormalizesPrefixSlashes),
            ("testIntroPolicyIsOneLaunchAndRespectsReducedMotion", testIntroPolicyIsOneLaunchAndRespectsReducedMotion),
            ("testMoneyDisplayKeepsTwoDecimalYuanFromFen", testMoneyDisplayKeepsTwoDecimalYuanFromFen),
            ("testTaskPayloadMatchesLegacyBackendCreateSchema", testTaskPayloadMatchesLegacyBackendCreateSchema),
            ("testJSONValueRoundTripsNestedPayloads", testJSONValueRoundTripsNestedPayloads),
            ("testWorkspacePermissionsMatchConfirmedM1Matrix", testWorkspacePermissionsMatchConfirmedM1Matrix),
            ("testWorkspaceProjectVideoAssetAndGrantDTOsDecode", testWorkspaceProjectVideoAssetAndGrantDTOsDecode),
            ("testVideoUpdateEncodingOmitsNilFieldsAndEncodesExplicitDurationClear", testVideoUpdateEncodingOmitsNilFieldsAndEncodesExplicitDurationClear),
            ("testM11AssetVersionSourceDTOsAndVersionBoundGrantEncoding", testM11AssetVersionSourceDTOsAndVersionBoundGrantEncoding),
            ("testM2WorkflowRunTaskAndReviewDTOsDecodeAndEncodeInput", testM2WorkflowRunTaskAndReviewDTOsDecodeAndEncodeInput)
        ]
    }
}

XCTMain([
    testCase(AppModelTests.allTests)
])
