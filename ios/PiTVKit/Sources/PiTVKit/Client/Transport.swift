import Foundation

/// Text-frame WebSocket abstraction so `HubClient` is testable without a network.
public protocol HubTransport: Sendable {
    /// Opens the socket. Throws if it cannot connect.
    func connect(url: URL, token: String) async throws -> HubConnection
}

public protocol HubConnection: Sendable {
    func send(_ text: String) async throws
    /// Frames from the hub. The stream ends (finishes or throws) when the socket closes.
    var frames: AsyncThrowingStream<String, Error> { get }
    /// Close code if the hub closed with one (e.g. 4401 revoked, 4408 idle).
    var closeCode: Int? { get async }
    func close() async
}

public enum TransportError: Error, Equatable { case closed(code: Int?) }

// MARK: - URLSession

public struct URLSessionTransport: HubTransport {
    private let session: URLSession
    public init(pinnedFingerprint: String? = nil) { session = CertificatePinning.session(pinned: pinnedFingerprint) }

    public func connect(url: URL, token: String) async throws -> HubConnection {
        var req = URLRequest(url: url)
        req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        let task = session.webSocketTask(with: req)
        task.resume()
        return URLSessionConnection(task: task)
    }
}

final class URLSessionConnection: HubConnection, @unchecked Sendable {
    private let task: URLSessionWebSocketTask
    init(task: URLSessionWebSocketTask) { self.task = task }

    func send(_ text: String) async throws { try await task.send(.string(text)) }

    var frames: AsyncThrowingStream<String, Error> {
        AsyncThrowingStream { cont in
            let reader = Task {
                do {
                    while true {
                        switch try await task.receive() {
                        case .string(let s): cont.yield(s)
                        case .data(let d): cont.yield(String(decoding: d, as: UTF8.self))
                        @unknown default: break
                        }
                    }
                } catch { cont.finish(throwing: TransportError.closed(code: Int(task.closeCode.rawValue))) }
            }
            cont.onTermination = { _ in reader.cancel() }
        }
    }

    var closeCode: Int? { get async { task.closeCode == .invalid ? nil : Int(task.closeCode.rawValue) } }
    func close() async { task.cancel(with: .goingAway, reason: nil) }
}

// MARK: - Fake (tests, previews)

public actor FakeHubServer {
    public private(set) var sent: [String] = []
    private var continuation: AsyncThrowingStream<String, Error>.Continuation?
    private var failNextConnects = 0
    public private(set) var connects = 0
    public var onSend: (@Sendable (String) -> [String])?
    private var code: Int?

    public init() {}
    public func setFailNextConnects(_ n: Int) { failNextConnects = n }
    public func setOnSend(_ f: (@Sendable (String) -> [String])?) { onSend = f }

    func open() throws -> AsyncThrowingStream<String, Error> {
        connects += 1
        if failNextConnects > 0 { failNextConnects -= 1; throw TransportError.closed(code: nil) }
        code = nil
        var cont: AsyncThrowingStream<String, Error>.Continuation!
        let stream = AsyncThrowingStream<String, Error> { cont = $0 }
        continuation = cont
        return stream
    }

    func record(_ text: String) {
        sent.append(text)
        if let replies = onSend?(text) { for r in replies { continuation?.yield(r) } }
    }

    /// Push a frame to the client.
    public func push(_ text: String) { continuation?.yield(text) }
    /// Simulate the hub closing the socket.
    public func drop(code: Int? = nil) { self.code = code; continuation?.finish(throwing: TransportError.closed(code: code)); continuation = nil }
    func closeCodeValue() -> Int? { code }
}

public struct FakeTransport: HubTransport {
    public let server: FakeHubServer
    public init(server: FakeHubServer) { self.server = server }

    public func connect(url: URL, token: String) async throws -> HubConnection {
        FakeConnection(server: server, frames: try await server.open())
    }
}

struct FakeConnection: HubConnection {
    let server: FakeHubServer
    let frames: AsyncThrowingStream<String, Error>
    func send(_ text: String) async throws { await server.record(text) }
    var closeCode: Int? { get async { await server.closeCodeValue() } }
    func close() async { await server.drop() }
}
