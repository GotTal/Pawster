import XCTest
@testable import Pawster

final class ConnectionDiagnosticTests: XCTestCase {
    func testNumericCallbackPreservesPendingPhaseAndCandidate() throws {
        let buffer = ConnectionDiagnosticBuffer()
        withExtendedLifetime(buffer) {
            ConnectionDiagnosticBuffer.callback(Unmanaged.passUnretained(buffer).toOpaque(), 42, 2, 0x0A070003, 1, 5, 3, 2500)
        }
        let event = try XCTUnwrap(buffer.events.first)
        XCTAssertEqual(event.peer, "10.7.0.3")
        XCTAssertEqual(event.stage, "RemoteXPC"); XCTAssertEqual(event.result, "timedOut")
        XCTAssertTrue(event.text.contains("attempt=2")); XCTAssertTrue(event.text.contains("elapsed_ms=2500"))
    }
    func testUnknownEnumsAndPublicPeersAreRejected() {
        let cases: [(UInt32, UInt32, UInt32, UInt32)] = [(1, 10, 1, 0x0A070001), (4, 2, 1, 0x0A070001), (1, 2, 6, 0x0A070001), (1, 2, 1, 0x08080808), (1, 2, 1, 0x7F000001)]
        for fields in cases {
            XCTAssertNil(ConnectionDiagnostic(operation: 1, attempt: 1, peer: fields.3, transport: fields.0, stage: fields.1, result: fields.2, milliseconds: 1))
        }
        XCTAssertNil(ConnectionDiagnostic(operation: 1, attempt: 1, peer: 0x0A070001, transport: 1, stage: 0, result: 0, milliseconds: 0))
    }
    func testBufferBoundsAndCancellationSurviveExportFormatting() throws {
        let buffer = ConnectionDiagnosticBuffer()
        for id in 1...300 {
            buffer.append(try XCTUnwrap(ConnectionDiagnostic(operation: UInt64(id), attempt: 0, peer: 0, transport: 0, stage: 0, result: 4, milliseconds: 180000)))
        }
        XCTAssertEqual(buffer.events.count, 256)
        XCTAssertEqual(buffer.events.first?.operation, 45)
        XCTAssertTrue(try XCTUnwrap(buffer.events.last).text.contains("result=cancelled"))
    }
}
