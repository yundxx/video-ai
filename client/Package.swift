// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "YunjianDesktop",
    platforms: [.macOS(.v14)],
    products: [
        .library(name: "YunjianCore", targets: ["YunjianCore"]),
        .executable(name: "YunjianApp", targets: ["YunjianApp"])
    ],
    targets: [
        .target(name: "YunjianCore"),
        .executableTarget(name: "YunjianApp", dependencies: ["YunjianCore"]),
        .testTarget(name: "YunjianCoreTests", dependencies: ["YunjianCore"])
    ]
)
