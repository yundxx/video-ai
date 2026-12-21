import AppKit
import CoreImage
import Foundation
import Vision

func rectArray(_ boxes: [VNRectangleObservation]) -> [[String: Double]] {
    boxes.map { rectDictionary($0.boundingBox) }
}
func rectDictionary(_ box: CGRect) -> [String: Double] {
    ["x": box.origin.x, "y": box.origin.y, "width": box.width, "height": box.height]
}

let args = CommandLine.arguments
guard args.count >= 3, ["analyze", "matte"].contains(args[1]) else {
    fputs("usage: cloudcut-vision analyze IMAGE | matte IMAGE OUTPUT.png\n", stderr)
    exit(2)
}
let url = URL(fileURLWithPath: args[2])
guard let image = NSImage(contentsOf: url),
      let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
    fputs("image decode failed\n", stderr)
    exit(3)
}
let handler = VNImageRequestHandler(cgImage: cg, options: [:])
if args[1] == "matte" {
    guard args.count >= 4 else { fputs("matte requires output png\n", stderr); exit(2) }
    let maskRequest = VNGenerateForegroundInstanceMaskRequest()
    do {
        try handler.perform([maskRequest])
        guard let observation = maskRequest.results?.first else {
            fputs("foreground instance mask unavailable\n", stderr)
            exit(5)
        }
        let all = observation.allInstances
        guard !all.isEmpty else {
            fputs("no foreground instance detected\n", stderr)
            exit(6)
        }
        let buffer = try observation.generateScaledMaskForImage(forInstances: all, from: handler)
        let ci = CIImage(cvPixelBuffer: buffer)
        let rep = NSBitmapImageRep(ciImage: ci)
        guard let png = rep.representation(using: .png, properties: [:]) else {
            fputs("mask png encode failed\n", stderr)
            exit(7)
        }
        try png.write(to: URL(fileURLWithPath: args[3]))
        let output: [String: Any] = ["engine": "apple_vision_foreground_mask", "instances": all.count,
                                      "width": CVPixelBufferGetWidth(buffer), "height": CVPixelBufferGetHeight(buffer),
                                      "png_bytes": png.count, "network_calls": 0]
        print(String(data: try JSONSerialization.data(withJSONObject: output, options: [.sortedKeys]), encoding: .utf8)!)
        exit(0)
    } catch {
        fputs("foreground mask failed: \(error)\n", stderr)
        exit(8)
    }
}
let faces = VNDetectFaceRectanglesRequest()
let saliency = VNGenerateAttentionBasedSaliencyImageRequest()
let ocr = VNRecognizeTextRequest()
ocr.recognitionLevel = .accurate
ocr.recognitionLanguages = ["zh-Hans", "en-US"]
ocr.usesLanguageCorrection = true
do {
    try handler.perform([faces, saliency, ocr])
    let faceBoxes = (faces.results ?? []).map { rectDictionary($0.boundingBox) }
    let salient = (saliency.results?.first as? VNSaliencyImageObservation)?.salientObjects ?? []
    let ocrLines: [[String: Any]] = (ocr.results ?? []).compactMap { item in
        guard let candidate = item.topCandidates(1).first else { return nil }
        return ["text": candidate.string, "confidence": candidate.confidence,
                "x": item.boundingBox.origin.x, "y": item.boundingBox.origin.y,
                "width": item.boundingBox.width, "height": item.boundingBox.height]
    }
    // A deterministic focus box: prefer detected faces, then attention saliency, then center.
    var focus: [String: Double] = ["x": 0.1, "y": 0.1, "width": 0.8, "height": 0.8]
    if let first = faceBoxes.first {
        let margin = 0.08
        focus = ["x": max(0, first["x"]! - margin), "y": max(0, first["y"]! - margin),
                 "width": min(1, first["width"]! + margin * 2), "height": min(1, first["height"]! + margin * 2)]
    } else if let object = salient.first {
        focus = ["x": max(0, object.boundingBox.origin.x), "y": max(0, object.boundingBox.origin.y),
                 "width": min(1, object.boundingBox.width), "height": min(1, object.boundingBox.height)]
    }
    let output: [String: Any] = ["engine": "apple_vision_local", "image_width": cg.width, "image_height": cg.height,
                                  "faces": faceBoxes, "salient_boxes": rectArray(salient), "focus_box": focus,
                                  "ocr_lines": ocrLines, "network_calls": 0]
    let data = try JSONSerialization.data(withJSONObject: output, options: [.sortedKeys])
    print(String(data: data, encoding: .utf8)!)
} catch {
    fputs("vision request failed: \(error)\n", stderr)
    exit(4)
}
