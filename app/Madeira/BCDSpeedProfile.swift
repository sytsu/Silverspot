// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 Silverspot contributors
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import Foundation

// Silverspot: a game's speed in one choice, at the top of its Options. Each profile is a set of lines in the game's own file (the same lines
// Options › CPU translation and the config editor write), so it shows there too, applies from the next start, and Standard takes the
// lines out again:
//   Accurate   x86 memory order with vector and block copies, small translation blocks, exact x87: for a game that breaks at random.
//   Standard   what Silverspot and the game's recommended list set.
//   Fast       ordered loads and stores, but not vector or block copies (FEX's "Performance"): fewer barriers, the usual speed-up.
//   Fastest    no x86 memory ordering at all, fast x87: the most speed; a game with many threads may crash or glitch.
//   Battery    Fast, with guest threads at an efficiency QoS (eco scheduling): cooler and longer, a little slower.
// Plain values (the preview build compiles this file); BCDSpeedProfileLive.swift reads and writes the game's file.

enum BCDSpeedProfile: String, CaseIterable, Identifiable {
    case accurate, standard = "", fast, fastest, battery
    var id: String { rawValue }

    static let key = "speed.profile"

    static let tso = "env.FEX_TSOENABLED"
    static let vector = "env.FEX_VECTORTSOENABLED"
    static let memcpy = "env.FEX_MEMCPYSETTSOENABLED"
    static let halfBarrier = "env.FEX_HALFBARRIERTSOENABLED"
    static let multiblock = "env.FEX_MULTIBLOCK"
    static let x87 = "env.FEX_X87REDUCEDPRECISION"
    static let eco = "eco"
    /// Every line a profile may set.
    static let keys = [tso, vector, memcpy, halfBarrier, multiblock, x87, eco]

    var title: String {
        switch self {
        case .accurate: return "Accurate"
        case .standard: return "Standard"
        case .fast: return "Fast"
        case .fastest: return "Fastest"
        case .battery: return "Battery"
        }
    }

    /// The game's lines for the profile: key -> value; a key left out is taken out of the file.
    var lines: [String: String] {
        switch self {
        case .standard: return [:]
        case .accurate: return [Self.tso: "1", Self.vector: "1", Self.memcpy: "1", Self.halfBarrier: "0", Self.multiblock: "0", Self.x87: "0"]
        case .fast: return [Self.tso: "1", Self.vector: "0", Self.memcpy: "0", Self.halfBarrier: "1", Self.multiblock: "1"]
        case .fastest: return [Self.tso: "0", Self.vector: "0", Self.memcpy: "0", Self.multiblock: "1", Self.x87: "1"]
        case .battery: return [Self.tso: "1", Self.vector: "0", Self.memcpy: "0", Self.halfBarrier: "1", Self.multiblock: "1", Self.eco: "1"]
        }
    }

    /// The edits that make this profile the game's: every profile key, its value or "" (the line goes).
    var edits: [String: String] {
        var out: [String: String] = [:]
        for key in Self.keys { out[key] = lines[key] ?? "" }
        return out
    }

    /// Which profile the game's file amounts to; nil when its lines match none (set by hand: "Custom").
    static func current(_ get: (String) -> String?) -> BCDSpeedProfile? {
        let values = Dictionary(uniqueKeysWithValues: keys.map { ($0, (get($0) ?? "").trimmingCharacters(in: .whitespaces)) })
        return allCases.first { profile in keys.allSatisfy { (values[$0] ?? "") == (profile.lines[$0] ?? "") } }
    }

    static let note = "How Silverspot translates the game's processor code. Fast suits most games; Fastest gives the most speed but can make a game with many threads crash or glitch; Accurate is slowest and for a game that breaks at random. Battery is Fast with the game's threads at a cooler, power-saving priority. From the next start."
}
