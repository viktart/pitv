import Foundation

public enum ConnectionState: Equatable, Sendable {
    case offline
    case connecting
    case connected
    case reconnecting
    /// The hub revoked this device (close code 4401 or `device_revoked`).
    case revoked
}

public enum HubClientError: Error, Equatable, Sendable {
    case disconnected
    case timeout
    case hub(ApiErrorBody)
}

public struct HubClientTiming: Sendable {
    public var ackTimeout: Duration = .seconds(3)
    public var pingInterval: Duration = .seconds(5)
    public var backoffStart: Duration = .milliseconds(250)
    public var backoffMax: Duration = .seconds(2)
    public var pointerInterval: Duration = .milliseconds(8)
    public init() {}
}

/// Connection to one hub: hello, typed events, commands with acks, pings, pointer coalescing and reconnect.
public actor HubClient {
    private let url: URL
    private let token: String
    private let transport: HubTransport
    private let timing: HubClientTiming

    public private(set) var state: ConnectionState = .offline
    public private(set) var hello: Hello?

    private var connection: HubConnection?
    private var runTask: Task<Void, Never>?
    private var pingTask: Task<Void, Never>?
    private var pointerTask: Task<Void, Never>?
    private var nextId = 1
    private var pending: [Int: CheckedContinuation<Ack, Error>] = [:]
    private var eventSinks: [UUID: AsyncStream<HubEvent>.Continuation] = [:]
    private var stateSinks: [UUID: AsyncStream<ConnectionState>.Continuation] = [:]
    private var pendingMove = (dx: 0.0, dy: 0.0)
    private var pendingScroll = (dx: 0.0, dy: 0.0)
    public private(set) var coalesceStats = (received: 0, sent: 0)

    public init(url: URL, token: String, transport: HubTransport = URLSessionTransport(), timing: HubClientTiming = .init()) {
        self.url = url; self.token = token; self.transport = transport; self.timing = timing
    }

    // MARK: streams

    public func events() -> AsyncStream<HubEvent> {
        let id = UUID()
        return AsyncStream { cont in
            eventSinks[id] = cont
            cont.onTermination = { [weak self] _ in Task { await self?.removeEventSink(id) } }
        }
    }

    public func states() -> AsyncStream<ConnectionState> {
        let id = UUID()
        return AsyncStream { cont in
            stateSinks[id] = cont
            cont.yield(state)
            cont.onTermination = { [weak self] _ in Task { await self?.removeStateSink(id) } }
        }
    }

    private func removeEventSink(_ id: UUID) { eventSinks[id] = nil }
    private func removeStateSink(_ id: UUID) { stateSinks[id] = nil }

    private func setState(_ s: ConnectionState) {
        guard s != state else { return }
        state = s
        for c in stateSinks.values { c.yield(s) }
    }

    // MARK: lifecycle

    /// Starts connecting (and reconnecting). Returns immediately.
    public func start() {
        guard runTask == nil else { return }
        runTask = Task { await self.runLoop() }
    }

    public func stop() async {
        runTask?.cancel(); runTask = nil
        pingTask?.cancel(); pointerTask?.cancel()
        await connection?.close()
        connection = nil
        failPending()
        setState(.offline)
    }

    private func runLoop() async {
        var delay = timing.backoffStart
        var first = true
        while !Task.isCancelled {
            setState(first ? .connecting : .reconnecting)
            first = false
            do {
                let conn = try await transport.connect(url: url, token: token)
                connection = conn
                let sawHello = await readFrames(conn)
                if sawHello { delay = timing.backoffStart }
            } catch { /* fall through to backoff */ }
            connection = nil
            failPending()
            pingTask?.cancel(); pointerTask?.cancel()
            if state == .revoked || Task.isCancelled { return }
            setState(.reconnecting)
            try? await Task.sleep(for: delay)
            delay = min(delay * 2, timing.backoffMax)
        }
    }

    /// Returns true if a `hello` arrived on this connection.
    private func readFrames(_ conn: HubConnection) async -> Bool {
        var sawHello = false
        do {
            for try await frame in conn.frames {
                guard let msg = try? JSONDecoder().decode(ServerMessage.self, from: Data(frame.utf8)) else { continue }
                switch msg {
                case .hello(let h):
                    hello = h; sawHello = true
                    setState(.connected)
                    startPing(conn); startPointerLoop(conn)
                case .ack(let a): pending.removeValue(forKey: a.id)?.resume(returning: a)
                case .event(let e):
                    if case .deviceRevoked(let id) = e, id == hello?.deviceId { setState(.revoked) }
                    for c in eventSinks.values { c.yield(e) }
                case .pong, .unknown: break
                }
            }
        } catch { /* closed */ }
        if await conn.closeCode == 4401 { setState(.revoked) }
        return sawHello
    }

    private func failPending() {
        let p = pending; pending = [:]
        for c in p.values { c.resume(throwing: HubClientError.disconnected) }
    }

    // MARK: commands

    @discardableResult
    public func send(_ name: String, _ args: JSONValue = .object([:]), timeout: Duration? = nil) async throws -> Ack {
        guard state == .connected, let conn = connection else { throw HubClientError.disconnected }
        let id = nextId; nextId += 1
        let text = try encode(.cmd(id: id, name: name, args: args))
        let wait = timeout ?? timing.ackTimeout // pairing a Bluetooth speaker takes much longer than a key press
        let timer = Task { [weak self] in
            try? await Task.sleep(for: wait)
            await self?.expire(id)
        }
        defer { timer.cancel() }
        let ack: Ack = try await withCheckedThrowingContinuation { cont in
            pending[id] = cont
            Task {
                do { try await conn.send(text) } catch { self.fail(id, HubClientError.disconnected) }
            }
        }
        if !ack.ok, let e = ack.error { throw HubClientError.hub(e) }
        return ack
    }

    private func expire(_ id: Int) { pending.removeValue(forKey: id)?.resume(throwing: HubClientError.timeout) }
    private func fail(_ id: Int, _ error: Error) { pending.removeValue(forKey: id)?.resume(throwing: error) }

    private func encode(_ m: ClientMessage) throws -> String {
        String(decoding: try JSONEncoder().encode(m), as: UTF8.self)
    }

    // MARK: pointer channel (coalesced to at most 1 / pointerInterval)

    public func movePointer(dx: Double, dy: Double) { pendingMove.dx += dx; pendingMove.dy += dy; coalesceStats.received += 1 }
    public func scrollPointer(dx: Double, dy: Double) { pendingScroll.dx += dx; pendingScroll.dy += dy; coalesceStats.received += 1 }

    /// Buttons are sent immediately, after flushing pending motion so the order is preserved.
    public func button(_ b: MouseButton, _ a: ButtonAction) async {
        guard let conn = connection, state == .connected else { return }
        await flushPointer(conn)
        if let text = try? encode(.button(b, a)) { try? await conn.send(text) }
    }

    private func startPointerLoop(_ conn: HubConnection) {
        pointerTask?.cancel()
        let interval = timing.pointerInterval
        pointerTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: interval)
                await self?.flushPointer(conn)
            }
        }
    }

    private func flushPointer(_ conn: HubConnection) async {
        let mv = pendingMove, sc = pendingScroll
        pendingMove = (0, 0); pendingScroll = (0, 0)
        if mv.dx != 0 || mv.dy != 0, let t = try? encode(.move(dx: mv.dx, dy: mv.dy)) { coalesceStats.sent += 1; try? await conn.send(t) }
        if sc.dx != 0 || sc.dy != 0, let t = try? encode(.scroll(dx: sc.dx, dy: sc.dy)) { coalesceStats.sent += 1; try? await conn.send(t) }
    }

    // MARK: ping

    private func startPing(_ conn: HubConnection) {
        pingTask?.cancel()
        let interval = timing.pingInterval
        pingTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: interval)
                guard let self else { return }
                let now = Int64(Date().timeIntervalSince1970 * 1000)
                if let t = try? await self.encodePing(now) { try? await conn.send(t) }
            }
        }
    }

    private func encodePing(_ ts: Int64) throws -> String { try encode(.ping(ts: ts)) }
}
