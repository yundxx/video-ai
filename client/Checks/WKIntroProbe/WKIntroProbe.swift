import AppKit
import Foundation
import WebKit

/// Offscreen integration probe for the real WKWebView bridge. It does not activate or capture a UI.
@MainActor
final class ProbeDelegate: NSObject, WKScriptMessageHandler, WKNavigationDelegate {
    var completion: (String, Double) -> Void = { _, _ in }
    private let started = Date()

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == "cloudcutIntro", let body = message.body as? [String: Any] else { return }
        completion(body["reason"] as? String ?? "script_message", Date().timeIntervalSince(started))
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        completion("navigation_error", Date().timeIntervalSince(started))
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        completion("provisional_navigation_error", Date().timeIntervalSince(started))
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        completion("web_content_process_terminated", Date().timeIntervalSince(started))
    }
}

@main
struct WKIntroProbe {
    @MainActor
    static func main() {
        guard CommandLine.arguments.count >= 2 else {
            fputs("usage: WKIntroProbe /absolute/path/to/intro.html\n", stderr)
            exit(2)
        }
        let url = URL(fileURLWithPath: CommandLine.arguments[1]).standardizedFileURL
        guard FileManager.default.fileExists(atPath: url.path) else {
            fputs("intro file missing\n", stderr)
            exit(2)
        }
        let application = NSApplication.shared
        application.setActivationPolicy(.prohibited)

        let configuration = WKWebViewConfiguration()
        let delegate = ProbeDelegate()
        configuration.userContentController.add(delegate, name: "cloudcutIntro")
        configuration.mediaTypesRequiringUserActionForPlayback = []
        let webView = WKWebView(frame: NSRect(x: 0, y: 0, width: 960, height: 600), configuration: configuration)
        webView.navigationDelegate = delegate
        var result: (reason: String, wallSeconds: Double)?
        delegate.completion = { reason, wall in
            if result == nil { result = (reason, wall) }
        }
        webView.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
        let deadline = Date().addingTimeInterval(11.5)
        while result == nil && Date() < deadline {
            RunLoop.main.run(until: Date().addingTimeInterval(0.05))
        }
        guard let observed = result else {
            fputs("WKIntroProbe: timed out without bridge message\n", stderr)
            exit(1)
        }
        var domJSON = "{}"
        var domDone = false
        webView.evaluateJavaScript(
            "JSON.stringify({text:document.body.innerText.trim(),canvas:document.querySelectorAll('canvas').length,interactive:document.querySelectorAll('button,a,input,select,textarea,video,img').length,error:window.__cloudcutIntroError||null})"
        ) { value, _ in
            domJSON = value as? String ?? "{}"
            domDone = true
        }
        let domDeadline = Date().addingTimeInterval(1.0)
        while !domDone && Date() < domDeadline {
            RunLoop.main.run(until: Date().addingTimeInterval(0.02))
        }
        print(String(format: "{\"engine\":\"WKWebView\",\"reason\":\"%@\",\"wallSeconds\":%.3f,\"dom\":%@}", observed.reason, observed.wallSeconds, domJSON))
        let valid = observed.reason == "timer_complete" || observed.reason == "completed"
        exit(valid ? 0 : 1)
    }
}
