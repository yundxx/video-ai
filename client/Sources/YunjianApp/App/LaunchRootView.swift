import SwiftUI
import YunjianCore

struct LaunchRootView: View {
    @ObservedObject var session: SessionViewModel
    let services: AppServices
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @StateObject private var intro = IntroPresentationModel()

    private var forceSkip: Bool {
        ProcessInfo.processInfo.environment["CLOUDCUT_SKIP_INTRO"] == "1"
    }

    var body: some View {
        ZStack {
            AppRootView(session: session, services: services)
                .opacity(intro.isPresenting ? 0 : 1)
                .allowsHitTesting(!intro.isPresenting)
                .accessibilityHidden(intro.isPresenting)

            if intro.isPresenting {
                IntroWebView { reason in intro.finish(reason) }
                    .ignoresSafeArea()
                    .transition(.opacity)
                    .zIndex(10)
            }
        }
        .background(Color(red: 0.008, green: 0.024, blue: 0.067))
        .animation(reduceMotion ? nil : .easeOut(duration: 0.24), value: intro.isPresenting)
        .task {
            intro.begin(reduceMotion: reduceMotion, forceSkip: forceSkip)
            await session.restore()
        }
        .preferredColorScheme(.light)
    }
}
