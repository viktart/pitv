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
