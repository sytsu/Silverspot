// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-01): the Vulkan backend on a game's page, as Playport has it: Direct3D 8 to 11 through DXVK and Direct3D 12
// through vkd3d-proton, both on KosmicKrisp (build/silverspot-vulkan-pe, SilverspotD3D.h). Two rows under the Vulkan driver in the
// Graphics section, shown where this build has the DLLs and the device can run KosmicKrisp. Each writes a line of the game's own file
// (d3d = dxvk, d3d12 = vkd3d) and, when the game had no Vulkan driver, vulkan = kosmickrisp with it; back to the default takes the
// line out (the Vulkan line stays: the game may use Vulkan itself).

import Foundation

extension BCDGamePageLive {
    /// The Vulkan backend's DLLs are in this build (the IPA build's "Silverspot Vulkan backend" step).
    static let silverspotBackendBundled: Bool = {
        guard let root = Bundle.main.resourceURL?.appendingPathComponent("vulkan/silverspot/arm64ec-windows") else { return false }
        return FileManager.default.isReadableFile(atPath: root.appendingPathComponent("d3d11.dll").path)
    }()

    static let silverspotD3DRow = "silverspot.d3d"
    static let silverspotD3D12Row = "silverspot.d3d12"

    func silverspotBackendRows(_ entry: LibraryEntry) -> [BCDGameSetting] {
        guard Self.silverspotBackendBundled, Self.kosmicKrispUsable else { return [] }
        let profile = GameProfile(windowsPath: entry.windowsPath)
        let d3d = profile.get("d3d") ?? "", d3d12 = profile.get("d3d12") ?? ""
        return [
            BCDGameSetting(id: Self.silverspotD3DRow, title: "Direct3D 8 to 11",
                           kind: .choice([BCDGameChoice(value: "", label: "DXMT (Metal)"), BCDGameChoice(value: "dxvk", label: "DXVK (Vulkan)")]),
                           value: d3d == "dxvk" ? "dxvk" : "", defaultValue: "",
                           note: "DXVK draws the game through Vulkan on KosmicKrisp, as Playport and Proton do; DXMT draws it on Metal directly. "
                             + "Try DXVK for a game DXMT draws wrong or not at all. Choosing it turns KosmicKrisp on for the game. From the next start."),
            BCDGameSetting(id: Self.silverspotD3D12Row, title: "Direct3D 12",
                           kind: .choice([BCDGameChoice(value: "", label: "Default"), BCDGameChoice(value: "vkd3d", label: "vkd3d-proton (Vulkan)")]),
                           value: d3d12 == "vkd3d" ? "vkd3d" : "", defaultValue: "",
                           note: "vkd3d-proton runs a Direct3D 12 game through Vulkan on KosmicKrisp, with DXVK's DXGI. Choosing it turns KosmicKrisp "
                             + "on for the game. From the next start."),
        ]
    }

    /// True when `setting` was one of the rows above.
    func silverspotBackendSet(_ setting: String, to value: String, for game: BCDGame) -> Bool {
        if silverspotSkipIntroSet(setting, to: value, for: game) { return true }   // SilverspotSkipIntro.swift
        if silverspotUpscalerSet(setting, to: value, for: game) { return true }   // SilverspotOptiScaler.swift: DLSS on MetalFX, OptiScaler
        let key: String, word: String
        switch setting {
        case Self.silverspotD3DRow: key = "d3d"; word = "dxvk"
        case Self.silverspotD3D12Row: key = "d3d12"; word = "vkd3d"
        default: return false
        }
        let on = value == word
        setLine(game, key, on ? word : "")
        if on, let entry = entry(for: game), (GameProfile(windowsPath: entry.windowsPath).get("vulkan") ?? "").isEmpty {
            setLine(game, "vulkan", "kosmickrisp")
        }
        onChange?()
        return true
    }
}
