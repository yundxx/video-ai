// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "YunjianDesktop",
    platforms: [.macOS(.v14)],
    products: [
        .library(name: "YunjianCore", targets: ["YunjianCore"]),
        .executable(name: "YunjianApp", targets: ["YunjianApp"]),
        .executable(name: "YunjianCoreChecks", targets: ["YunjianCoreChecks"])
    ],
    targets: [
        .target(name: "YunjianCore"),
        .executableTarget(
            name: "YunjianApp",
            dependencies: ["YunjianCore"],
            resources: [.process("Resources")]
        ),
        .executableTarget(
            name: "YunjianCoreChecks",
            dependencies: ["YunjianCore"],
            path: "Checks/YunjianCoreChecks"
        ),
        .executableTarget(
            name: "WKIntroProbe",
            path: "Checks/WKIntroProbe"
        ),
        .executableTarget(
            name: "LiveBackendChecks",
            dependencies: ["YunjianCore"],
            path: "Checks/LiveBackendChecks"
        ),
        .testTarget(name: "YunjianCoreTests", dependencies: ["YunjianCore"])
    ]
)
