import AppKit
import SwiftUI
import WebKit
import YunjianCore

/// WKWebView is confined to this one-shot particle intro. Product screens are native SwiftUI.
struct IntroWebView: NSViewRepresentable {
    let onFinish: (String) -> Void

    func makeCoordinator() -> Coordinator {
        Coordinator(onFinish: onFinish)
    }

    func makeNSView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.userContentController.add(context.coordinator, name: "cloudcutIntro")
        configuration.mediaTypesRequiringUserActionForPlayback = []
        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = context.coordinator
        webView.underPageBackgroundColor = NSColor(red: 0.008, green: 0.024, blue: 0.067, alpha: 1)
        webView.allowsMagnification = false
        context.coordinator.webView = webView
        let fallback = DispatchWorkItem { [weak coordinator = context.coordinator] in
            coordinator?.finish("native_fallback_timeout")
        }
        context.coordinator.fallback = fallback
        DispatchQueue.main.asyncAfter(deadline: .now() + IntroPolicy.nativeFallbackSeconds, execute: fallback)

        guard let url = Self.introResourceURL() else {
            context.coordinator.finish("resource_missing")
            return webView
        }
        webView.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
        return webView
    }

    private static func introResourceURL() -> URL? {
        // Packaged .app puts the SwiftPM resource bundle in Contents/Resources; bare `swift run`
        // resolves Bundle.module next to the executable. Prefer the packaged copy when present.
        if let resources = Bundle.main.resourceURL {
            let packaged = resources.appendingPathComponent("YunjianDesktop_YunjianApp.bundle")
            if let bundle = Bundle(url: packaged),
               let url = bundle.url(forResource: "intro", withExtension: "html") {
                return url
            }
        }
        return Bundle.module.url(forResource: "intro", withExtension: "html", subdirectory: "Intro")
            ?? Bundle.module.url(forResource: "intro", withExtension: "html")
    }

    func updateNSView(_ nsView: WKWebView, context: Context) {}

    static func dismantleNSView(_ nsView: WKWebView, coordinator: Coordinator) {
        coordinator.finish("dismantled")
        coordinator.fallback?.cancel()
        nsView.configuration.userContentController.removeScriptMessageHandler(forName: "cloudcutIntro")
        nsView.navigationDelegate = nil
    }

    @MainActor
    final class Coordinator: NSObject, WKScriptMessageHandler, WKNavigationDelegate {
        private let onFinish: (String) -> Void
        weak var webView: WKWebView?
        var fallback: DispatchWorkItem?
        private var finished = false

        init(onFinish: @escaping (String) -> Void) {
            self.onFinish = onFinish
        }

        func finish(_ reason: String) {
            guard !finished else { return }
            finished = true
            fallback?.cancel()
            onFinish(reason)
        }

        func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
            guard message.name == "cloudcutIntro" else { return }
            let reason = (message.body as? [String: Any])?["reason"] as? String ?? "script_message"
            finish(reason)
        }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
            finish("navigation_error")
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
            finish("provisional_navigation_error")
        }

        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
            finish("web_content_process_terminated")
        }
    }
}
