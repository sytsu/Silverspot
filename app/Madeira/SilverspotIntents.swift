// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): App Intents for Shortcuts, Siri and Spotlight: Play, Continue, Prepare and Enable JIT (brief I1).

import AppIntents
import Foundation

// In the app itself (no extension, so nothing more to sign on a free Apple ID). Each intent opens Silverspot and hands its action to
// SilverspotLinks, which waits for the library at a cold start. The games are the installed ones (SilverspotLinks.knownGames).

struct SilverspotGameEntity: AppEntity {
    static let typeDisplayRepresentation = TypeDisplayRepresentation(name: "Game")
    static let defaultQuery = SilverspotGameQuery()

    var id: String
    var title: String

    var displayRepresentation: DisplayRepresentation { DisplayRepresentation(title: "\(title)") }

    init(id: String, title: String) {
        self.id = id
        self.title = title
    }
}

struct SilverspotGameQuery: EntityStringQuery {
    @MainActor private func all() -> [SilverspotGameEntity] {
        SilverspotLinks.knownGames()
            .sorted { ($0.lastPlayed ?? .distantPast) > ($1.lastPlayed ?? .distantPast) }
            .map { SilverspotGameEntity(id: $0.id, title: $0.title) }
    }

    @MainActor func entities(for identifiers: [String]) async throws -> [SilverspotGameEntity] {
        let games = all()
        return identifiers.compactMap { id in games.first { $0.id == id } }
    }

    @MainActor func entities(matching string: String) async throws -> [SilverspotGameEntity] {
        let words = string.lowercased().split(separator: " ").map(String.init)
        return all().filter { game in
            let title = game.title.lowercased()
            return words.allSatisfy { title.contains($0) }
        }
    }

    @MainActor func suggestedEntities() async throws -> [SilverspotGameEntity] { all() }
}

struct SilverspotPlayIntent: AppIntent {
    static let title: LocalizedStringResource = "Play Game"
    static let description = IntentDescription("Starts an installed game in Silverspot.")
    static let openAppWhenRun = true

    @Parameter(title: "Game") var game: SilverspotGameEntity

    @MainActor func perform() async throws -> some IntentResult {
        SilverspotLinks.shared.run(.play(game.id))
        return .result()
    }
}

struct SilverspotContinueIntent: AppIntent {
    static let title: LocalizedStringResource = "Continue Last Game"
    static let description = IntentDescription("Starts the game you played last.")
    static let openAppWhenRun = true

    @MainActor func perform() async throws -> some IntentResult {
        SilverspotLinks.shared.run(.continueLast)
        return .result()
    }
}

struct SilverspotPrepareIntent: AppIntent {
    static let title: LocalizedStringResource = "Prepare Game"
    static let description = IntentDescription("Starts a game once in the background to translate its code, so its next start is fast.")
    static let openAppWhenRun = true

    @Parameter(title: "Game") var game: SilverspotGameEntity

    @MainActor func perform() async throws -> some IntentResult {
        SilverspotLinks.shared.run(.prepare(game.id))
        return .result()
    }
}

struct SilverspotEnableJITIntent: AppIntent {
    static let title: LocalizedStringResource = "Enable JIT"
    static let description = IntentDescription("Turns on JIT for Silverspot, as the Enable JIT button does.")
    static let openAppWhenRun = true

    @MainActor func perform() async throws -> some IntentResult {
        SilverspotLinks.shared.run(.enableJIT)
        return .result()
    }
}

struct SilverspotShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: SilverspotPlayIntent(),
                    phrases: ["Play \(\.$game) in \(.applicationName)", "Start \(\.$game) in \(.applicationName)"],
                    shortTitle: "Play Game", systemImageName: "play.fill")
        AppShortcut(intent: SilverspotContinueIntent(),
                    phrases: ["Continue playing in \(.applicationName)", "Resume my game in \(.applicationName)"],
                    shortTitle: "Continue", systemImageName: "play.circle.fill")
        AppShortcut(intent: SilverspotPrepareIntent(),
                    phrases: ["Prepare \(\.$game) in \(.applicationName)"],
                    shortTitle: "Prepare Game", systemImageName: "hare.fill")
        AppShortcut(intent: SilverspotEnableJITIntent(),
                    phrases: ["Enable JIT in \(.applicationName)", "Turn on JIT in \(.applicationName)"],
                    shortTitle: "Enable JIT", systemImageName: "bolt.fill")
    }
}
