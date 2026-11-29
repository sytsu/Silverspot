// SPDX-License-Identifier: GPL-3.0-only
// Copyright 2026 syt contributors
// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.

import SwiftUI
import UIKit
import QuickLook
import UniformTypeIdentifiers

// syt: files and mods, in the app.
//   • BCDFileBrowser: a folder's files (a game's folder, C:, the Mods folder): open folders, read and edit text files (.ini, .cfg,
//     .json, .xml ... with the first original kept as <name>.syt-original), preview and share any file, import files from Files,
//     make, rename and delete, and "Show in Files", which opens the Files app at that folder (shareddocuments://).
//   • BCDFilesAndModsView: a game's page for both: its folder, its saves' drive, and its mods (BCDMods.swift) with a switch each.
// Plain SwiftUI and Foundation: the preview build compiles this file.

enum BCDFilesPlace {
    static var documents: URL { FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0] }
    static var driveC: URL { documents.appendingPathComponent("wine/drive_c", isDirectory: true) }

    /// The Files app, opened at this folder (the app's Documents are shared with Files).
    static func showInFiles(_ folder: URL) {
        guard let path = folder.standardizedFileURL.path.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed),
              let url = URL(string: "shareddocuments://" + path) else { return }
        UIApplication.shared.open(url)
    }

    static let textExtensions: Set<String> = ["ini", "cfg", "conf", "config", "txt", "json", "xml", "lua", "toml", "yaml", "yml", "log",
                                              "properties", "csv", "md", "bat", "cmd", "reg", "vdf", "acf", "inf", "lst", "sii", "scr",
                                              "cs", "js", "html", "htm", "css", "nfo", "ltx", "def", "set", "user", "prefs", "settings"]
    static let maxText = 2 << 20

    static func isText(_ url: URL) -> Bool { textExtensions.contains(url.pathExtension.lowercased()) }

    static func symbol(for url: URL, folder: Bool) -> String {
        if folder { return "folder.fill" }
        switch url.pathExtension.lowercased() {
        case "exe": return "app.badge"
        case "dll", "asi": return "puzzlepiece.extension"
        case "zip", "7z", "rar", "pak", "bsa", "ba2", "vpk": return "archivebox"
        case "png", "jpg", "jpeg", "dds", "tga", "bmp", "gif": return "photo"
        case "ogg", "wav", "mp3", "bank", "fsb": return "waveform"
        case "mp4", "bik", "bk2", "webm", "usm": return "film"
        case "sav", "save", "dat": return "externaldrive"
        default: return isText(url) ? "doc.text" : "doc"
        }
    }
}

struct BCDFileItem: Identifiable, Hashable {
    var id: URL { url }
    let url: URL
    let folder: Bool
    let bytes: Int64
    let modified: Date?
    var name: String { url.lastPathComponent }
}

/// A folder's contents, folders first, then by name.
@MainActor final class BCDFolderModel: ObservableObject {
    let folder: URL
    @Published private(set) var items: [BCDFileItem] = []
    @Published var error: String?
    @Published var showHidden = false

    init(folder: URL) { self.folder = folder }

    func load() {
        let keys: [URLResourceKey] = [.isDirectoryKey, .fileSizeKey, .contentModificationDateKey]
        do {
            let list = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: keys,
                                                                   options: showHidden ? [] : [.skipsHiddenFiles])
            items = list.map { url in
                let v = try? url.resourceValues(forKeys: Set(keys))
                return BCDFileItem(url: url, folder: v?.isDirectory == true, bytes: Int64(v?.fileSize ?? 0), modified: v?.contentModificationDate)
            }
            .sorted { a, b in a.folder != b.folder ? a.folder : a.name.localizedStandardCompare(b.name) == .orderedAscending }
            error = nil
        } catch {
            items = []
            self.error = error.localizedDescription
        }
    }

    func makeFolder(_ name: String) {
        run { try FileManager.default.createDirectory(at: self.folder.appendingPathComponent(name, isDirectory: true), withIntermediateDirectories: false) }
    }

    func rename(_ item: BCDFileItem, to name: String) {
        run { try FileManager.default.moveItem(at: item.url, to: item.url.deletingLastPathComponent().appendingPathComponent(name)) }
    }

    func delete(_ item: BCDFileItem) { run { try FileManager.default.removeItem(at: item.url) } }

    /// Copies files picked in Files into this folder (a file of the same name is replaced).
    func importFiles(_ urls: [URL]) {
        run {
            for source in urls {
                let scoped = source.startAccessingSecurityScopedResource()
                defer { if scoped { source.stopAccessingSecurityScopedResource() } }
                let dest = self.folder.appendingPathComponent(source.lastPathComponent)
                if FileManager.default.fileExists(atPath: dest.path) { try FileManager.default.removeItem(at: dest) }
                try FileManager.default.copyItem(at: source, to: dest)
            }
        }
    }

    private func run(_ work: () throws -> Void) {
        do { try work() } catch { self.error = error.localizedDescription }
        load()
    }
}

/// A folder in a list, with its subfolders opening in place (inside the caller's NavigationStack).
struct BCDFileBrowser: View {
    let folder: URL
    var title: String? = nil
    @StateObject private var model: BCDFolderModel
    @State private var importing = false
    @State private var naming: Naming?
    @State private var nameText = ""
    @State private var deleting: BCDFileItem?
    @State private var preview: URL?
    @State private var editing: BCDFileItem?
    @State private var sharing: BCDFileItem?

    private enum Naming: Identifiable { case newFolder, rename(BCDFileItem)
        var id: String { switch self { case .newFolder: return "new"; case .rename(let item): return item.url.path } }
    }

    init(folder: URL, title: String? = nil) {
        self.folder = folder
        self.title = title
        _model = StateObject(wrappedValue: BCDFolderModel(folder: folder))
    }

    var body: some View {
        List {
            if let error = model.error {
                Label(error, systemImage: "exclamationmark.triangle").foregroundStyle(BCDStyle.amber).font(.system(size: 14))
            }
            if model.items.isEmpty && model.error == nil {
                Text("This folder is empty.").foregroundStyle(BCDStyle.textSoft)
            }
            ForEach(model.items) { item in row(item) }
        }
        .scrollContentBackground(.hidden)
        .background(BCDStyle.ground)
        .navigationTitle(title ?? folder.lastPathComponent)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                Menu {
                    Button { importing = true } label: { Label("Import from Files", systemImage: "square.and.arrow.down") }
                    Button { nameText = "New Folder"; naming = .newFolder } label: { Label("New Folder", systemImage: "folder.badge.plus") }
                    Button { BCDFilesPlace.showInFiles(folder) } label: { Label("Show in Files", systemImage: "folder") }
                    Toggle(isOn: $model.showHidden) { Label("Show Hidden Files", systemImage: "eye") }
                } label: { Image(systemName: "ellipsis.circle") }
                .accessibilityLabel("More")
            }
        }
        .onAppear { model.load() }
        .onChange(of: model.showHidden) { _, _ in model.load() }
        .refreshable { model.load() }
        .fileImporter(isPresented: $importing, allowedContentTypes: [.item], allowsMultipleSelection: true) { result in
            if case .success(let urls) = result { model.importFiles(urls) }
        }
        .quickLookPreview($preview)
        .sheet(item: $editing, onDismiss: { model.load() }) { item in
            NavigationStack { BCDTextFileEditor(url: item.url) }
                .preferredColorScheme(.dark)
        }
        .sheet(item: $sharing) { item in BCDActivitySheet(items: [item.url]) }
        .alert(namingTitle, isPresented: Binding(get: { naming != nil }, set: { if !$0 { naming = nil } })) {
            TextField("Name", text: $nameText).autocorrectionDisabled().textInputAutocapitalization(.never)
            Button("Cancel", role: .cancel) { naming = nil }
            Button("Save") {
                let name = nameText.trimmingCharacters(in: .whitespaces)
                guard !name.isEmpty, !name.contains("/") else { naming = nil; return }
                switch naming {
                case .newFolder?: model.makeFolder(name)
                case .rename(let item)?: model.rename(item, to: name)
                case nil: break
                }
                naming = nil
            }
        }
        .confirmationDialog("Delete \(deleting?.name ?? "")?", isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
                            titleVisibility: .visible) {
            Button("Delete", role: .destructive) { if let item = deleting { model.delete(item) }; deleting = nil }
        } message: {
            Text("It's removed from this device. A game may not start without its files.")
        }
    }

    private var namingTitle: String {
        if case .rename? = naming { return "Rename" }
        return "New Folder"
    }

    @ViewBuilder private func row(_ item: BCDFileItem) -> some View {
        let label = HStack(spacing: 12) {
            Image(systemName: BCDFilesPlace.symbol(for: item.url, folder: item.folder))
                .font(.system(size: 18)).foregroundStyle(item.folder ? BCDStyle.lavender : BCDStyle.textSoft)
                .frame(width: 26)
            VStack(alignment: .leading, spacing: 2) {
                Text(item.name).font(.system(size: 15)).lineLimit(1).truncationMode(.middle)
                Text(detail(item)).font(.system(size: 12)).foregroundStyle(BCDStyle.textSoft)
            }
        }
        Group {
            if item.folder {
                NavigationLink { BCDFileBrowser(folder: item.url) } label: { label }
            } else {
                Button { open(item) } label: { label }.buttonStyle(.plain)
            }
        }
        .listRowBackground(BCDStyle.surface)
        .contextMenu {
            if !item.folder && BCDFilesPlace.isText(item.url) {
                Button { editing = item } label: { Label("Edit", systemImage: "pencil") }
            }
            if !item.folder { Button { preview = item.url } label: { Label("Quick Look", systemImage: "eye") } }
            Button { sharing = item } label: { Label("Share", systemImage: "square.and.arrow.up") }
            if item.folder { Button { BCDFilesPlace.showInFiles(item.url) } label: { Label("Show in Files", systemImage: "folder") } }
            Button { nameText = item.name; naming = .rename(item) } label: { Label("Rename", systemImage: "pencil.line") }
            Button(role: .destructive) { deleting = item } label: { Label("Delete", systemImage: "trash") }
        }
        .swipeActions {
            Button(role: .destructive) { deleting = item } label: { Label("Delete", systemImage: "trash") }
        }
    }

    private func detail(_ item: BCDFileItem) -> String {
        var parts: [String] = []
        if !item.folder { parts.append(BCDFormat.bytes(item.bytes)) }
        if let date = item.modified { parts.append(BCDFormat.dateTime(date)) }
        return parts.isEmpty ? "Folder" : parts.joined(separator: " · ")
    }

    private func open(_ item: BCDFileItem) {
        if BCDFilesPlace.isText(item.url), item.bytes <= BCDFilesPlace.maxText { editing = item } else { preview = item.url }
    }
}

/// A text file, editable: Save writes it back, keeping the first original beside it as <name>.syt-original.
struct BCDTextFileEditor: View {
    let url: URL
    @Environment(\.dismiss) private var dismiss
    @State private var text = ""
    @FocusState private var typing: Bool
    @State private var loaded = ""
    @State private var error: String?
    @State private var encoding: String.Encoding = .utf8

    var body: some View {
        VStack(spacing: 0) {
            if let error {
                Label(error, systemImage: "exclamationmark.triangle").font(.system(size: 13)).foregroundStyle(BCDStyle.amber)
                    .frame(maxWidth: .infinity, alignment: .leading).padding(10)
            }
            TextEditor(text: $text)
                .font(.system(size: 13, design: .monospaced))
                .autocorrectionDisabled()
                .textInputAutocapitalization(.never)
                .scrollContentBackground(.hidden)
                .background(BCDStyle.panel)
                .bcdSmartPunctuationOff()
                .focused($typing)
        }
        .bcdKeyboardDone { typing = false }
        .background(BCDStyle.ground)
        .navigationTitle(url.lastPathComponent)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
            ToolbarItem(placement: .confirmationAction) {
                Button("Save") { save() }.disabled(text == loaded).fontWeight(.semibold)
            }
        }
        .onAppear(perform: load)
    }

    private func load() {
        guard let data = try? Data(contentsOf: url) else { error = "This file can't be read."; return }
        // Windows tools write UTF-16 and Latin-1 as well as UTF-8.
        for candidate in [String.Encoding.utf8, .utf16, .windowsCP1252, .isoLatin1] {
            if let s = String(data: data, encoding: candidate) { text = s; loaded = s; encoding = candidate; return }
        }
        error = "This file isn't text syt can edit."
    }

    private func save() {
        let fm = FileManager.default
        let original = url.appendingPathExtension("syt-original")
        do {
            if !fm.fileExists(atPath: original.path) { try fm.copyItem(at: url, to: original) }
            guard let data = text.data(using: encoding) ?? text.data(using: .utf8) else { error = "This text can't be written."; return }
            try data.write(to: url, options: .atomic)
            loaded = text
            dismiss()
        } catch {
            self.error = error.localizedDescription
        }
    }
}

/// The share sheet.
struct BCDActivitySheet: UIViewControllerRepresentable {
    let items: [Any]
    func makeUIViewController(context: Context) -> UIActivityViewController { UIActivityViewController(activityItems: items, applicationActivities: nil) }
    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}

// MARK: - A game's files and mods

/// What the live side lends the page: turning on "load these DLLs from the game's folder first" for a mod loader.
struct BCDModHooks {
    /// The DLLs the game's config already loads from its folder first (WINEDLLOVERRIDES n,b).
    var nativeFirst: () -> Set<String> = { [] }
    /// Adds DLLs to that list.
    var loadNativeFirst: ([String]) -> Void = { _ in }
}

@MainActor final class BCDModsModel: ObservableObject {
    let store: BCDModStore
    let hooks: BCDModHooks
    @Published private(set) var mods: [BCDMod] = []
    @Published private(set) var busy: String?
    @Published var error: String?
    @Published private(set) var nativeFirst: Set<String> = []

    init(store: BCDModStore, hooks: BCDModHooks) {
        self.store = store
        self.hooks = hooks
    }

    func load() {
        let store = self.store
        Task.detached(priority: .userInitiated) {
            let list = store.mods()
            await MainActor.run { self.mods = list; self.nativeFirst = self.hooks.nativeFirst() }
        }
    }

    func set(_ mod: BCDMod, on: Bool) {
        let name = mod.name
        work(name) { store in if on { try store.enable(name) } else { try store.disable(name) } }
    }
    func delete(_ mod: BCDMod) { let name = mod.name; work(name) { try $0.delete(name) } }
    func setTarget(_ mod: BCDMod, _ target: String) { let name = mod.name; work(name) { try $0.setTarget(name, target) } }

    func add(_ urls: [URL]) {
        work("Adding") { store in
            for url in urls {
                let scoped = url.startAccessingSecurityScopedResource()
                defer { if scoped { url.stopAccessingSecurityScopedResource() } }
                try store.add(from: url)
            }
        }
    }

    func loadNativeFirst(_ names: [String]) {
        hooks.loadNativeFirst(names)
        nativeFirst = hooks.nativeFirst()
    }

    private func work(_ label: String, _ job: @escaping @Sendable (BCDModStore) throws -> Void) {
        guard busy == nil else { return }
        busy = label
        let store = self.store
        Task.detached(priority: .userInitiated) {
            var failure: String?
            do { try job(store) } catch { failure = error.localizedDescription }
            let list = store.mods()
            await MainActor.run {
                self.mods = list
                self.busy = nil
                if let failure { self.error = failure }
            }
        }
    }
}

/// A game's Files & Mods page (a sheet over the game's page).
struct BCDFilesAndModsView: View {
    let title: String
    let gameFolder: URL
    @StateObject private var model: BCDModsModel
    @Environment(\.dismiss) private var dismiss
    @State private var adding = false
    @State private var targetFor: BCDMod?
    @State private var targetText = ""
    @State private var deleting: BCDMod?

    init(title: String, gameFolder: URL, hooks: BCDModHooks = BCDModHooks()) {
        self.title = title
        self.gameFolder = gameFolder
        _model = StateObject(wrappedValue: BCDModsModel(store: BCDModStore(gameFolder: gameFolder, title: title), hooks: hooks))
    }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    NavigationLink { BCDFileBrowser(folder: gameFolder, title: title) } label: {
                        Label("Game Folder", systemImage: "folder.fill")
                    }
                    Button { BCDFilesPlace.showInFiles(gameFolder) } label: { Label("Show in the Files App", systemImage: "arrow.up.forward.app") }
                    NavigationLink { BCDFileBrowser(folder: BCDFilesPlace.driveC, title: "C:") } label: {
                        Label("Windows Drive (C:)", systemImage: "internaldrive")
                    }
                } header: { Text("Files") } footer: {
                    Text("Edit a game's .ini or .cfg here: syt keeps the first original beside it as .syt-original.")
                }
                .listRowBackground(BCDStyle.surface)

                Section {
                    if model.mods.isEmpty {
                        Text("No mods yet. Add a .zip, a .7z or a folder, or copy a mod's folder into Mods › \(model.store.modsFolder.lastPathComponent) in the Files app.")
                            .font(.system(size: 14)).foregroundStyle(BCDStyle.textSoft)
                    }
                    ForEach(model.mods) { mod in modRow(mod) }
                    Button { adding = true } label: { Label("Add a Mod…", systemImage: "plus.circle.fill") }
                        .disabled(model.busy != nil)
                    Button { BCDFilesPlace.showInFiles(model.store.modsFolder) } label: { Label("Open the Mods Folder in Files", systemImage: "folder") }
                } header: {
                    HStack {
                        Text("Mods")
                        if let busy = model.busy { Spacer(); ProgressView().controlSize(.mini); Text(busy).textCase(nil) }
                    }
                } footer: {
                    Text("Turning a mod on copies its files into the game's folder and keeps the game's own files; turning it off puts them back. When two mods have the same file, the one turned on last wins.")
                }
                .listRowBackground(BCDStyle.surface)

                let loaders = Set(model.mods.filter(\.enabled).flatMap(\.loaderDLLs)).subtracting(model.nativeFirst).sorted()
                if !loaders.isEmpty {
                    Section {
                        Text("A mod that is on puts \(loaders.map { $0 + ".dll" }.joined(separator: ", ")) beside the game. Windows on syt loads its own copy unless the game is told to load these from its folder first.")
                            .font(.system(size: 14))
                        if loaders.contains(where: { BCDModStore.graphicsNames.contains($0) }) {
                            Label("A graphics DLL from a mod replaces the one syt draws with, and the game may not start. Try without it if it doesn't.",
                                  systemImage: "exclamationmark.triangle").font(.system(size: 13)).foregroundStyle(BCDStyle.amber)
                        }
                        Button { model.loadNativeFirst(loaders) } label: {
                            Label("Load Them from the Game's Folder", systemImage: "arrow.down.doc")
                        }
                    } header: { Text("Mod loader") }
                    .listRowBackground(BCDStyle.surface)
                }
            }
            .scrollContentBackground(.hidden)
            .background(BCDStyle.ground)
            .navigationTitle("Files & Mods")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() }.fontWeight(.semibold) } }
            .onAppear { model.load() }
            .fileImporter(isPresented: $adding, allowedContentTypes: [.zip, UTType(filenameExtension: "7z") ?? .archive, .folder],
                          allowsMultipleSelection: true) { result in
                if case .success(let urls) = result { model.add(urls) }
            }
            .alert("Error", isPresented: Binding(get: { model.error != nil }, set: { if !$0 { model.error = nil } })) {
                Button("OK", role: .cancel) { model.error = nil }
            } message: { Text(model.error ?? "") }
            .alert("Install Into", isPresented: Binding(get: { targetFor != nil }, set: { if !$0 { targetFor = nil } })) {
                TextField("Folder inside the game (empty: its main folder)", text: $targetText)
                    .autocorrectionDisabled().textInputAutocapitalization(.never)
                Button("Cancel", role: .cancel) { targetFor = nil }
                Button("Save") { if let mod = targetFor { model.setTarget(mod, targetText) }; targetFor = nil }
            } message: { Text("Where this mod's files go, relative to the game's folder (Data, for example).") }
            .confirmationDialog("Delete \(deleting?.name ?? "")?", isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
                                titleVisibility: .visible) {
                Button("Delete Mod", role: .destructive) { if let mod = deleting { model.delete(mod) }; deleting = nil }
            } message: { Text("The mod is turned off first, so the game's own files come back.") }
        }
        .tint(BCDStyle.lavender)
        .preferredColorScheme(.dark)
    }

    private func modRow(_ mod: BCDMod) -> some View {
        Toggle(isOn: Binding(get: { mod.enabled }, set: { model.set(mod, on: $0) })) {
            VStack(alignment: .leading, spacing: 3) {
                Text(mod.name).font(.system(size: 16, weight: .medium)).lineLimit(1)
                Text(modDetail(mod)).font(.system(size: 12)).foregroundStyle(BCDStyle.textSoft).lineLimit(2)
            }
        }
        .disabled(model.busy != nil)
        .contextMenu {
            Button { targetText = mod.target; targetFor = mod } label: { Label("Install Into…", systemImage: "folder.badge.gearshape") }
                .disabled(mod.enabled)
            Button { BCDFilesPlace.showInFiles(model.store.modsFolder.appendingPathComponent(mod.name)) } label: { Label("Show in Files", systemImage: "folder") }
            Button(role: .destructive) { deleting = mod } label: { Label("Delete", systemImage: "trash") }
        }
    }

    private func modDetail(_ mod: BCDMod) -> String {
        var parts = ["\(mod.fileCount) file\(mod.fileCount == 1 ? "" : "s")", BCDFormat.bytes(mod.bytes)]
        if !mod.target.isEmpty { parts.append("into \(mod.target)") }
        if mod.conflicts > 0 { parts.append("\(mod.conflicts) shared with another mod") }
        if !mod.loaderDLLs.isEmpty { parts.append("loader: " + mod.loaderDLLs.joined(separator: ", ")) }
        return parts.joined(separator: " · ")
    }
}
