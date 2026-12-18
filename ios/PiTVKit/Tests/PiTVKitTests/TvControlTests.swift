import Foundation
import Testing
@testable import PiTVKit

nonisolated(unsafe) private let tvCases: [String: Any] = {
    var url = URL(fileURLWithPath: #filePath)
    for _ in 0..<5 { url.deleteLastPathComponent() }
    let data = try! Data(contentsOf: url.appendingPathComponent("protocol/tv-control-cases.json"))
    return try! JSONSerialization.jsonObject(with: data) as! [String: Any]
}()

@Test func tvControlMethodFollowsTheSharedTable() {
    for c in tvCases["methods"] as! [[String: Any]] {
        let cec = c["cec"] as? Bool
        let got = TvControl.method(cecAvailable: cec, hasEmitter: c["emitter"] as! Bool, hasIrSet: c["ir"] as! Bool)
        #expect(got.rawValue == c["method"] as? String, "\(c["name"]!)")
    }
    let reasons = tvCases["reasons"] as! [String: String]
    #expect(TvControl.unavailableReason == reasons["none"])
}
