import SwiftUI
import YunjianCore

@main
@MainActor
struct YunjianDesktopApp: App {
    private let services: AppServices
    @StateObject private var session: SessionViewModel

    init() {
        let services = AppBootstrap.makeServices()
        self.services = services
        _session = StateObject(wrappedValue: SessionViewModel(services: services))
    }

    var body: some Scene {
        WindowGroup {
            LaunchRootView(session: session, services: services)
                .frame(minWidth: 1080, minHeight: 720)
        }
        .defaultSize(width: 1380, height: 880)
        .windowResizability(.contentMinSize)
    }
}
