import CryptoKit
import Foundation
import Security

/// Certificate pinning for the hub's self-signed certificate (E14-S02). The hub reports the SHA-256 of its DER
/// certificate in `/info` (`tls_fingerprint`, lower-case hex pairs separated by colons); the app stores it when
/// pairing and refuses any other certificate. A mismatch is a hard error, never a prompt.
public enum CertificatePinning {
    public static func fingerprint(der: Data) -> String {
        SHA256.hash(data: der).map { String(format: "%02x", $0) }.joined(separator: ":")
    }

    public static func matches(der: Data, pinned: String) -> Bool {
        fingerprint(der: der) == pinned.lowercased()
    }

    public static func session(pinned: String?) -> URLSession {
        guard let pinned else { return .shared }
        return URLSession(configuration: .ephemeral, delegate: PinningDelegate(pinned: pinned), delegateQueue: nil)
    }
}

final class PinningDelegate: NSObject, URLSessionDelegate, @unchecked Sendable {
    private let pinned: String
    init(pinned: String) { self.pinned = pinned }

    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        guard challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
              let trust = challenge.protectionSpace.serverTrust,
              let chain = SecTrustCopyCertificateChain(trust) as? [SecCertificate],
              let leaf = chain.first,
              CertificatePinning.matches(der: SecCertificateCopyData(leaf) as Data, pinned: pinned)
        else {
            completionHandler(.cancelAuthenticationChallenge, nil)
            return
        }
        completionHandler(.useCredential, URLCredential(trust: trust))
    }
}

/// Trust-on-first-use probe for pairing: accepts any certificate once, records the leaf's fingerprint, and lets the
/// caller compare it with the `tls_fingerprint` the hub reports in `/info` (a mismatch means someone else answered).
public enum TLSProbe {
    public struct Result: Sendable, Equatable { public var info: HubInfo; public var presentedFingerprint: String }

    public static func probe(host: String, port: Int) async throws -> Result {
        let delegate = CaptureDelegate()
        let session = URLSession(configuration: .ephemeral, delegate: delegate, delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        let url = URL(string: "https://\(host):\(port)/api/v1/info")!
        let (data, _) = try await session.data(from: url)
        let info = try JSONDecoder().decode(HubInfo.self, from: data)
        guard let presented = delegate.fingerprint, info.tls, let reported = info.tlsFingerprint, presented == reported.lowercased() else {
            throw HubClientError.hub(ApiErrorBody(code: "tls_mismatch", message: "The hub's certificate does not match what it reports. Not pairing.", details: nil))
        }
        return Result(info: info, presentedFingerprint: presented)
    }

    private final class CaptureDelegate: NSObject, URLSessionDelegate, @unchecked Sendable {
        private let lock = NSLock()
        private var seen: String?
        var fingerprint: String? { lock.lock(); defer { lock.unlock() }; return seen }

        func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                        completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
            guard challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
                  let trust = challenge.protectionSpace.serverTrust,
                  let leaf = (SecTrustCopyCertificateChain(trust) as? [SecCertificate])?.first else {
                completionHandler(.cancelAuthenticationChallenge, nil); return
            }
            lock.lock(); seen = CertificatePinning.fingerprint(der: SecCertificateCopyData(leaf) as Data); lock.unlock()
            completionHandler(.useCredential, URLCredential(trust: trust))
        }
    }
}
