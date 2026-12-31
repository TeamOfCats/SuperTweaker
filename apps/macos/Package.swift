// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "SuperTweaker",
    platforms: [.macOS(.v13)],
    products: [
        .executable(name: "SuperTweaker", targets: ["SuperTweaker"]),
        .library(name: "SuperTweakerCore", targets: ["SuperTweakerCore"]),
    ],
    targets: [
        .target(
            name: "SuperTweakerCore",
            path: "Sources/SuperTweakerCore"
        ),
        .executableTarget(
            name: "SuperTweaker",
            dependencies: ["SuperTweakerCore"],
            path: "Sources/SuperTweaker"
        ),
        .testTarget(
            name: "SuperTweakerCoreTests",
            dependencies: ["SuperTweakerCore"],
            path: "Tests/SuperTweakerCoreTests"
        ),
    ]
)
