import Foundation
import YunjianCore

@MainActor
enum AppBootstrap {
    static func makeServices() -> AppServices {
        let configuration = APIConfiguration.stored()
        let tokenStore = SessionTokenStore(store: KeychainCredentialStore())
        let client = APIClient(configuration: configuration, tokenStore: tokenStore)
        return AppServices(client: client)
    }
}
