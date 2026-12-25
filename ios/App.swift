// Handy-Drop fuers iPhone: legt alles, was der PC per Kabel schickt, in die Fotos-App.
import Photos
import SwiftUI

private let ink = Color(red: 0.067, green: 0.075, blue: 0.102)
private let blue = Color(red: 0.604, green: 0.678, blue: 0.965)
private let videoTypes: Set<String> = ["mp4", "mov", "m4v"]

@MainActor
final class Importer: ObservableObject {
    @Published var saved = 0
    @Published var waiting = 0
    @Published var failed: [String: String] = [:]
    @Published var denied = false

    private let folder = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        .appendingPathComponent("Handy-Drop", isDirectory: true)

    /// Laeuft, solange die App offen ist. So landet auch das in Fotos, was gerade erst ankommt.
    func run() async {
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let status = await PHPhotoLibrary.requestAuthorization(for: .addOnly)
        denied = status != .authorized && status != .limited
        guard !denied else { return }
        failed = [:]
        while !Task.isCancelled {
            let files = pending()
            waiting = files.count
            for file in files where !Task.isCancelled {
                await save(file)
                waiting -= 1
            }
            try? await Task.sleep(for: .seconds(1))
        }
    }

    private func pending() -> [URL] {
        let all = (try? FileManager.default.contentsOfDirectory(
            at: folder, includingPropertiesForKeys: nil, options: .skipsHiddenFiles)) ?? []
        return all.filter { failed[$0.lastPathComponent] == nil }
            .sorted { $0.lastPathComponent < $1.lastPathComponent }
    }

    private func save(_ file: URL) async {
        let type: PHAssetResourceType = videoTypes.contains(file.pathExtension.lowercased()) ? .video : .photo
        do {
            try await PHPhotoLibrary.shared().performChanges {
                let options = PHAssetResourceCreationOptions()
                options.originalFilename = file.lastPathComponent
                options.shouldMoveFile = true  // braucht keinen doppelten Speicher und raeumt gleich auf
                PHAssetCreationRequest.forAsset().addResource(with: type, fileURL: file, options: options)
            }
            try? FileManager.default.removeItem(at: file)
            saved += 1
        } catch {
            // Datei bleibt liegen; beim naechsten Oeffnen wird sie nochmal versucht
            failed[file.lastPathComponent] = error.localizedDescription
        }
    }
}

struct ContentView: View {
    @StateObject private var importer = Importer()
    @Environment(\.scenePhase) private var phase
    @Environment(\.openURL) private var openURL

    private var title: String {
        if importer.denied { return "No access to Photos" }
        if importer.waiting > 0 { return "\(importer.waiting) to go" }
        if importer.saved > 0 { return "\(importer.saved) in Photos" }
        return "Ready"
    }

    private var detail: String {
        if importer.denied { return "Allow Handy-Drop to add photos." }
        if importer.waiting > 0 { return "Saving to Photos. Keep the app open for a moment." }
        if importer.saved > 0 { return "Done. You'll find everything in the Photos app." }
        return "Drag something into the Handy-Drop window on your PC. It goes straight to Photos here."
    }

    private var symbol: String {
        if importer.denied { return "lock.fill" }
        return importer.saved > 0 && importer.waiting == 0 ? "checkmark" : "arrow.down"
    }

    var body: some View {
        ZStack {
            ink.ignoresSafeArea()
            VStack(spacing: 18) {
                Image(systemName: symbol)
                    .font(.system(size: 60, weight: .semibold))
                    .foregroundStyle(blue)
                    .frame(height: 90)
                    .accessibilityHidden(true)
                Text(title).font(.largeTitle.bold())
                Text(detail).foregroundStyle(.secondary).multilineTextAlignment(.center)
                if importer.denied {
                    Button("Open Settings") {
                        openURL(URL(string: UIApplication.openSettingsURLString)!)
                    }
                    .buttonStyle(.borderedProminent).tint(blue).foregroundStyle(ink)
                }
                ForEach(importer.failed.sorted(by: { $0.key < $1.key }), id: \.key) { name, reason in
                    Text("\(name) didn't work: \(reason)").font(.footnote).foregroundStyle(.red)
                        .multilineTextAlignment(.center)
                }
            }
            .padding(32)
        }
        .preferredColorScheme(.dark)
        .task(id: phase) {
            UIApplication.shared.isIdleTimerDisabled = phase == .active
            if phase == .active { await importer.run() }
        }
    }
}

@main
struct HandyDropApp: App {
    var body: some Scene {
        WindowGroup { ContentView() }
    }
}
