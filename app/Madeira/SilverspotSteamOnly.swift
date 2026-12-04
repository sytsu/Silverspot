// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): Silverspot is a Steam app. GOG, Epic Games, itch.io, EA, Amazon Games and the Windows launchers
// (Battle.net, the EA app...) are switched off and out of sight.

import Foundation

// BCD's other stores stay in the source (tools/silverspot-sync.py merges BCD every six hours), but Silverspot neither starts nor
// shows them:
// - apply() (MadeiraApp.init, before any store model starts) exports env.BCD_GOG, BCD_EPIC, BCD_ITCH, BCD_EA and BCD_AMAZON = 0, so each
//   store's engine is off: no sign-in, no library refresh, no download. A bcd.cfg line (env.BCD_GOG = 1) still wins, as everywhere.
// - BCDAccounts shows a store's card only while that store is on; BCDAccountsLive hands no itch.io, EA or Amazon cards.
// - The library's chips, the recommended list's chips and Settings name Steam alone; the launchers' chips and entries are hidden.
// Preview-safe (tools/ui-preview.py builds it into the preview app): Foundation only.
enum SilverspotSteamOnly {
    static let on = true

    /// The engine switches of BCD's other stores (MadeiraConfig.flag names).
    static let storeSwitches = ["BCD_GOG", "BCD_EPIC", "BCD_ITCH", "BCD_EA", "BCD_AMAZON"]

    /// At app start. Never replaces a value already set.
    static func apply() {
        guard on else { return }
        for name in storeSwitches { setenv(name, "0", 0) }
    }

    /// Whether the interface lists this store (its library chip, its account).
    static func lists(_ front: BCDStoreFront) -> Bool { !on || front == .steam || front == .local }

    /// Whether the recommended list offers this store's chip.
    static func offers(_ store: BCDRecommendedStore) -> Bool { !on || store == .steam || store == .drmFree }

    /// The recommended list's chips (BCDRecommendedCatalogView: the model's own list stays whole, BCD's host check compiles it alone).
    static func offers(_ filter: BCDRecommendedFilter) -> Bool {
        if case .store(let store) = filter { return offers(store) }
        return true
    }

}
