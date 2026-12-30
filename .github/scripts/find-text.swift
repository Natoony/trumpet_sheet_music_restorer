// Usage: swift find-text.swift screenshot.png "text"
// Succeeds when the text can be read in the picture, so a blank screen fails the build.
import AppKit
import Vision

let image = NSImage(contentsOfFile: CommandLine.arguments[1])!
    .cgImage(forProposedRect: nil, context: nil, hints: nil)!
let request = VNRecognizeTextRequest()
try VNImageRequestHandler(cgImage: image).perform([request])
let seen = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: " ")
print("::notice title=Text on the screen::\(seen)")
exit(seen.localizedCaseInsensitiveContains(CommandLine.arguments[2]) ? 0 : 1)
