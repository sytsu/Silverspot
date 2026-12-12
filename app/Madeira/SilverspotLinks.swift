// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): Spotlight entries, Home Screen quick actions and the links App Intents open (brief I1).

import CoreSpotlight
import Foundation
import UIKit
import UniformTypeIdentifiers

// Every way in ends as one Action, run here once the library can do it:
// - links: silverspot://play?id=<game>, silverspot://game?id=<game> (its page), silverspot://prepare?id=<game>, silverspot://continue
//   (ShortcutRouter.handle asks here first; silverspot://play?exe= and silverspot://enable-jit stay ShortcutRouter's);
// - Spotlight: every installed game, with its picture; a result opens the game's page (MadeiraApp's onContinueUserActivity);
// - quick actions: the last three games played and Enable JIT (SilverspotSceneDelegate);
// - App Intents (SilverspotIntents.swift): Play, Continue, Prepare and Enable JIT.
// At a cold start the action waits (up to 30 s) for the library to have the game and for ContentView to hand in Play.
// Log tag: [links] (game IDs only).
@MainActor final class SilverspotLinks {
    static let shared = SilverspotLinks()

    enum Action: Equatable {
        case play(String), page(String), prepare(String), continueLast, enableJIT
    }

    /// Posted with a game's ID: the front end on screen opens its page (BCDFrontEnd).
    static let openPage = Notification.Name("SilverspotOpenGamePage")
    static let spotlightDomain = "silverspot.games"
    static let spotlightActivity = CSSearchableItemActionType

    private var pending: Action?
    private var waited = 0
    private var timer: Timer?
    private var started = false
    private var indexed = ""

    // MARK: In

    /// A silverspot:// link this file owns. False for any other, which ShortcutRouter then reads.
    nonisolated static func handle(_ url: URL) -> Bool {
        guard ["silverspot", "bcd", "madeira"].contains(url.scheme?.lowercased() ?? "") else { return false }
        let id = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.first(where: { $0.name == "id" })?.value ?? ""
        let action: Action
        switch url.host?.lowercased() ?? "" {
        case "play" where !id.isEmpty: action = .play(id)
        case "game" where !id.isEmpty: action = .page(id)
        case "prepare" where !id.isEmpty: action = .prepare(id)
        case "continue": action = .continueLast
        default: return false
        }
        MainActor.assumeIsolated { shared.run(action) }
        return true
    }

    static func link(_ action: Action) -> URL {
        var c = URLComponents()
        c.scheme = "silverspot"
        switch action {
        case .play(let id): c.host = "play"; c.queryItems = [URLQueryItem(name: "id", value: id)]
        case .page(let id): c.host = "game"; c.queryItems = [URLQueryItem(name: "id", value: id)]
        case .prepare(let id): c.host = "prepare"; c.queryItems = [URLQueryItem(name: "id", value: id)]
        case .continueLast: c.host = "continue"
        case .enableJIT: c.host = "enable-jit"
        }
        return c.url ?? URL(string: "silverspot://")!
    }

    /// A Spotlight result (MadeiraApp's onContinueUserActivity).
    static func spotlight(_ activity: NSUserActivity) {
        guard let id = activity.userInfo?[CSSearchableItemActivityIdentifier] as? String, !id.isEmpty else { return }
        shared.run(.page(id))
    }

    /// A quick action from the Home Screen. True when it was Silverspot's.
    @discardableResult
    static func quickAction(_ item: UIApplicationShortcutItem) -> Bool {
        let id = item.userInfo?["id"] as? String ?? ""
        if item.type.hasSuffix(".jit") { shared.run(.enableJIT); return true }
        if item.type.hasSuffix(".play"), !id.isEmpty { shared.run(.play(id)); return true }
        return false
    }

    // MARK: Running an action

    func run(_ action: Action) {
        LogStore.shared.log("[links] asked: \(Self.describe(action))")
        if action == .enableJIT { ShortcutRouter.shared.pendingJIT = true; return }
        pending = action
        waited = 0
        timer?.invalidate()
        if !attempt() {
            timer = Timer.scheduledTimer(withTimeInterval: 0.5, repeats: true) { _ in
                MainActor.assumeIsolated {
                    let me = SilverspotLinks.shared
                    me.waited += 1
                    if me.attempt() || me.waited >= 60 { me.giveUp() }
                }
            }
        }
    }

    private func giveUp() {
        timer?.invalidate()
        timer = nil
        guard let action = pending else { return }
        pending = nil
        LogStore.shared.log("[links] \(Self.describe(action)): the game is not installed in the library; nothing started", level: .error)
        LibraryModel.shared.error = "Silverspot couldn't find that game among your installed games. It may have been uninstalled."
    }

    /// True once the pending action ran (or can never run).
    private func attempt() -> Bool {
        guard let action = pending else { return true }
        let live = BCDLiveStore.shared
        guard UIApplication.shared.applicationState == .active, !live.store.games.isEmpty else { return false }
        if LibraryModel.shared.current != nil {
            pending = nil
            if case .page = action { return true }
            LibraryModel.shared.error = "A game is running. Close it first, then try again."
            return true
        }
        let installed = live.store.games.filter { $0.state.isInstalled && !$0.isWindowsDesktop }
        let game: BCDGame?
        switch action {
        case .play(let id), .page(let id), .prepare(let id): game = installed.first { $0.id == id } ?? live.store.games.first { $0.id == id && action == .page(id) }
        case .continueLast: game = installed.filter { $0.lastPlayed != nil }.max { $0.lastPlayed! < $1.lastPlayed! }
        case .enableJIT: game = nil
        }
        guard let game else { return false }
        switch action {
        case .page:
            // The front end comes up a moment after the library at a cold start.
            DispatchQueue.main.asyncAfter(deadline: .now() + (waited > 0 ? 0.8 : 0)) {
                NotificationCenter.default.post(name: Self.openPage, object: game.id)
            }
        case .prepare:
            guard live.canStart else { return false }
            SilverspotPrepare.shared.start(game, title: game.title)
        default:
            guard live.canStart else { return false }
            live.play(game)
        }
        LogStore.shared.log("[links] \(Self.describe(action)) → \(game.id)")
        pending = nil
        timer?.invalidate()
        timer = nil
        return true
    }

    private static func describe(_ action: Action) -> String {
        switch action {
        case .play(let id): return "play \(id)"
        case .page(let id): return "open page \(id)"
        case .prepare(let id): return "prepare \(id)"
        case .continueLast: return "continue the last game"
        case .enableJIT: return "enable JIT"
        }
    }

    // MARK: Spotlight, quick actions and the games App Intents know

    /// Once, at the first scene: refreshed when Silverspot leaves the screen and a little after it comes back.
    func start() {
        guard !started else { return }
        started = true
        SilverspotRewarm.check()   // S3: at launch, so the game pages and rewarm-after-update know at once (SilverspotRewarm.swift)
        SilverspotRewarm.startAutomatic()
        SilverspotRelaunch.resumeAtLaunch()   // Prepare's list and the A/B measurement go on after Silverspot opened again (SilverspotRelaunch.swift)
        let center = NotificationCenter.default
        center.addObserver(forName: UIApplication.willResignActiveNotification, object: nil, queue: .main) { _ in
            MainActor.assumeIsolated { SilverspotLinks.shared.refresh() }
        }
        center.addObserver(forName: UIApplication.didBecomeActiveNotification, object: nil, queue: .main) { _ in
            DispatchQueue.main.asyncAfter(deadline: .now() + 8) {
                MainActor.assumeIsolated {
                    SilverspotLinks.shared.refresh()
                    SilverspotReadAhead.warmContinue()   // the game to continue is read ahead before its Play is tapped (SilverspotReadAhead.swift)
                }
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { MainActor.assumeIsolated { SilverspotReadAhead.warmContinue() } }
    }

    struct Known: Codable, Equatable {
        var id: String
        var title: String
        var lastPlayed: Date?
    }

    private static var knownFile: URL? {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("Silverspot/Games.json")
    }
    private static var pictures: URL? {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("Silverspot/Spotlight", isDirectory: true)
    }

    /// The installed games: the library's when it is loaded (and no game runs), else the list saved at the last refresh.
    static func knownGames() -> [Known] {
        let live = BCDLiveStore.shared.store
        if !live.games.isEmpty, LibraryModel.shared.current == nil {
            return live.games.filter { $0.state.isInstalled && !$0.isWindowsDesktop && SilverspotSteamOnly.lists($0.store) }
                .map { Known(id: $0.id, title: $0.title, lastPlayed: $0.lastPlayed) }
        }
        guard let file = knownFile, let data = try? Data(contentsOf: file) else { return [] }
        return (try? JSONDecoder().decode([Known].self, from: data)) ?? []
    }

    func refresh() {
        let live = BCDLiveStore.shared.store
        guard !live.games.isEmpty, LibraryModel.shared.current == nil else { return }
        let games = live.games.filter { $0.state.isInstalled && !$0.isWindowsDesktop && SilverspotSteamOnly.lists($0.store) }
        let known = games.map { Known(id: $0.id, title: $0.title, lastPlayed: $0.lastPlayed) }
        if let file = Self.knownFile, let data = try? JSONEncoder().encode(known) {
            try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
            try? data.write(to: file, options: .atomic)
        }
        quickActions(known)
        let signature = known.map { "\($0.id)|\($0.title)" }.sorted().joined(separator: "\n")
        guard signature != indexed else { return }
        indexed = signature
        index(games)
        SilverspotShortcuts.updateAppShortcutParameters()
    }

    private func quickActions(_ known: [Known]) {
        let bundle = Bundle.main.bundleIdentifier ?? "silverspot"
        let recent = known.filter { $0.lastPlayed != nil }.sorted { $0.lastPlayed! > $1.lastPlayed! }.prefix(3)
        var items = recent.map {
            UIApplicationShortcutItem(type: bundle + ".play", localizedTitle: $0.title, localizedSubtitle: "Play",
                                      icon: UIApplicationShortcutIcon(systemImageName: "play.fill"), userInfo: ["id": $0.id as NSString])
        }
        items.append(UIApplicationShortcutItem(type: bundle + ".jit", localizedTitle: "Enable JIT", localizedSubtitle: nil,
                                               icon: UIApplicationShortcutIcon(systemImageName: "bolt.fill"), userInfo: nil))
        UIApplication.shared.shortcutItems = items
    }

    private func index(_ games: [BCDGame]) {
        let index = CSSearchableIndex.default()
        let folder = Self.pictures
        if let folder { try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true) }
        func item(_ game: BCDGame, picture: URL?) -> CSSearchableItem {
            let set = CSSearchableItemAttributeSet(contentType: .content)
            set.title = game.title
            set.displayName = game.title
            set.contentDescription = "Installed · Silverspot"
            set.keywords = ["game", "play", "steam"]
            if let picture { set.thumbnailURL = picture }
            let it = CSSearchableItem(uniqueIdentifier: game.id, domainIdentifier: Self.spotlightDomain, attributeSet: set)
            it.expirationDate = .distantFuture
            return it
        }
        func pictureFile(_ game: BCDGame) -> URL? {
            folder?.appendingPathComponent(game.id.map { $0.isLetter || $0.isNumber ? String($0) : "_" }.joined() + ".jpg")
        }
        var missing: [(BCDGame, URL, URL)] = []
        let items: [CSSearchableItem] = games.map { game in
            if let art = (game.headerArt + game.coverArt).first, art.isFileURL { return item(game, picture: art) }
            guard let file = pictureFile(game) else { return item(game, picture: nil) }
            if FileManager.default.fileExists(atPath: file.path) { return item(game, picture: file) }
            if let remote = (game.headerArt + game.coverArt).first(where: { $0.scheme == "https" }) { missing.append((game, remote, file)) }
            return item(game, picture: nil)
        }
        index.deleteSearchableItems(withDomainIdentifiers: [Self.spotlightDomain]) { _ in
            index.indexSearchableItems(items) { error in
                if let error { LogStore.shared.log("[links] Spotlight: \(error.localizedDescription)", level: .error) }
            }
        }
        LogStore.shared.log("[links] Spotlight lists \(items.count) installed game(s)")
        // The pictures Spotlight shows, fetched once each (Steam's public store art), then the entry is indexed again with it.
        let fetch = Array(missing.prefix(40))
        guard !fetch.isEmpty, !BCDOfflineMode.manual else { return }
        Task.detached(priority: .utility) {
            for (game, remote, file) in fetch {
                guard let (data, response) = try? await URLSession.shared.data(from: remote),
                      (response as? HTTPURLResponse)?.statusCode == 200, data.count > 512, data.count < 4_000_000,
                      (try? data.write(to: file, options: .atomic)) != nil else { continue }
                let updated = await MainActor.run { item(game, picture: file) }
                try? await index.indexSearchableItems([updated])
            }
        }
    }
}

// MARK: - Quick actions reach the app through a scene delegate

extension BCDOrientationDelegate {
    func application(_ application: UIApplication, configurationForConnecting connectingSceneSession: UISceneSession,
                     options: UIScene.ConnectionOptions) -> UISceneConfiguration {
        SilverspotLinks.shared.start()
        let config = UISceneConfiguration(name: nil, sessionRole: connectingSceneSession.role)
        if connectingSceneSession.role == .windowApplication { config.delegateClass = SilverspotSceneDelegate.self }
        return config
    }
}

/// SwiftUI keeps its window (and onOpenURL); this only answers quick actions, at a cold start and while running.
@MainActor final class SilverspotSceneDelegate: NSObject, UIWindowSceneDelegate {
    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options connectionOptions: UIScene.ConnectionOptions) {
        guard let item = connectionOptions.shortcutItem else { return }
        _ = SilverspotLinks.quickAction(item)
    }

    func windowScene(_ windowScene: UIWindowScene, performActionFor shortcutItem: UIApplicationShortcutItem,
                     completionHandler: @escaping (Bool) -> Void) {
        completionHandler(SilverspotLinks.quickAction(shortcutItem))
    }
}
