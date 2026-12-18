import Foundation
import Testing
@testable import PiTVKit

private actor Log {
    var lines: [String] = []
    func add(_ cmd: String, _ args: JSONValue) {
        guard case .object(let o) = args else { return }
        lines.append([o["op"]?.stringValue, o["kind"]?.stringValue, o["activity_id"]?.stringValue, o["env"]?.stringValue].compactMap { $0 }.joined(separator: " "))
    }
}

private func registrar(_ log: Log) -> PushRegistrar {
    PushRegistrar(environment: "sandbox") { cmd, args in await log.add(cmd, args); return true }
}

@Test func nothingIsSentWhilePushIsOffOnTheHubOrInTheBuildOrBySwitch() async {
    let log = Log(); let r = registrar(log)
    await r.startTokenChanged("aa"); await r.cardTokenChanged(activityId: "A", hex: "bb")
    for (hub, built, opt) in [(false, true, true), (true, false, true), (true, true, false)] {
        await r.setActive(hubEnabled: hub, builtWithPush: built, userOptIn: opt)
    }
    #expect(await log.lines.isEmpty)
    #expect(await !r.active)
}

@Test func whenPushBecomesActiveTheTokensAlreadyKnownAreRegistered() async {
    let log = Log(); let r = registrar(log)
    await r.startTokenChanged("aa"); await r.cardTokenChanged(activityId: "A", hex: "bb")
    await r.setActive(hubEnabled: true, builtWithPush: true, userOptIn: true)
    #expect(await log.lines == ["register start sandbox", "register update A sandbox"])
}

@Test func aChangedTokenIsRegisteredAgainAndAnUnchangedOneIsNot() async {
    let log = Log(); let r = registrar(log)
    await r.setActive(hubEnabled: true, builtWithPush: true, userOptIn: true)
    await r.startTokenChanged("aa"); await r.startTokenChanged("aa"); await r.startTokenChanged("cc")
    #expect(await log.lines == ["register start sandbox", "register start sandbox"])
}

@Test func anEndedCardIsUnregisteredAndOptingOutUnregistersEverything() async {
    let log = Log(); let r = registrar(log)
    await r.setActive(hubEnabled: true, builtWithPush: true, userOptIn: true)
    await r.startTokenChanged("aa"); await r.cardTokenChanged(activityId: "A", hex: "bb")
    await r.cardEnded(activityId: "A")
    await r.cardTokenChanged(activityId: "B", hex: "dd")
    await r.setActive(hubEnabled: true, builtWithPush: true, userOptIn: false)
    let lines = await log.lines
    #expect(lines.contains("unregister update A") && lines.contains("unregister start") && lines.contains("unregister update B"))
}

@Test func afterAHubRestartEverythingIsSaidAgain() async {
    let log = Log(); let r = registrar(log)
    await r.setActive(hubEnabled: true, builtWithPush: true, userOptIn: true)
    await r.startTokenChanged("aa")
    await r.hubReconnected()
    #expect(await log.lines == ["register start sandbox", "register start sandbox"])
}
