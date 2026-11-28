// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 thebcd69 (BCD)
// Copyright 2026 syt contributors (modified November 2026: the Liquid Glass interface, Apple Music style)
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import SwiftUI

// syt's Liquid Glass interface (BCDDuoFeatures.active; Settings › Appearance › Interface), modelled on Apple Music on iOS 26:
//   • the system tab bar in glass, which shrinks while a page scrolls down, with Search as its own round button;
//   • a mini player above the tab bar (`BCDGlassMiniPlayer`): the download in progress, else the game to continue, with its
//     Play button, exactly where Apple Music shows what is playing;
//   • Home as shelves (`BCDGlassSectionHeader`), the Library as plain artwork with the title and the state under it;
//   • Search with browse tiles (`BCDGlassSearchView`), the results as rows.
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

/// Apple Music's "now playing" bar for games: a small cover, two lines, and the one button that matters.
@available(iOS 26.0, *)
struct BCDGlassMiniPlayer: View {
    @ObservedObject var store: BCDStore
    let openGame: (BCDGame) -> Void
    let openDownloads: () -> Void
    @Environment(\.tabViewBottomAccessoryPlacement) private var placement
    /// Offline mode shows in the second line, as Apple Music shows "Downloaded" (BCDOffline.swift).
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
                    LinearGradient(colors: [BCDStyle.violet, BCDStyle.fuchsia], startPoint: .topLeading, endPoint: .bottomTrailing)
                    Image(systemName: "gamecontroller.fill").font(.system(size: side * 0.42, weight: .semibold)).foregroundStyle(.white)
                }
            }
        }
        .frame(width: side, height: side)
        .clipShape(RoundedRectangle(cornerRadius: 7, style: .continuous))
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

// MARK: - Section headers

/// A shelf's title as Apple Music writes it: bold, with a chevron when it leads somewhere.
struct BCDGlassSectionHeader: View {
    let title: String
    var action: (() -> Void)? = nil
    @Environment(\.bcdLayout) private var layout

    var body: some View {
        let label = HStack(spacing: 5) {
            Text(title).font(.system(size: layout == .pad ? 24 : 21, weight: .bold))
            if action != nil {
                Image(systemName: "chevron.right").font(.system(size: layout == .pad ? 17 : 15, weight: .bold))
                    .foregroundStyle(BCDStyle.textSoft)
            }
        }
        .foregroundStyle(BCDStyle.text)
        if let action {
            Button(action: action) { label }.buttonStyle(.plain).accessibilityAddTraits(.isHeader)
        } else {
            label.accessibilityAddTraits(.isHeader)
        }
    }
}

// MARK: - Search

/// The Search tab: browse tiles while nothing is typed (Apple Music's "Browse Categories"), then every matching game as a row.
struct BCDGlassSearchView: View {
    @EnvironmentObject private var store: BCDStore
    @Environment(\.bcdLayout) private var layout
    @State private var query = ""
    @State private var opened: BCDGame?
    /// syt: the file browser over Search (BCDFiles.swift), at C: or at the Mods folder.
    @State private var browsing: BCDBrowseTarget?
    /// Opens the Library with this filter.
    let browse: (BCDLibraryFilter) -> Void
    let openDownloads: () -> Void

    private var words: String { query.trimmingCharacters(in: .whitespacesAndNewlines) }

    var body: some View {
        ScrollView(.vertical, showsIndicators: false) {
            VStack(alignment: .leading, spacing: 18) {
                if words.isEmpty {
                    BCDGlassSectionHeader(title: "Browse")
                    LazyVGrid(columns: tileColumns, spacing: 14) {
                        ForEach(tiles) { tile in
                            Button { run(tile) } label: { BCDGlassTileView(tile: tile) }
                                .buttonStyle(.plain)
                                .bcdFocusable("search.tile." + tile.id, cornerRadius: 16) { run(tile) }
                        }
                    }
                    if !store.recent.isEmpty {
                        BCDGlassSectionHeader(title: "Recently Played")
                        rows(Array(store.recent.filter { !$0.isWindowsDesktop }.prefix(6)))
                    }
                } else {
                    let found = results
                    if found.isEmpty {
                        VStack(spacing: 8) {
                            Image(systemName: "magnifyingglass").font(.system(size: 34, weight: .semibold)).foregroundStyle(BCDStyle.textSoft)
                            Text("No Results").font(.system(size: 20, weight: .bold))
                            Text("Check the spelling or try a different name.").font(.system(size: 15)).foregroundStyle(BCDStyle.textSoft)
                        }
                        .frame(maxWidth: .infinity).padding(.top, 60)
                    } else {
                        rows(found)
                    }
                }
            }
            .padding(.horizontal, layout.gutter).padding(.top, 8).padding(.bottom, 24)
        }
        .searchable(text: $query, prompt: "Games, stores and more")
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

    private func rows(_ games: [BCDGame]) -> some View {
        LazyVStack(alignment: .leading, spacing: 0) {
            ForEach(games) { game in
                Button { opened = game } label: {
                    HStack(spacing: 12) {
                        BCDGameArt(game: game, kind: .cover, showTitle: false)
                            .frame(width: 44, height: 62)
                            .clipShape(RoundedRectangle(cornerRadius: 7, style: .continuous))
                        VStack(alignment: .leading, spacing: 3) {
                            Text(game.title).font(.system(size: 16, weight: .medium)).lineLimit(1)
                            HStack(spacing: 6) {
                                Text(game.store.title)
                                Text("·")
                                BCDGameStatusLine(game: game, compact: true)
                            }
                            .font(.system(size: 13)).foregroundStyle(BCDStyle.textSoft).lineLimit(1)
                        }
                        Spacer(minLength: 8)
                        Image(systemName: "chevron.right").font(.system(size: 13, weight: .semibold)).foregroundStyle(BCDStyle.textSoft)
                    }
                    .padding(.vertical, 8)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .bcdFocusable("search.game." + game.id, cornerRadius: 10) { opened = game }
                Divider().overlay(BCDStyle.stroke).padding(.leading, 56)
            }
        }
    }

    private var tileColumns: [GridItem] {
        let count = layout == .pad ? 4 : layout == .phoneLandscape ? 4 : 2
        return Array(repeating: GridItem(.flexible(), spacing: 14), count: count)
    }

    private var tiles: [BCDGlassTile] {
        var list: [BCDGlassTile] = [
            BCDGlassTile(id: "installed", title: "Installed", symbol: "checkmark.circle.fill",
                         colors: [Color(red: 0.13, green: 0.66, blue: 0.47), Color(red: 0.05, green: 0.36, blue: 0.40)],
                         run: .filter(.installed)),
            BCDGlassTile(id: "all", title: "All Games", symbol: "square.grid.2x2.fill",
                         colors: [Color(red: 0.98, green: 0.18, blue: 0.28), Color(red: 0.62, green: 0.05, blue: 0.30)],
                         run: .filter(.all)),
        ]
        let palette: [BCDStoreFront: [Color]] = [
            .steam: [Color(red: 0.10, green: 0.36, blue: 0.75), Color(red: 0.05, green: 0.14, blue: 0.33)],
            .epic: [Color(red: 0.36, green: 0.36, blue: 0.40), Color(red: 0.12, green: 0.12, blue: 0.14)],
            .gog: [Color(red: 0.55, green: 0.24, blue: 0.82), Color(red: 0.26, green: 0.08, blue: 0.45)],
            .itch: [Color(red: 0.98, green: 0.36, blue: 0.36), Color(red: 0.60, green: 0.12, blue: 0.16)],
            .ea: [Color(red: 0.95, green: 0.33, blue: 0.20), Color(red: 0.52, green: 0.12, blue: 0.08)],
            .amazon: [Color(red: 0.98, green: 0.62, blue: 0.10), Color(red: 0.55, green: 0.30, blue: 0.02)],
            .local: [Color(red: 0.40, green: 0.48, blue: 0.58), Color(red: 0.16, green: 0.20, blue: 0.26)],
        ]
        for front in BCDStoreFront.allCases where store.count(front) > 0 {
            list.append(BCDGlassTile(id: front.rawValue, title: front == .local ? "Added by You" : front.title,
                                     symbol: front == .local ? "folder.fill" : "bag.fill",
                                     colors: palette[front] ?? [BCDStyle.violet, BCDStyle.fuchsia], run: .filter(.store(front))))
        }
        list.append(BCDGlassTile(id: "downloads", title: "Downloads", symbol: "arrow.down.circle.fill",
                                 colors: [Color(red: 0.20, green: 0.55, blue: 0.95), Color(red: 0.10, green: 0.25, blue: 0.62)],
                                 run: .downloads))
        list.append(BCDGlassTile(id: "files", title: "Files (C:)", symbol: "internaldrive.fill",
                                 colors: [Color(red: 0.35, green: 0.40, blue: 0.95), Color(red: 0.15, green: 0.12, blue: 0.50)],
                                 run: .browse(BCDFilesPlace.driveC)))
        list.append(BCDGlassTile(id: "mods", title: "Mods", symbol: "puzzlepiece.extension.fill",
                                 colors: [Color(red: 0.90, green: 0.30, blue: 0.70), Color(red: 0.45, green: 0.10, blue: 0.45)],
                                 run: .browse(BCDModStore.root)))
        list.append(BCDGlassTile(id: "add", title: "Add a Game", symbol: "plus.circle.fill",
                                 colors: [Color(red: 0.95, green: 0.75, blue: 0.20), Color(red: 0.70, green: 0.35, blue: 0.05)],
                                 run: .add))
        return list
    }

    private func run(_ tile: BCDGlassTile) {
        switch tile.run {
        case .filter(let filter): browse(filter)
        case .downloads: openDownloads()
        case .add: store.actions?.addGameFromFiles()
        case .browse(let folder):
            try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            browsing = BCDBrowseTarget(url: folder)
        }
    }
}

struct BCDGlassTile: Identifiable {
    enum Run { case filter(BCDLibraryFilter), downloads, add, browse(URL) }
    let id: String
    let title: String
    let symbol: String
    let colors: [Color]
    let run: Run
}

/// One browse tile: a gradient card with its name at the bottom and a large symbol cut by the corner, as Apple Music draws them.
struct BCDGlassTileView: View {
    let tile: BCDGlassTile
    var body: some View {
        ZStack(alignment: .bottomLeading) {
            LinearGradient(colors: tile.colors, startPoint: .topLeading, endPoint: .bottomTrailing)
            Image(systemName: tile.symbol)
                .font(.system(size: 54, weight: .bold))
                .foregroundStyle(.white.opacity(0.22))
                .rotationEffect(.degrees(-14))
                .offset(x: 18, y: 10)
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topTrailing)
            Text(tile.title)
                .font(.system(size: 16, weight: .bold))
                .foregroundStyle(.white)
                .lineLimit(2)
                .padding(12)
        }
        .frame(height: 96)
        .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(tile.title)
        .accessibilityAddTraits(.isButton)
    }
}

/// A folder the Search page's file browser opens.
struct BCDBrowseTarget: Identifiable {
    let url: URL
    var id: String { url.path }
}
