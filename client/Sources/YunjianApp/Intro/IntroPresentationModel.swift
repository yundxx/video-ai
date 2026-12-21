import Foundation
import YunjianCore

@MainActor
final class IntroPresentationModel: ObservableObject {
    enum Phase: Equatable {
        case idle
        case playing
        case finished(String)
    }

    @Published private(set) var phase: Phase = .idle
    private var evaluated = false

    var isPresenting: Bool { phase == .playing }

    /// Called once per app process. Finishing or skipping never rewinds the state.
    func begin(reduceMotion: Bool, forceSkip: Bool) {
        guard !evaluated else { return }
        evaluated = true
        phase = IntroPolicy.shouldShow(
            reduceMotion: reduceMotion,
            forceSkip: forceSkip,
            hasAlreadyPresented: false
        ) ? .playing : .finished("policy_skip")
    }

    func finish(_ reason: String) {
        guard phase == .playing else { return }
        phase = .finished(reason)
    }
}
