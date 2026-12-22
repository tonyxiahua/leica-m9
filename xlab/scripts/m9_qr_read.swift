// Reads the QR codes in a picture with macOS's Vision framework and prints one payload a line.
//     swift scripts/m9_qr_read.swift PICTURE.png
// Used to check scripts/m9_qr.py and the emulator's screenshot of the about page with a decoder that is not our code.
import AppKit
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count == 2, let image = NSImage(contentsOfFile: args[1]),
      let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
    FileHandle.standardError.write("usage: m9_qr_read.swift PICTURE\n".data(using: .utf8)!)
    exit(2)
}
let request = VNDetectBarcodesRequest()
request.symbologies = [.qr]
do {
    try VNImageRequestHandler(cgImage: cg, options: [:]).perform([request])
} catch {
    FileHandle.standardError.write("Vision: \(error)\n".data(using: .utf8)!)
    exit(1)
}
let found = (request.results ?? []).compactMap { $0.payloadStringValue }
for s in found { print(s) }
exit(found.isEmpty ? 1 : 0)
