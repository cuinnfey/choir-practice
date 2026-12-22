// The window around the Choir Practice engine. One window, one engine process.
// - starts Resources/engine/choir-engine, waits for "PORT=n", shows http://127.0.0.1:n in a web view
// - closing the window or pressing Cmd-Q stops the engine (and the engine also exits by itself if this app dies)
import Cocoa
import WebKit

final class App: NSObject, NSApplicationDelegate, NSWindowDelegate, WKUIDelegate, WKNavigationDelegate, WKScriptMessageHandler {
    var window: NSWindow!
    var web: WKWebView!
    var engine: Process?
    var port = 0

    func applicationDidFinishLaunching(_ n: Notification) {
        let cfg = WKWebViewConfiguration()
        cfg.userContentController.add(self, name: "choir")   // the page asks us to install a downloaded update
        web = WKWebView(frame: .zero, configuration: cfg)
        web.uiDelegate = self
        web.navigationDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1000, height: 780),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "Choir Practice"
        window.contentView = web
        window.center()
        window.delegate = self
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        buildMenu()
        web.loadHTMLString(page("Starting Choir Practice…", "The first time this can take a minute. Please wait."), baseURL: nil)
        startEngine()
    }

    func buildMenu() {
        let bar = NSMenu()
        let appItem = NSMenuItem(); bar.addItem(appItem)
        let m = NSMenu(); appItem.submenu = m
        m.addItem(withTitle: "Quit Choir Practice", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let edit = NSMenuItem(); bar.addItem(edit)
        let em = NSMenu(title: "Edit"); edit.submenu = em
        em.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        em.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        em.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        NSApp.mainMenu = bar
    }

    func page(_ title: String, _ body: String) -> String {
        "<body style='font:24px -apple-system;padding:60px;color:#1d2433;background:#f6f4ef'><h1>\(title)</h1><p>\(body)</p></body>"
    }

    func startEngine() {
        let res = Bundle.main.resourcePath!
        let p = Process()
        p.executableURL = URL(fileURLWithPath: res + "/engine/choir-engine")
        p.arguments = ["--port", "0", "--watch-parent"]
        var env = ["HOME": NSHomeDirectory(), "PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8",
                   "CHOIR_APP_VERSION": (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? "",
                   "CHOIR_APP_PATH": Bundle.main.bundlePath]
        // Settings that exist only for tests (docs/results/updater_report.md); unset in normal use.
        for k in ["CHOIR_HOME", "CHOIR_UPDATE_URL"] { if let v = ProcessInfo.processInfo.environment[k] { env[k] = v } }
        p.environment = env
        let out = Pipe()
        p.standardOutput = out
        p.standardError = openLog()
        var buf = ""
        out.fileHandleForReading.readabilityHandler = { h in
            let d = h.availableData
            if d.isEmpty { return }
            buf += String(decoding: d, as: UTF8.self)
            if self.port == 0, let r = buf.range(of: "PORT=(\\d+)", options: .regularExpression) {
                let n = Int(buf[r].dropFirst(5)) ?? 0
                DispatchQueue.main.async {
                    self.port = n
                    self.web.load(URLRequest(url: URL(string: "http://127.0.0.1:\(n)/")!))
                    self.removeOldBackup()
                }
            }
        }
        p.terminationHandler = { _ in
            DispatchQueue.main.async {
                if !self.quitting {
                    self.web.loadHTMLString(self.page("Choir Practice stopped",
                        "Please close this window and open Choir Practice again."), baseURL: nil)
                }
            }
        }
        do { try p.run(); engine = p } catch {
            web.loadHTMLString(page("Could not start", "Please close this window and open Choir Practice again."), baseURL: nil)
            return
        }
        // If the engine never says it is ready, do not leave the first message on the screen for ever.
        DispatchQueue.main.asyncAfter(deadline: .now() + 60) {
            if self.port == 0 && !self.quitting {
                self.web.loadHTMLString(self.page("It did not start",
                    "Please restart your Mac and try again."), baseURL: nil)
            }
        }
    }

    // The new version has started once: the old app that the updater kept as a backup is no longer needed.
    func removeOldBackup() {
        let inst = Bundle.main.bundleURL
        let bak = inst.deletingLastPathComponent().appendingPathComponent(".\(inst.deletingPathExtension().lastPathComponent).previous.app")
        try? FileManager.default.removeItem(at: bak)
    }

    // The page says "install": run the swap script (a copy in a temp folder, because the app is about to be replaced), then quit.
    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        guard m.name == "choir", (m.body as? String) == "install", let host = m.frameInfo.request.url?.host, host == "127.0.0.1" else { return }
        let inst = Bundle.main.bundleURL
        let staged = inst.deletingLastPathComponent().appendingPathComponent(".\(inst.deletingPathExtension().lastPathComponent).update.app")
        let script = Bundle.main.resourceURL!.appendingPathComponent("update_swap.sh")
        let tmp = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("choir-update-swap-\(getpid()).sh")
        try? FileManager.default.removeItem(at: tmp)
        guard FileManager.default.fileExists(atPath: staged.path),
              (try? FileManager.default.copyItem(at: script, to: tmp)) != nil else {
            let a = NSAlert(); a.messageText = "I could not install the update."
            a.informativeText = "Nothing was changed. Please try again later."; a.runModal(); return
        }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sh")
        p.arguments = [tmp.path, String(getpid()), inst.path, staged.path]
        p.standardOutput = FileHandle.nullDevice; p.standardError = FileHandle.nullDevice
        do { try p.run() } catch { return }
        confirmedQuit = true
        NSApp.terminate(nil)
    }

    // Test only (CHOIR_UPDATE_TEST_AUTO=1): once the page has loaded, run the page's own check-and-update code.
    func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
        if ProcessInfo.processInfo.environment["CHOIR_UPDATE_TEST_AUTO"] == "1", port != 0, !autoStarted,
           w.url?.host == "127.0.0.1" {
            autoStarted = true
            DispatchQueue.main.asyncAfter(deadline: .now() + 3) { w.evaluateJavaScript("autoUpdateTest()", completionHandler: nil) }
        }
    }
    var autoStarted = false

    // Engine messages go to ~/Library/Logs/Choir Practice/engine.log (kept small: the old one is renamed at 1 MB)
    func openLog() -> Any {
        let fm = FileManager.default
        let dir = fm.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Choir Practice")
        let f = dir.appendingPathComponent("engine.log")
        do {
            try fm.createDirectory(at: dir, withIntermediateDirectories: true)
            if let a = try? fm.attributesOfItem(atPath: f.path), (a[.size] as? Int ?? 0) > 1_000_000 {
                let old = dir.appendingPathComponent("engine.log.1")
                try? fm.removeItem(at: old)
                try? fm.moveItem(at: f, to: old)
            }
            if !fm.fileExists(atPath: f.path) { fm.createFile(atPath: f.path, contents: nil) }
            let h = try FileHandle(forWritingTo: f)
            h.seekToEndOfFile()
            h.write(Data("--- \(Date()) ---\n".utf8))
            return h
        } catch { return FileHandle.nullDevice }
    }

    // True while a song is being split or saved (asks the engine; false if it does not answer in 1 second)
    func jobRunning() -> Bool {
        guard port != 0, let url = URL(string: "http://127.0.0.1:\(port)/api/state") else { return false }
        var req = URLRequest(url: url); req.timeoutInterval = 1
        var running = false
        let sem = DispatchSemaphore(value: 0)
        URLSession.shared.dataTask(with: req) { d, _, _ in
            if let d = d, let j = try? JSONSerialization.jsonObject(with: d) as? [String: Any],
               let job = j["job"] as? [String: Any], job["state"] as? String == "running" { running = true }
            sem.signal()
        }.resume()
        _ = sem.wait(timeout: .now() + 1.5)
        return running
    }

    var confirmedQuit = false

    func confirmStop() -> Bool {
        if confirmedQuit || !jobRunning() { return true }
        let a = NSAlert()
        a.messageText = "Choir Practice is still working."
        a.informativeText = "If you close it now, the song you are making is lost. Close anyway?"
        a.addButton(withTitle: "Keep working")
        a.addButton(withTitle: "Close anyway")
        confirmedQuit = a.runModal() == .alertSecondButtonReturn
        return confirmedQuit
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool { confirmStop() }
    func applicationShouldTerminate(_ s: NSApplication) -> NSApplication.TerminateReply {
        confirmStop() ? .terminateNow : .terminateCancel
    }

    var quitting = false

    func stopEngine() {
        quitting = true
        if let e = engine, e.isRunning {
            e.terminate()
            let t0 = Date()
            while e.isRunning && Date().timeIntervalSince(t0) < 5 { usleep(50_000) }
            if e.isRunning { kill(e.processIdentifier, SIGKILL) }
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ n: Notification) { stopEngine() }

    // Choose-a-file button inside the page
    func webView(_ w: WKWebView, runOpenPanelWith p: WKOpenPanelParameters, initiatedByFrame f: WKFrameInfo,
                 completionHandler: @escaping ([URL]?) -> Void) {
        let o = NSOpenPanel()
        o.canChooseFiles = true; o.canChooseDirectories = false; o.allowsMultipleSelection = false
        o.message = "Choose a song (MP3, M4A or WAV)"
        o.begin { r in completionHandler(r == .OK ? o.urls : nil) }
    }

    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo,
                 completionHandler: @escaping () -> Void) {
        let a = NSAlert(); a.messageText = m; a.runModal(); completionHandler()
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let delegate = App()
app.delegate = delegate
app.run()
