import BackgroundTasks
import Foundation

/// Keeps a scan the person started running after they leave the app (iOS 26 and later),
/// with the system's progress card on the Lock Screen. Older iOS pauses the scan in the background.
final class BackgroundScan {
  // Info.plist permits "dev.photofinder.app.scan.*"; each scan gets its own id, since an id may be registered only once.
  private static let prefix = "dev.photofinder.app.scan."
  private let lock = NSLock()
  private var task: AnyObject?  // the running BGContinuedProcessingTask
  private var wanted = false
  private var done: Int64 = 0
  private var total: Int64 = 0
  var onStop: (() -> Void)?

  func begin(total: Int, title: String, subtitle: String) -> Bool {
    guard #available(iOS 26.0, *) else { return false }
    end(success: true)
    lock.lock(); wanted = true; done = 0; self.total = Int64(total); lock.unlock()
    let id = Self.prefix + UUID().uuidString
    let registered = BGTaskScheduler.shared.register(forTaskWithIdentifier: id, using: nil) { [weak self] t in
      guard let t = t as? BGContinuedProcessingTask else { return }
      guard let self else { t.setTaskCompleted(success: true); return }
      t.expirationHandler = { [weak self, weak t] in
        guard let self, let t else { return }
        self.lock.lock(); if self.task === t { self.task = nil; self.wanted = false }; self.lock.unlock()
        t.setTaskCompleted(success: false)
        self.onStop?()
      }
      self.lock.lock()
      guard self.wanted else { self.lock.unlock(); t.setTaskCompleted(success: true); return }
      self.task = t
      t.progress.totalUnitCount = self.total
      t.progress.completedUnitCount = self.done
      self.lock.unlock()
    }
    guard registered else { NSLog("PhotoFinder: background scan id not permitted"); return false }
    let request = BGContinuedProcessingTaskRequest(identifier: id, title: title, subtitle: subtitle)
    request.strategy = .fail  // busy phone: scan in the app only, rather than start later out of the blue
    do {
      try BGTaskScheduler.shared.submit(request)
      return true
    } catch {
      NSLog("PhotoFinder: background scan refused: \(error)")
      lock.lock(); wanted = false; lock.unlock()
      return false
    }
  }

  func progress(done: Int, total: Int, subtitle: String) {
    guard #available(iOS 26.0, *) else { return }
    lock.lock()
    self.done = Int64(done); self.total = Int64(total)
    let t = task as? BGContinuedProcessingTask
    lock.unlock()
    guard let t else { return }
    t.progress.totalUnitCount = Int64(total)
    t.progress.completedUnitCount = Int64(done)
    t.updateTitle(t.title, subtitle: subtitle)
  }

  func end(success: Bool) {
    guard #available(iOS 26.0, *) else { return }
    lock.lock()
    let t = task as? BGContinuedProcessingTask
    task = nil; wanted = false
    lock.unlock()
    t?.setTaskCompleted(success: success)
  }
}
