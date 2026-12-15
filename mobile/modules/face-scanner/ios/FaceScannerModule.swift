import ExpoModulesCore
import UIKit

public class FaceScannerModule: Module {
  private var scanner: Scanner?
  private let background = BackgroundScan()
  private let loadLock = NSLock()

  private func loaded() throws -> Scanner {
    loadLock.lock(); defer { loadLock.unlock() }
    if let s = scanner { return s }
    guard let bundleURL = Bundle(for: FaceScannerModule.self).url(forResource: "FaceScannerModels", withExtension: "bundle")
            ?? Bundle.main.url(forResource: "FaceScannerModels", withExtension: "bundle") else {
      throw Exception(name: "ModelsMissing", description: "The face models are missing from the app")
    }
    let cache = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].appendingPathComponent("coreml-models")
    let s = try Scanner(modelDir: bundleURL, cacheDir: cache)
    scanner = s
    return s
  }

  public func definition() -> ModuleDefinition {
    Name("FaceScanner")
    Events("onBackgroundStop")

    OnCreate {
      self.background.onStop = { [weak self] in self?.sendEvent("onBackgroundStop", [:]) }
    }

    // Asks the phone to keep scanning after the person leaves the app. False when it won't.
    AsyncFunction("beginBackground") { (total: Int, title: String, subtitle: String) -> Bool in
      self.background.begin(total: total, title: title, subtitle: subtitle)
    }.runOnQueue(.main)

    AsyncFunction("updateBackground") { (done: Int, total: Int, subtitle: String) in
      self.background.progress(done: done, total: total, subtitle: subtitle)
    }

    AsyncFunction("endBackground") { (success: Bool) in
      self.background.end(success: success)
    }

    AsyncFunction("load") { () -> [String: Any] in
      ["accelerator": try self.loaded().accelerator]
    }

    // Finds every face in a photo and returns one face fingerprint per face.
    // uri: ph://<asset id> for the photo library, or file:// for a picked file.
    AsyncFunction("analyze") { (uri: String, reference: Bool) -> [String: Any] in
      let scanner = try self.loaded()
      return try autoreleasepool {
        let r = try scanner.analyse(uri: uri, reference: reference)
        var boxes: [Double] = []
        for f in r.faces {
          boxes += [Double(f.box[0]) / Double(r.width), Double(f.box[1]) / Double(r.height),
                    Double(f.box[2]) / Double(r.width), Double(f.box[3]) / Double(r.height)]
        }
        var flat = r.embeddings.flatMap { $0 }
        let data = Data(bytes: &flat, count: flat.count * 4)
        return ["boxes": boxes, "scores": r.faces.map { Double($0.score) }, "embeddings": data, "width": r.width, "height": r.height]
      }
    }

    // The system share sheet, for photos already on the phone (file:// URLs).
    AsyncFunction("share") { (urls: [URL], promise: Promise) in
      guard let root = UIApplication.shared.connectedScenes.compactMap({ ($0 as? UIWindowScene)?.keyWindow }).first?.rootViewController else {
        promise.resolve(false)
        return
      }
      var top = root
      while let next = top.presentedViewController { top = next }
      let sheet = UIActivityViewController(activityItems: urls, applicationActivities: nil)
      sheet.popoverPresentationController?.sourceView = top.view
      sheet.popoverPresentationController?.sourceRect = CGRect(x: top.view.bounds.midX, y: top.view.bounds.maxY - 80, width: 1, height: 1)
      sheet.completionWithItemsHandler = { _, completed, _, _ in promise.resolve(completed) }
      top.present(sheet, animated: true)
    }.runOnQueue(.main)
  }
}
