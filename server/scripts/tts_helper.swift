import AVFoundation
import Foundation

let args = CommandLine.arguments
guard args.count >= 4 else {
    fputs("usage: cloudcut-tts TEXT OUTPUT.wav [zh-CN]\n", stderr)
    exit(2)
}
let text = args[1]
let outputURL = URL(fileURLWithPath: args[2])
let language = args.count >= 4 ? args[3] : "zh-CN"
try? FileManager.default.removeItem(at: outputURL)
guard let voice = AVSpeechSynthesisVoice(language: language) ?? AVSpeechSynthesisVoice(language: "zh-CN") else {
    fputs("no local speech voice available\n", stderr)
    exit(3)
}
let synth = AVSpeechSynthesizer()
let utterance = AVSpeechUtterance(string: text)
utterance.voice = voice
utterance.rate = AVSpeechUtteranceDefaultSpeechRate
utterance.pitchMultiplier = 1.0
utterance.volume = 1.0
var file: AVAudioFile?
var frames: AVAudioFrameCount = 0
var lastFrameDate = Date()
var finished = false
synth.write(utterance) { buffer in
    guard let pcm = buffer as? AVAudioPCMBuffer else { return }
    if pcm.frameLength == 0 {
        finished = true
        return
    }
    do {
        if file == nil {
            let settings: [String: Any] = [
                AVFormatIDKey: kAudioFormatLinearPCM,
                AVSampleRateKey: pcm.format.sampleRate,
                AVNumberOfChannelsKey: pcm.format.channelCount,
                AVLinearPCMBitDepthKey: 16,
                AVLinearPCMIsFloatKey: false,
                AVLinearPCMIsBigEndianKey: false
            ]
            file = try AVAudioFile(forWriting: outputURL, settings: settings, commonFormat: pcm.format.commonFormat, interleaved: pcm.format.isInterleaved)
        }
        try file?.write(from: pcm)
        frames += pcm.frameLength
        lastFrameDate = Date()
    } catch {
        fputs("write failed: \(error)\n", stderr)
        finished = true
    }
}
let deadline = Date().addingTimeInterval(12)
while !finished && Date() < deadline && !(frames > 0 && Date().timeIntervalSince(lastFrameDate) > 0.8) {
    RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.05))
}
if !finished {
    fputs("tts callback did not send zero-length terminator; accepting decoded file after timeout\n", stderr)
}
file = nil
guard FileManager.default.fileExists(atPath: outputURL.path), frames > 0 else {
    fputs("tts produced no audio\n", stderr)
    exit(5)
}
let out: [String: Any] = ["engine": "apple_avspeech_local", "voice": voice.name, "voice_identifier": voice.identifier,
                          "language": voice.language, "frames": frames, "network_calls": 0, "callback_complete": finished]
let data = try JSONSerialization.data(withJSONObject: out, options: [.sortedKeys])
print(String(data: data, encoding: .utf8)!)
