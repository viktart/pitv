// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "PiTVKit",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [.library(name: "PiTVKit", targets: ["PiTVKit"])],
    targets: [
        .target(name: "PiTVKit"),
        .testTarget(name: "PiTVKitTests", dependencies: ["PiTVKit"]),
    ]
)
