import Foundation

/// Runs the two face models. Detector: RetinaFace-R34 (MIT). Recognizer: TFace IR-50 (Apache-2.0).
/// On iPhone both run through Core ML on the Neural Engine, at fixed input sizes so Core ML compiles them once.
final class Scanner {
  static let detSide = 1024
  static let cropFullBelow: Float = 112  // a face narrower than this on the 1024 copy is cut from a sharper copy
  static let fullSide = 4096

  private let detector: OrtRunner
  private let recognizer: OrtRunner
  let accelerator: String
  // One photo on the models at a time; decoding the next photo overlaps with it.
  private let modelQueue = DispatchQueue(label: "photofinder.models")

  init(modelDir: URL, cacheDir: URL) throws {
    try FileManager.default.createDirectory(at: cacheDir, withIntermediateDirectories: true)
    let det = modelDir.appendingPathComponent("det1024.onnx").path
    let rec = modelDir.appendingPathComponent("rec1.onnx").path
    func runner(_ path: String, _ coreML: Bool) throws -> OrtRunner {
      try OrtRunner(modelPath: path, coreML: coreML, cacheDir: cacheDir.path)
    }
    // Core ML must give the same answers as the CPU on this device, or it is not used: on the iOS
    // simulator it returns one fingerprint for every face. Checked once per app and iOS version.
    let info = Bundle.main.infoDictionary
    let version = "\(info?["CFBundleVersion"] ?? "")-\(ProcessInfo.processInfo.operatingSystemVersionString)"
    let defaults = UserDefaults.standard
    let allowed = !defaults.bool(forKey: "ort_cpu_only")
    func checked(_ path: String, _ name: String, shape: [NSNumber], output: String, scale: Float) throws -> OrtRunner {
      let key = "coreml-ane-agrees-\(name)-\(version)"
      guard allowed, defaults.object(forKey: key) as? Bool ?? true else { return try runner(path, false) }
      let fast = try runner(path, true)
      if !fast.usesCoreML || defaults.object(forKey: key) != nil { return fast }
      let agrees = try Self.agree(fast, try runner(path, false), shape: shape, output: output, scale: scale)
      defaults.set(agrees, forKey: key)
      return agrees ? fast : try runner(path, false)
    }
    detector = try checked(det, "det", shape: [1, 3, 1024, 1024], output: "loc", scale: 100)
    recognizer = try checked(rec, "rec", shape: [1, 3, 112, 112], output: "emb", scale: 1)
    accelerator = [detector.usesCoreML, recognizer.usesCoreML].map { $0 ? "neural-engine" : "cpu" }.joined(separator: "+")
  }

  /// Runs two different test inputs through both runners: the answers must match, and differ from each other.
  private static func agree(_ a: OrtRunner, _ b: OrtRunner, shape: [NSNumber], output: String, scale: Float) throws -> Bool {
    let n = shape.reduce(1) { $0 * $1.intValue }
    func probe(_ seed: Float) -> Data {
      let v = (0..<n).map { i -> Float in scale * sin(Float(i % 9973) * 0.37 * seed + Float(i / 4096) * 0.11) }
      return v.withUnsafeBufferPointer { Data(buffer: $0) }
    }
    var outs: [[Float]] = []
    for seed: Float in [1, 2.3] {
      let x = probe(seed)
      let ya = try floats(a.run(x, shape: shape, outputs: [output])[output])
      let yb = try floats(b.run(x, shape: shape, outputs: [output])[output])
      if cosine(ya, yb) < 0.99 { return false }
      outs.append(ya)
    }
    return cosine(outs[0], outs[1]) < 0.98
  }

  private static func cosine(_ a: [Float], _ b: [Float]) -> Float {
    var ab: Float = 0, aa: Float = 0, bb: Float = 0
    for i in 0..<min(a.count, b.count) { ab += a[i] * b[i]; aa += a[i] * a[i]; bb += b[i] * b[i] }
    return ab / max(sqrt(aa * bb), 1e-12)
  }

  struct Result {
    let width: Int, height: Int
    let faces: [Face]          // boxes in pixels of the 1024 copy
    let embeddings: [[Float]]
  }

  func analyse(uri: String, reference: Bool) throws -> Result {
    let img = try PhotoLoader.load(uri, maxSide: Self.detSide)
    var faces = try modelQueue.sync { try detect(img) }
    var source = img
    var k = 1.0
    if faces.isEmpty && reference {
      // A tight snip of a face: give the detector some margin around it.
      let pad = Int((Double(max(img.width, img.height)) / 2).rounded())
      let pw = img.width + 2 * pad, ph = img.height + 2 * pad
      var padded = [UInt8](repeating: 128, count: pw * ph * 4)
      for y in 0..<img.height {
        let s = y * img.width * 4, d = ((y + pad) * pw + pad) * 4
        padded.replaceSubrange(d..<(d + img.width * 4), with: img.rgba[s..<(s + img.width * 4)])
      }
      let big = Pixels(width: pw, height: ph, rgba: padded)
      let scale = min(1, Double(Self.detSide) / Double(max(pw, ph)))
      let small = try PhotoLoader.resized(big, scale: scale)
      faces = try modelQueue.sync { try detect(small) }.map { f in
        var g = f
        g.box = f.box.map { $0 / Float(scale) }
        g.marks = f.marks.map { $0 / Float(scale) }
        return g
      }
      source = big
      let embeddings = try embed(source, faces, scale: 1)
      // Boxes are reported relative to the original snip.
      let mapped = faces.map { f -> Face in
        var g = f
        g.box = [f.box[0] - Float(pad), f.box[1] - Float(pad), f.box[2] - Float(pad), f.box[3] - Float(pad)]
        return g
      }
      return Result(width: img.width, height: img.height, faces: mapped, embeddings: embeddings)
    }
    if let smallest = faces.map({ $0.box[2] - $0.box[0] }).min(), smallest < Self.cropFullBelow,
       let size = PhotoLoader.originalSize(uri), max(size.0, size.1) > max(img.width, img.height) {
      // Only as sharp as the smallest face needs: big enough for it to fill a 112px crop.
      let side = min(Self.fullSide, Int((Double(Self.detSide) * Double(Self.cropFullBelow) / Double(max(smallest, 1))).rounded(.up)))
      let full = try PhotoLoader.load(uri, maxSide: side)
      if full.width > img.width {
        source = full
        k = Double(full.width) / Double(img.width)
      }
    }
    let embeddings = try embed(source, faces, scale: k)
    return Result(width: img.width, height: img.height, faces: faces, embeddings: embeddings)
  }

  private func detect(_ img: Pixels) throws -> [Face] {
    let W = Self.detSide, H = Self.detSide
    let input = FaceMath.detectorInput(img, W: W, H: H)
    let out = try detector.run(data(input), shape: [1, 3, NSNumber(value: H), NSNumber(value: W)], outputs: ["loc", "conf", "landmarks"])
    return FaceMath.decode(loc: try floats(out["loc"]), conf: try floats(out["conf"]),
                           landmarks: try floats(out["landmarks"]), W: W, H: H)
  }

  private func embed(_ src: Pixels, _ faces: [Face], scale: Double) throws -> [[Float]] {
    try faces.map { f in
      let crop = FaceMath.alignedCrop(src, marks: f.marks, scale: scale)
      let out = try modelQueue.sync { try recognizer.run(data(crop), shape: [1, 3, 112, 112], outputs: ["emb"]) }
      return FaceMath.normalized(try floats(out["emb"]))
    }
  }

  private func data(_ v: [Float]) -> Data { v.withUnsafeBufferPointer { Data(buffer: $0) } }

  private func floats(_ d: Data?) throws -> [Float] { try Self.floats(d) }

  private static func floats(_ d: Data?) throws -> [Float] {
    guard let d = d else { throw PhotoLoaderError.unreadable("model output") }
    return d.withUnsafeBytes { Array($0.bindMemory(to: Float.self)) }
  }
}
