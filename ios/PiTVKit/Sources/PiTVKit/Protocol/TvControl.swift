import Foundation

/// How a client reaches the TV (E10-S12, FR-CTRL-10). iPhones and browsers have no infrared emitter, so for them the answer is
/// `.cec` or `.none`. Same rule and test table (`protocol/tv-control-cases.json`) as `:core` and the web client.
public enum TvControl {
    public enum Method: String, Equatable, Sendable { case cec, infrared, setup, none }

    /// - Parameters:
    ///   - cecAvailable: `state.tv.cec_available`, or nil before the hub's state is known.
    ///   - hasEmitter: this phone can transmit infrared.
    ///   - hasIrSet: the hub (or this phone's cache) has a code set for this TV.
    public static func method(cecAvailable: Bool?, hasEmitter: Bool, hasIrSet: Bool) -> Method {
        if cecAvailable == true { return .cec }
        guard hasEmitter else { return .none }
        if hasIrSet { return .infrared }
        return cecAvailable == false ? .setup : .none
    }

    /// What Settings says instead of buttons when there is nothing to press.
    public static let unavailableReason = "TV control isn't available: the TV doesn't answer HDMI-CEC and this phone has no infrared."
}
