// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): DLSS Super Resolution on MetalFX's temporal scaler for a game with dlss-metalfx = 1 (brief G1). Off until tried on a device.

import Foundation
import Metal
import MetalFX

// A game's own dlss-metalfx = 1 (or bcd.cfg's, for every game) at its start (SilverspotDefaults.apply, before Wine):
// - Needs _nvngx.dll in this build (tools/build-dxmt-nvngx.sh: DXMT's NGX for Direct3D 11, Silverspot's half for madeira-d3d12's
//   Direct3D 12) and a GPU with MetalFX's temporal scaler (MTLFXTemporalScalerDescriptor.supportsDevice).
// - Turns on Report an NVIDIA GPU for the session (DXMT_ENABLE_NVEXT and its two display switches, DXGI device id 2544 when no GPU card
//   is chosen): the game then sees an RTX card, DXMT's dxgi.dll registers NGXCore's folder, and the game's NGX library loads
//   _nvngx.dll from Wine's builtin DLLs. SILVERSPOT_DLSS_MAX_SCALE carries this GPU's largest input-to-output scale, so the DLSS quality
//   modes ask for render sizes the scaler takes (tools/patch-dxmt-nvngx.py, silverspot_ngx_exec.inc).
// - Without the temporal scaler, the game gets MetalFX spatial scaling of its picture instead (metalfx-upscale = fit, Direct3D 12's
//   present path), as Silverspot's default only, so the game's own lines win.
// - A session with DLSS on that ends with a crash status writes dlss-metalfx = 0 into the game's own file (auto-tune's way: the game
//   page shows it and the user can set it back). Log tag: [dlss].
// Frame Generation through MTLFXFrameInterpolator is a later, separate task (brief G1 step 5).
enum SilverspotDLSS {
    static let key = "dlss-metalfx"

    /// The game whose session has DLSS on (its Windows path), nil otherwise.
    nonisolated(unsafe) private(set) static var active: String?

    static var bundled: Bool {
        guard let res = Bundle.main.resourceURL else { return false }
        return FileManager.default.isReadableFile(atPath: res.appendingPathComponent("arm64ec-windows/_nvngx.dll").path)
    }

    /// Whether this GPU has MetalFX's temporal scaler, and its largest scale (input to output).
    static let temporal: (supported: Bool, maxScale: Float) = {
        guard let device = MTLCreateSystemDefaultDevice(), MTLFXTemporalScalerDescriptor.supportsDevice(device) else { return (false, 0) }
        if #available(iOS 17.0, *) { return (true, MTLFXTemporalScalerDescriptor.supportedInputContentMaxScale(device: device)) }
        return (true, 2)
    }()

    /// What a game file and bcd.cfg ask for (the game's own line wins).
    static func wanted(_ profile: GameProfile?) -> Bool {
        (profile?.get(key) ?? MadeiraConfig.get(key)) == "1" || SilverspotOptiScaler.placedThisSession
    }

    /// At a start, before Wine (SilverspotDefaults.lines): the switches, and Silverspot's default lines (the spatial fallback).
    static func linesAtStart() -> [(String, String)] {
        active = nil
        unsetenv("SILVERSPOT_DLSS_MAX_SCALE")
        guard let entry = LibraryModel.shared.activeEntry, entry.desktop != true else { return [] }
        let profile = GameProfile(windowsPath: entry.windowsPath)
        guard wanted(profile) else { return [] }
        guard temporal.supported else {
            LogStore.shared.log("[dlss] dlss-metalfx = 1, but this GPU has no MetalFX temporal scaler: MetalFX spatial scaling of the picture instead (metalfx-upscale = fit)")
            return [("metalfx-upscale", "fit")]
        }
        guard bundled else {
            LogStore.shared.log("[dlss] dlss-metalfx = 1, but this build has no _nvngx.dll (tools/build-dxmt-nvngx.sh did not run): DLSS stays off")
            return []
        }
        setenv("DXMT_ENABLE_NVEXT", "1", 1)
        setenv("DXMT_WSI_MONITOR_IDENTITY", "1", 1)
        setenv("DXMT_WSI_MODE_TABLE", "1", 1)
        setenv("SILVERSPOT_DLSS_MAX_SCALE", String(format: "%.2f", temporal.maxScale), 1)
        // The RTX 3060 win32u registers with the switch (as Report an NVIDIA GPU does), unless a GPU card or a device id is chosen.
        let config = getenv("DXMT_CONFIG").map { String(cString: $0) } ?? ""
        if !config.contains("customDeviceId") {
            setenv("DXMT_CONFIG", config.isEmpty ? "dxgi.customDeviceId=2544" : config + ";dxgi.customDeviceId=2544", 1)
        }
        active = entry.windowsPath
        LogStore.shared.log("[dlss] on: DLSS Super Resolution on MetalFX's temporal scaler (up to \(String(format: "%.1f", temporal.maxScale))x), Report an NVIDIA GPU for this session")
        return []
    }

    /// The session ended (LibraryModel.finish). A crash with DLSS on turns it off in the game's own file.
    static func sessionEnded() {
        guard let path = active else { return }
        active = nil
        var status: UInt32 = 0
        guard wine_crash_exit_status(&status) != 0 else { return }
        SilverspotOptiScaler.crashed(path)
        GameProfile(windowsPath: path).set(key, "0")
        LogStore.shared.log("[dlss] the game crashed with DLSS on (status " + String(format: "0x%08X", status)
                            + "): dlss-metalfx = 0 in its own settings from now on; set it to 1 there to try again")
    }
}
