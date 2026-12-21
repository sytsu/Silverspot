// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 thebcd69 (BCD)
// Copyright 2026 Silverspot contributors (modified November 2026: Silverspot's native interface)
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import SwiftUI

// Silverspot's native interface (BCDDuoFeatures.active; Settings › Appearance › Interface). Direction, from the owner (2026-12-12):
// modern, Liquid Glass, like an app Apple wrote. The rule is Apple's: glass is for the layer of controls that floats over the content
// (the bars, Play, the action capsules, the filter chips); the content itself (covers, cards, lists) stays opaque, with large
// continuous corners that sit inside one another. The game artwork carries the colour; one accent marks the action that matters.
//   • the system tab bar, which shrinks while a page scrolls down, with Search as its own button;
//   • a bar above the tab bar (`BCDGlassMiniPlayer`): the download in progress, else the game to continue, with its Play button;
//   • Home as one Continue card and shelves (`BCDGlassSectionHeader`), the Library as covers with the title and state under them;
//   • Search as a plain Browse list (`BCDGlassSearchView`), the results as rows.
// Plain SwiftUI over BCDStore: the preview build (tools/ui-preview.py) compiles this file and photographs it on sample data.

// MARK: - The tab bar's chrome (iOS 26)

/// The tab bar shrinks while a page scrolls down and the mini player sits above it (iOS 26). Before iOS 26 nothing changes.
struct BCDGlassTabChrome: ViewModifier {
    let store: BCDStore
    let openGame: (BCDGame) -> Void
    let openDownloads: () -> Void

    func body(content: Content) -> some View {
        if #available(iOS 26.0, *) {
            content
                .tabBarMinimizeBehavior(.onScrollDown)
                .tabViewBottomAccessory {
                    BCDGlassMiniPlayer(store: store, openGame: openGame, openDownloads: openDownloads)
                }
        } else {
            content
        }
    }
}

/// What the mini player shows, in this order: a download that is running, the game to continue, or a way to start.
enum BCDGlassNowPlaying: Equatable {
    case downloading(BCDDownload, BCDGame?)
    case game(BCDGame)
    case nothing

    @MainActor static func of(_ store: BCDStore) -> BCDGlassNowPlaying {
        if let first = store.downloads.first {
            return .downloading(first, store.games.first { $0.id == first.id })
        }
        if let game = store.recent.first(where: { $0.state.isInstalled && !$0.isWindowsDesktop }) { return .game(game) }
        if let game = store.games.first(where: { $0.state.isInstalled && !$0.isWindowsDesktop }) { return .game(game) }
        return .nothing
    }
}

/// The bar above the tab bar: a small cover, two lines, and the one button that matters (Play, or pause for a download).
@available(iOS 26.0, *)
struct BCDGlassMiniPlayer: View {
    @ObservedObject var store: BCDStore
    let openGame: (BCDGame) -> Void
    let openDownloads: () -> Void
    @Environment(\.tabViewBottomAccessoryPlacement) private var placement
    /// Offline mode shows in the second line (BCDOffline.swift).
    @ObservedObject private var offline = BCDOfflineModel.shared

    private var inline: Bool { placement == .inline }

    var body: some View {
        let now = BCDGlassNowPlaying.of(store)
        HStack(spacing: 10) {
            Button { tapped(now) } label: {
                HStack(spacing: 10) {
                    artwork(now)
                    VStack(alignment: .leading, spacing: 1) {
                        Text(title(now)).font(.system(size: 14, weight: .semibold)).lineLimit(1)
                        if !inline {
                            Text(detail(now)).font(.system(size: 12)).foregroundStyle(BCDStyle.textSoft).lineLimit(1)
                        }
                    }
                    Spacer(minLength: 4)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(title(now) + ". " + detail(now))
            action(now)
        }
        .padding(.horizontal, 12)
        .foregroundStyle(BCDStyle.text)
    }

    @ViewBuilder private func artwork(_ now: BCDGlassNowPlaying) -> some View {
        let side: CGFloat = inline ? 26 : 34
        Group {
            switch now {
            case .downloading(_, let game?):
                BCDGameArt(game: game, kind: .cover, showTitle: false)
            case .game(let game):
                BCDGameArt(game: game, kind: .cover, showTitle: false)
            default:
                ZStack {
                    BCDStyle.surfaceRaised
                    Image(systemName: "gamecontroller").font(.system(size: side * 0.42)).foregroundStyle(BCDStyle.textSoft)
                }
            }
        }
        .frame(width: side, height: side)
        .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
    }

    private func title(_ now: BCDGlassNowPlaying) -> String {
        switch now {
        case .downloading(let d, _): return d.title
        case .game(let game): return game.title
        case .nothing: return "Not Playing"
        }
    }

    private func detail(_ now: BCDGlassNowPlaying) -> String {
        switch now {
        case .downloading(let d, _):
            let percent = "\(Int((d.fraction * 100).rounded()))%"
            if d.paused { return "Paused · \(percent)" }
            return [percent, BCDFormat.eta(d)].compactMap { $0 }.joined(separator: " · ")
        case .game(let game):
            if store.startingJIT == game.id { return "Turning on JIT…" }
            let mode = offline.manual ? "Offline · " : ""
            if let last = game.lastPlayed { return mode + "Continue playing · \(BCDFormat.ago(last))" }
            return mode + "Ready to play"
        case .nothing:
            return store.system.jit == .on ? "JIT is on · pick a game in your Library" : "Pick a game in your Library"
        }
    }

    @ViewBuilder private func action(_ now: BCDGlassNowPlaying) -> some View {
        switch now {
        case .downloading(let d, _):
            Button {
                if d.paused { store.actions?.resumeDownload(d.id) } else { store.actions?.pauseDownload(d.id) }
            } label: {
                ZStack {
                    Circle().stroke(BCDStyle.textSoft.opacity(0.35), lineWidth: 2.5)
                    Circle().trim(from: 0, to: max(0.02, min(1, d.fraction)))
                        .stroke(BCDStyle.text, style: StrokeStyle(lineWidth: 2.5, lineCap: .round))
                        .rotationEffect(.degrees(-90))
                    Image(systemName: d.paused ? "arrow.down" : "pause.fill").font(.system(size: 10, weight: .heavy))
                }
                .frame(width: 26, height: 26)
                .frame(width: 40, height: 40)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(d.paused ? "Resume the download" : "Pause the download")
        case .game(let game):
            Button { store.actions?.play(game) } label: {
                Group {
                    if store.startingJIT == game.id { ProgressView().controlSize(.small) }
                    else { Image(systemName: "play.fill").font(.system(size: 19, weight: .semibold)) }
                }
                .frame(width: 40, height: 40)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Play \(game.title)")
        case .nothing:
            if store.system.jit != .on {
                Button { store.actions?.enableJIT() } label: {
                    Image(systemName: "bolt.fill").font(.system(size: 17, weight: .semibold))
                        .frame(width: 40, height: 40).contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Turn JIT on")
            }
        }
    }

    private func tapped(_ now: BCDGlassNowPlaying) {
        switch now {
        case .downloading: openDownloads()
        case .game(let game): openGame(game)
        case .nothing: break
        }
    }
}

// MARK: - Shapes and glass (Silverspot, 2026-12-12)

/// The native interface's corners: content in large continuous rounded rectangles, controls in capsules.
enum BCDGlassMetrics {
    /// Cards and grouped lists, as iOS 26's inset lists.
    static let card: CGFloat = 24
    /// Home's Continue card.
    static let hero: CGFloat = 28
    /// A cover in a shelf or the grid.
    static func cover(pad: Bool) -> CGFloat { pad ? 14 : 12 }
}

/// A control's capsule of Liquid Glass (iOS 26): tinted for the action that matters, clear for the rest. Before iOS 26, and with
/// Reduce Transparency or Increase Contrast, the same capsule filled flat.
struct BCDGlassCapsule: ViewModifier {
    var tint: Color? = nil
    var pressed = false
    @Environment(\.accessibilityReduceTransparency) private var reduceTransparency
    @Environment(\.colorSchemeContrast) private var contrast
    @Environment(\.isEnabled) private var enabled

    @ViewBuilder func body(content: Content) -> some View {
        if #available(iOS 26.0, *), !reduceTransparency, contrast != .increased {
            content.glassEffect(.regular.tint(tint).interactive(enabled), in: Capsule())
        } else {
            content.background((tint ?? BCDStyle.surfaceRaised).opacity(pressed ? 0.75 : 1), in: Capsule())
        }
    }
}

/// Home's own heading: the page's name, the date quietly under it (Silverspot, 2026-12-21: no longer a capitalised line above it).
struct BCDGlassPageHeading: View {
    let title: String

    /// "Saturday, December 12", from numbers: no ICU date formatter is built while the interface draws (tests/host/check-bcd-game-page.py).
    static func today(_ date: Date = Date(), calendar: Calendar = .current) -> String {
        let days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
        let months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
        let c = calendar.dateComponents([.weekday, .month, .day], from: date)
        guard let w = c.weekday, let m = c.month, let d = c.day, (1...7).contains(w), (1...12).contains(m) else { return "" }
        return "\(days[w - 1]), \(months[m - 1]) \(d)"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 1) {
            Text(title)
                .font(.system(size: 34, weight: .bold))
                .foregroundStyle(BCDStyle.text)
                .accessibilityAddTraits(.isHeader)
            Text(Self.today())
                .font(.system(size: 15))
                .foregroundStyle(BCDStyle.textSoft)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

// MARK: - Section headers

/// A shelf's title; with a chevron, the whole title is the button to see everything (Apple Music's and the App Store's shelves).
struct BCDGlassSectionHeader: View {
    let title: String
    var action: (() -> Void)? = nil
    @Environment(\.bcdLayout) private var layout

    var body: some View {
        HStack(spacing: 0) {
            if let action {
                Button(action: action) {
                    HStack(alignment: .firstTextBaseline, spacing: 5) {
                        words
                        Image(systemName: "chevron.right").font(.system(size: 15, weight: .bold)).foregroundStyle(BCDStyle.textSoft)
                    }
                    .frame(minHeight: 44)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("See all: \(title)")
            } else {
                words
            }
            Spacer(minLength: 8)
        }
    }

    private var words: some View {
        Text(title)
            .font(.system(size: layout == .pad ? 24 : 22, weight: .bold))
            .foregroundStyle(BCDStyle.text)
            .accessibilityAddTraits(.isHeader)
    }
}

// MARK: - Search

/// The Search tab: a plain Browse list while nothing is typed (the stores, the folders, adding a game), then every matching game
/// as a row. Grey symbols and counts, one row style for everything: the artwork in the results is the only colour.
struct BCDGlassSearchView: View {
    @EnvironmentObject private var store: BCDStore
    @Environment(\.bcdLayout) private var layout
    @State private var query = ""
    @State private var opened: BCDGame?
    /// Silverspot: the file browser over Search (BCDFiles.swift), at C: or at the Mods folder.
    @State private var browsing: BCDBrowseTarget?
    /// Opens the Library with this filter.
    let browse: (BCDLibraryFilter) -> Void
    let openDownloads: () -> Void

    private var words: String { query.trimmingCharacters(in: .whitespacesAndNewlines) }

    var body: some View {
        ScrollView(.vertical, showsIndicators: false) {
            VStack(alignment: .leading, spacing: 14) {
                if words.isEmpty {
                    BCDGlassSectionHeader(title: "Browse")
                    browseList
                    if !store.recent.isEmpty {
                        BCDGlassSectionHeader(title: "Recently Played").padding(.top, 10)
                        rows(Array(store.recent.filter { !$0.isWindowsDesktop }.prefix(6)))
                    }
                } else {
                    let found = results
                    if found.isEmpty {
                        VStack(spacing: 6) {
                            Text("No games match \u{201C}\(words)\u{201D}").font(.system(size: 17, weight: .semibold))
                            Text("Search looks at game titles and store names.").font(.system(size: 15)).foregroundStyle(BCDStyle.textSoft)
                        }
                        .frame(maxWidth: .infinity).padding(.top, 48)
                    } else {
                        rows(found)
                    }
                }
            }
            .frame(maxWidth: 760, alignment: .leading)
            .padding(.horizontal, layout.gutter).padding(.top, 8).padding(.bottom, 24)
        }
        .searchable(text: $query, prompt: "Games and stores")
        .bcdGamePage($opened, from: "Search")
        .sheet(item: $browsing) { target in
            NavigationStack {
                BCDFileBrowser(folder: target.url, title: target.url == BCDFilesPlace.driveC ? "C:" : target.url.lastPathComponent)
                    .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Done") { browsing = nil } } }
            }
            .tint(BCDStyle.lavender)
            .preferredColorScheme(.dark)
        }
    }

    private var results: [BCDGame] {
        let lower = words.lowercased()
        return store.games.filter { game in
            !game.isWindowsDesktop && (game.title.localizedCaseInsensitiveContains(words) || game.store.title.lowercased().hasPrefix(lower))
        }
        .sorted { a, b in
            // Titles that start with the words first, then the rest by name.
            let x = a.title.lowercased().hasPrefix(lower), y = b.title.lowercased().hasPrefix(lower)
            if x != y { return x }
            return a.title.localizedStandardCompare(b.title) == .orderedAscending
        }
    }

    /// The browse rows in one rounded group, as a Settings list draws them.
    private var browseList: some View {
        let items = browseItems
        return VStack(spacing: 0) {
            ForEach(Array(items.enumerated()), id: \.element.id) { index, item in
                Button { run(item) } label: {
                    HStack(spacing: 14) {
                        Image(systemName: item.symbol)
                            .font(.system(size: 17))
                            .foregroundStyle(BCDStyle.textSoft)
                            .frame(width: 26)
                        Text(item.title).font(.system(size: 16)).foregroundStyle(BCDStyle.text)
                        Spacer(minLength: 8)
                        if let count = item.count {
                            Text("\(count)").font(.system(size: 15)).foregroundStyle(BCDStyle.textSoft).monospacedDigit()
                        }
                        Image(systemName: "chevron.right").font(.system(size: 13, weight: .semibold)).foregroundStyle(BCDStyle.textSoft.opacity(0.7))
                    }
                    .padding(.horizontal, 14)
                    .frame(minHeight: 52)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .bcdFocusable("search.browse." + item.id, cornerRadius: 14) { run(item) }
                .accessibilityLabel(item.count.map { "\(item.title), \($0)" } ?? item.title)
                if index < items.count - 1 { Divider().overlay(BCDStyle.stroke).padding(.leading, 54) }
            }
        }
        .background(BCDStyle.surface, in: RoundedRectangle(cornerRadius: BCDGlassMetrics.card, style: .continuous))
    }

    private func rows(_ games: [BCDGame]) -> some View {
        LazyVStack(alignment: .leading, spacing: 0) {
            ForEach(games) { game in
                Button { opened = game } label: {
                    HStack(spacing: 12) {
                        BCDGameArt(game: game, kind: .cover, showTitle: false)
                            .frame(width: 40, height: 60)
                            .clipShape(RoundedRectangle(cornerRadius: 7, style: .continuous))
                        VStack(alignment: .leading, spacing: 3) {
                            Text(game.title).font(.system(size: 16)).lineLimit(1)
                            HStack(spacing: 6) {
                                Text(game.store == .local ? "Added by you" : game.store.title)
                                Text("·")
                                BCDGameStatusLine(game: game, compact: true)
                            }
                            .font(.system(size: 13)).foregroundStyle(BCDStyle.textSoft).lineLimit(1)
                        }
                        Spacer(minLength: 8)
                    }
                    .padding(.vertical, 7)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .bcdFocusable("search.game." + game.id, cornerRadius: 8) { opened = game }
                Divider().overlay(BCDStyle.stroke).padding(.leading, 52)
            }
        }
    }

    private var browseItems: [BCDBrowseItem] {
        var list: [BCDBrowseItem] = [
            BCDBrowseItem(id: "installed", title: "Installed", symbol: "checkmark.circle", count: store.installedCount, run: .filter(.installed)),
            BCDBrowseItem(id: "all", title: "All games", symbol: "square.grid.2x2", count: store.games.filter { !$0.isWindowsDesktop }.count,
                          run: .filter(.all)),
        ]
        for front in BCDStoreFront.allCases where store.count(front) > 0 {
            let count = store.games.filter { $0.store == front && !$0.isWindowsDesktop }.count
            guard count > 0 else { continue }
            list.append(BCDBrowseItem(id: front.rawValue, title: front == .local ? "Added by you" : front.title,
                                      symbol: front == .local ? "folder" : "bag", count: count, run: .filter(.store(front))))
        }
        list.append(BCDBrowseItem(id: "downloads", title: "Downloads", symbol: "arrow.down.circle",
                                  count: store.downloads.isEmpty ? nil : store.downloads.count, run: .downloads))
        list.append(BCDBrowseItem(id: "files", title: "Files on C:", symbol: "internaldrive", count: nil, run: .browse(BCDFilesPlace.driveC)))
        list.append(BCDBrowseItem(id: "mods", title: "Mods folder", symbol: "puzzlepiece.extension", count: nil, run: .browse(BCDModStore.root)))
        list.append(BCDBrowseItem(id: "add", title: "Add a game from Files", symbol: "plus", count: nil, run: .add))
        return list
    }

    private func run(_ item: BCDBrowseItem) {
        switch item.run {
        case .filter(let filter): browse(filter)
        case .downloads: openDownloads()
        case .add: store.actions?.addGameFromFiles()
        case .browse(let folder):
            try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            browsing = BCDBrowseTarget(url: folder)
        }
    }
}

/// One row of Search's Browse list.
struct BCDBrowseItem: Identifiable {
    enum Run { case filter(BCDLibraryFilter), downloads, add, browse(URL) }
    let id: String
    let title: String
    let symbol: String
    let count: Int?
    let run: Run

}

/// A folder the Search page's file browser opens.
struct BCDBrowseTarget: Identifiable {
    let url: URL
    var id: String { url.path }
}


/// Silverspot (2026-12-19): BCD's menus as the system's own action sheet and alert, for touch. BCD's card (BCDMenuHost) stays for a
/// controller, whose focus ring and hints it carries, and for the foldable's Duo interface.
struct BCDMenuNative: ViewModifier {
    @ObservedObject var model: BCDMenuModel
    let on: Bool

    func body(content: Content) -> some View {
        content
            .confirmationDialog(model.content?.title ?? "", isPresented: Binding(
                get: { on && model.content != nil },
                set: { if !$0, model.content != nil { model.dismiss() } }),
                titleVisibility: .visible, presenting: model.content) { content in
                ForEach(content.items) { item in
                    Button(role: item.destructive ? .destructive : nil) { model.pick(item) } label: {
                        if item.checked { Label(item.title, systemImage: "checkmark") } else { Text(item.title) }
                    }
                }
                Button("Cancel", role: .cancel) { model.dismiss() }
            } message: { content in
                if let message = content.message { Text(message) }
            }
            .alert(model.ask?.question.title ?? "", isPresented: Binding(
                get: { on && model.ask != nil },
                set: { if !$0, model.ask != nil { model.answer(false) } }),
                presenting: model.ask) { asked in
                Button(asked.question.confirm, role: asked.question.destructive ? .destructive : nil) { model.answer(true) }
                Button("Cancel", role: .cancel) { model.answer(false) }
            } message: { asked in
                Text(asked.question.message)
            }
    }
}

// MARK: - A game's long press (Silverspot, 2026-12-21)

/// A long press on a game's card opens the system's menu, as a long press on an album in Music does: the card lifts, the screen
/// behind it blurs, and the choices are the card menu's (BCDMenuModel.cardContent). The owner found the sheet it opened before
/// "abrupt and weird": it came up from the bottom, away from the card. A controller's X, the foldable's prompts and the Classic
/// interface keep BCD's card.
struct BCDGameSystemMenu: ViewModifier {
    static var on: Bool { BCDDuoFeatures.active && !BCDDuoFeatures.controllerPrompts }
    let gameID: String
    let menu: BCDMenuModel?

    func body(content: Content) -> some View {
        if Self.on, let menu {
            content
                .contentShape(.contextMenuPreview, RoundedRectangle(cornerRadius: 14, style: .continuous))
                .contextMenu { BCDGameSystemMenuItems(gameID: gameID, menu: menu) }
        } else {
            content
        }
    }
}

/// The menu's choices, made when the menu opens (a view's body runs only then), from the game as it is at that moment.
private struct BCDGameSystemMenuItems: View {
    let gameID: String
    let menu: BCDMenuModel

    var body: some View {
        if let card = menu.cardContent(gameID) {
            ForEach(card.items) { item in
                Button(role: item.destructive ? .destructive : nil) { menu.choose(item) } label: {
                    Text(item.title)
                    if let detail = item.detail { Text(detail) }
                    Image(systemName: item.symbol)
                }
            }
        }
    }
}
