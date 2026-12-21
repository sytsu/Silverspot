// SPDX-License-Identifier: GPL-3.0-only
// Silverspot (2026-12-04): Prepare runs as a continued-processing task on iOS 26 and later (brief L5).

import BackgroundTasks
import Foundation
import UIKit

// Prepare (SilverspotPrepare.swift) starts a game to fill the translation cache. On iOS 26 it is also submitted as a
// BGContinuedProcessingTask ("<bundle id>.download.prepare", under Info.plist's "<bundle id>.download.*", which BCD's
// check-steam-library.py keeps as the only task wildcard besides pairing), as Steam downloads are
// (SteamDownloadBackground.swift): iOS shows the system progress view with Cancel, and the run keeps going with the screen locked.
// Progress is the time spent against the 20-minute cap. The system's Cancel, or the task's expiry, stops preparing as the game page's
// Stop does (what was translated is kept). Refused or older iOS: Prepare runs as before, through the background-run setting.
@MainActor final class SilverspotPrepareTask {
    static let shared = SilverspotPrepareTask()

    private var task: AnyObject?          // BGContinuedProcessingTask
    private var pending = false
    private var registered: String?
    private var title = ""

    private var identifier: String? {
        let permitted = Bundle.main.object(forInfoDictionaryKey: "BGTaskSchedulerPermittedIdentifiers") as? [String] ?? []
        guard let wildcard = permitted.first(where: { $0.hasSuffix(".download.*") }) else { return nil }
        return String(wildcard.dropLast()) + "prepare"
    }

    private func log(_ line: String) { LogStore.shared.log("[prepare] continued-processing " + line) }

    /// Prepare started for `title`.
    func begin(title: String) {
        self.title = title
        guard #available(iOS 26.0, *) else { return }
        submit()
    }

    /// Seconds run so far, against the cap.
    func progress(elapsed: TimeInterval, cap: TimeInterval) {
        guard #available(iOS 26.0, *), let task = task as? BGContinuedProcessingTask else { return }
        task.progress.totalUnitCount = Int64(cap)
        task.progress.completedUnitCount = Int64(min(max(0, elapsed), cap))
        task.updateTitle("Preparing \(title)", subtitle: "Translating its code for a fast start")
    }

    /// The pipeline stage (roadmap S6, SilverspotPipelineRebuild.swift): pipelines done of the manifest's.
    func pipelineProgress(done: Int64, total: Int64) {
        guard #available(iOS 26.0, *), let task = task as? BGContinuedProcessingTask else { return }
        task.progress.totalUnitCount = max(1, total)
        task.progress.completedUnitCount = min(max(0, done), total)
        task.updateTitle("Preparing \(title)", subtitle: "Rebuilding pipelines: \(done) of \(total)")
    }

    /// The shader stage (roadmap S7, SilverspotShaderScavenge.swift): files looked at of the install folder's.
    func shaderProgress(converted: Int64, files: Int64, total: Int64) {
        guard #available(iOS 26.0, *), let task = task as? BGContinuedProcessingTask else { return }
        task.progress.totalUnitCount = max(1, total)
        task.progress.completedUnitCount = min(max(0, files), total)
        task.updateTitle("Preparing \(title)", subtitle: "Converting shaders: \(converted)")
    }

    /// Silverspot (2026-12-06, roadmap C4b): the ahead-of-time stage, blocks handled of all found (SilverspotAOT.swift).
    func aotProgress(compiled: Int, starts: Int) {
        guard #available(iOS 26.0, *), let task = task as? BGContinuedProcessingTask else { return }
        let all = max(starts, 1)
        task.progress.totalUnitCount = Int64(all)
        task.progress.completedUnitCount = Int64(min(max(0, compiled), all))
        let left = SilverspotPrepare.shared.progress(for: SilverspotPrepare.shared.preparing ?? "")?.left
        task.updateTitle("Preparing \(title)", subtitle: "Translating ahead of time: \(compiled) of \(starts) blocks" + (left.map { ". " + $0 } ?? ""))
    }

    /// Prepare ended (done, stopped, or the game closed).
    func end(success: Bool) {
        pending = false
        if #available(iOS 26.0, *), let task = task as? BGContinuedProcessingTask {
            task.setTaskCompleted(success: success)
            log("completed success=\(success ? 1 : 0)")
        }
        task = nil
    }

    @available(iOS 26.0, *)
    private func submit() {
        guard task == nil, !pending, let identifier else { return }
        if registered != identifier {
            let ok = BGTaskScheduler.shared.register(forTaskWithIdentifier: identifier, using: .main) { task in
                guard let task = task as? BGContinuedProcessingTask else { task.setTaskCompleted(success: false); return }
                MainActor.assumeIsolated { SilverspotPrepareTask.shared.attach(task) }
            }
            guard ok else { log("register refused"); return }
            registered = identifier
        }
        let request = BGContinuedProcessingTaskRequest(identifier: identifier, title: "Preparing \(title)",
                                                       subtitle: "Translating its code for a fast start")
        request.strategy = .fail
        do {
            try BGTaskScheduler.shared.submit(request)
            pending = true
            log("submitted")
        } catch {
            log("refused (\(error.localizedDescription)); Prepare goes on through the background-run setting")
        }
    }

    @available(iOS 26.0, *)
    private func attach(_ task: BGContinuedProcessingTask) {
        pending = false
        guard SilverspotPrepare.shared.preparing != nil else { task.setTaskCompleted(success: true); return }
        self.task = task
        task.progress.totalUnitCount = Int64(SilverspotPrepare.maximumSeconds)
        task.expirationHandler = {
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    SilverspotPrepareTask.shared.log("expired or cancelled; stopping Prepare (what was translated is kept)")
                    SilverspotPrepare.shared.cancel()
                    SilverspotPrepareTask.shared.end(success: false)
                }
            }
        }
        log("running")
    }
}
