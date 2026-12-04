// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): Graphics: Automatic, the Direct3D backend per game (brief G3). Off until tried on a device.

import Foundation
import Metal

// bcd.cfg's graphics-auto = 1 turns it on (a game's own graphics-auto = 0 leaves that game out). At each start (SilverspotDefaults,
// before Wine) the game gets, in this order:
//   1. Silverspot's measured list (`measured`, by Steam App ID): the faster backend an A/B test on a device found;
//   2. the Direct3D-version rule (`rule`): Direct3D 9 through DXVK, as Playport does. Playport also sends Direct3D 12 to vkd3d-proton;
//      Silverspot keeps BCD's Direct3D 12 until that is measured, and BCD's DXMT has its own Direct3D 9 front end, which the A/B tests
//      will weigh against DXVK;
//   3. after a start on the automatic choice that never showed a frame (a crash or a black screen, by the launch timeline), the other
//      backend; after two such starts the game goes back to the default and automatic leaves it alone.
// The choice is written as Silverspot's defaults (d3d = dxvk / d3d12 = vkd3d with vulkan = kosmickrisp), so a game's own d3d, d3d12 or
// vulkan line and bcd.cfg's still win; a game with its own d3d or d3d12 line is not touched at all. Only where this build has the
// Vulkan backend and the device can run KosmicKrisp (the game page's rows, SilverspotBackend.swift). Log tag: [graphics-auto].
enum SilverspotGraphicsAuto {
    static let key = "graphics-auto"

    enum Backend: String, Codable {
        case dxmt, dxvk, d3d12, vkd3d
        var other: Backend {
            switch self { case .dxmt: return .dxvk; case .dxvk: return .dxmt; case .d3d12: return .vkd3d; case .vkd3d: return .d3d12 }
        }
        /// The lines Silverspot's defaults get (nothing for a default backend).
        var lines: [(String, String)] {
            switch self {
            case .dxvk: return [("d3d", "dxvk"), ("vulkan", "kosmickrisp")]
            case .vkd3d: return [("d3d12", "vkd3d"), ("vulkan", "kosmickrisp")]
            case .dxmt, .d3d12: return []
            }
        }
        var words: String {
            switch self { case .dxmt: return "DXMT"; case .dxvk: return "DXVK"; case .d3d12: return "the default Direct3D 12"; case .vkd3d: return "vkd3d-proton" }
        }
    }

    enum Version: String, Codable { case d3d9, d3d11, d3d12, unknown }

    /// A/B results from a device: Steam App ID → the faster backend. Empty until measured (brief G3: five Direct3D 9 games).
    static let measured: [Int: Backend] = [:]
    /// The Direct3D-version rule.
    static let rule: [Version: Backend] = [.d3d9: .dxvk]

    static func defaultBackend(_ v: Version) -> Backend { v == .d3d12 ? .d3d12 : .dxmt }

    /// What a game remembers between starts.
    struct Memory: Codable, Equatable {
        var program: String
        var version: Version
        var backend: Backend
        var startedAt: Date?
        var failures = 0
        var gaveUp = false
        var why = ""
    }

    /// The choice for this start, from the game's memory (nil the first time) and the timeline records since its last start.
    static func decide(appID: Int?, version: Version, memory: Memory?, records: [SilverspotLaunchTimeline.Record], program: String) -> Memory {
        let base = defaultBackend(version)
        var m = memory ?? Memory(program: program, version: version, backend: base)
        if m.program != program || m.version != version { m = Memory(program: program, version: version, backend: base) }
        if m.gaveUp { m.backend = base; m.why = "two starts showed no picture; the default stays"; return m }
        // The last automatic start: a frame on screen settles it; a start that ended without one counts as a failure.
        if let since = m.startedAt {
            let after = records.filter { $0.date >= since.addingTimeInterval(-5) && !$0.ended.isEmpty }
            if after.contains(where: { $0.stages["first-frame"] != nil }) {
                m.failures = 0
            } else if !after.isEmpty {
                m.failures += 1
                if m.failures >= 2 { m.gaveUp = true; m.backend = base; m.why = "two starts showed no picture; back to the default"; return m }
                m.backend = m.backend.other
                m.why = "the last start showed no picture; trying \(m.backend.words)"
                return m
            }
        }
        if memory == nil || memory?.program != program || memory?.version != version {
            if let appID, let measuredBackend = measured[appID] {
                m.backend = measuredBackend; m.why = "measured on a device"
            } else if let byRule = rule[version] {
                m.backend = byRule; m.why = "\(version.rawValue) rule"
            } else {
                m.backend = base; m.why = "\(version.rawValue): the default"
            }
        }
        return m
    }

    /// The game's Direct3D, from its program's imports and else its folder (BCDGraphicsScan, at most a few seconds).
    static func version(program: URL, root: URL) -> Version {
        if let info = BCDGraphicsScan.inspect(program) {
            let imports = info.imports
            if imports.contains("d3d12.dll") { return .d3d12 }
            if imports.contains("d3d11.dll") || imports.contains("d3d10.dll") || imports.contains("d3d10_1.dll") { return .d3d11 }
        }
        let scan = BCDGraphicsScan.scan(root)
        if let modern = scan.modern?.lowercased() { return modern.contains("d3d12") ? .d3d12 : .d3d11 }
        if scan.complete, scan.webEngine == nil, scan.d3d9x64 != nil || scan.d3d9x86 != nil { return .d3d9 }
        return .unknown
    }

    // MARK: At a start

    /// The Vulkan backend's DLLs are in this build and the device can run KosmicKrisp (as the game page's rows ask:
    /// BCDGamePageLive.silverspotBackendBundled and kosmicKrispUsable, read here off the main actor).
    static let vulkanBackendReady: Bool = {
        guard let res = Bundle.main.resourceURL else { return false }
        let fm = FileManager.default
        guard fm.isReadableFile(atPath: res.appendingPathComponent("vulkan/silverspot/arm64ec-windows/d3d11.dll").path),
              fm.isReadableFile(atPath: res.appendingPathComponent("gl/libvulkan_kosmickrisp.dylib").path) else { return false }
        if #available(iOS 26.0, *) { return MTLCreateSystemDefaultDevice()?.supportsFamily(.metal4) ?? false }
        return false
    }()

    private static var file: URL? {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("Silverspot/GraphicsAuto.json")
    }

    static func loadAll() -> [String: Memory] {
        guard let file, let data = try? Data(contentsOf: file) else { return [:] }
        return (try? JSONDecoder().decode([String: Memory].self, from: data)) ?? [:]
    }

    private static func saveAll(_ all: [String: Memory]) {
        guard let file, let data = try? JSONEncoder().encode(all) else { return }
        try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? data.write(to: file, options: .atomic)
    }

    /// Silverspot's default lines for the game about to start (SilverspotDefaults.lines); none while off.
    static func linesAtStart() -> [(String, String)] {
        guard MadeiraConfig.get(key) == "1", vulkanBackendReady,
              let entry = LibraryModel.shared.activeEntry, entry.desktop != true,
              let program = LibraryEntry.hostURL(ofWindowsPath: entry.launchWindowsPath) else { return [] }
        let profile = GameProfile(windowsPath: entry.windowsPath)
        guard profile.get(key) != "0", (profile.get("d3d") ?? "").isEmpty, (profile.get("d3d12") ?? "").isEmpty else { return [] }
        let game = entry.steamAppID.map(BCDLiveID.steam) ?? BCDLiveID.local(entry.id)
        var all = loadAll()
        let known = all[game]
        let version = known?.program == program.path ? known!.version : version(program: program, root: SilverspotSkipIntro.root(ofProgram: program))
        var m = decide(appID: entry.steamAppID, version: version, memory: known, records: SilverspotLaunchTimeline.load(game), program: program.path)
        m.startedAt = Date()
        all[game] = m
        saveAll(all)
        LogStore.shared.log("[graphics-auto] \(game): \(version.rawValue) → \(m.backend.words) (\(m.why))")
        return m.backend.lines
    }
}
