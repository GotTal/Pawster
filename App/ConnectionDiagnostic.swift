import Foundation

/// The native bridge accepts numbers only, so arbitrary error/credential text
/// cannot enter this diagnostic channel. Labels are a closed local vocabulary.
struct ConnectionDiagnostic: Sendable {
    let operation: UInt64
    let attempt: UInt32
    let peer: String?
    let transport: String
    let stage: String
    let result: String
    let milliseconds: UInt64

    init?(operation: UInt64, attempt: UInt32, peer: UInt32, transport: UInt32, stage: UInt32, result: UInt32, milliseconds: UInt64) {
        let transports = ["query", "RemoteXPC", "rawRP", "Lockdown"]
        let stages = ["query", "attempt", "TCP", "RSD", "serviceTCP", "RemoteXPC", "pairVerify", "tunnel", "LockdownTCP", "LockdownSession"]
        let results = ["started", "succeeded", "failed", "timedOut", "cancelled", "interrupted"]
        guard operation > 0, Int(transport) < transports.count, Int(stage) < stages.count, Int(result) < results.count else { return nil }
        if stage == 0 {
            guard attempt == 0, peer == 0, transport == 0 else { return nil }
            self.peer = nil
        } else {
            guard attempt > 0, transport > 0 else { return nil }
            let address = [24, 16, 8, 0].map { String((peer >> $0) & 255) }.joined(separator: ".")
            guard let validated = try? VPNAddress.normalizedPeer(address) else { return nil }
            self.peer = validated
        }
        self.operation = operation; self.attempt = attempt
        self.transport = transports[Int(transport)]; self.stage = stages[Int(stage)]
        self.result = results[Int(result)]; self.milliseconds = milliseconds
    }
    var text: String {
        "Connection #\(operation) attempt=\(attempt) peer=\(peer ?? "none") transport=\(transport) stage=\(stage) result=\(result) elapsed_ms=\(milliseconds)"
    }
}

/// The native query is synchronous. Its borrowed context is kept alive by
/// withExtendedLifetime; callbacks copy bounded numeric records before return.
final class ConnectionDiagnosticBuffer {
    private let lock = NSLock()
    private var records: [ConnectionDiagnostic] = []
    var events: [ConnectionDiagnostic] { lock.lock(); defer { lock.unlock() }; return records }
    func append(_ event: ConnectionDiagnostic) {
        lock.lock(); defer { lock.unlock() }
        if records.count == 256 { records.removeFirst() }
        records.append(event)
    }
    static let callback: @convention(c) (UnsafeMutableRawPointer?, UInt64, UInt32, UInt32, UInt32, UInt32, UInt32, UInt64) -> Void = {
        context, operation, attempt, peer, transport, stage, result, milliseconds in
        guard let context, let event = ConnectionDiagnostic(operation: operation, attempt: attempt, peer: peer,
            transport: transport, stage: stage, result: result, milliseconds: milliseconds) else { return }
        Unmanaged<ConnectionDiagnosticBuffer>.fromOpaque(context).takeUnretainedValue().append(event)
    }
}
