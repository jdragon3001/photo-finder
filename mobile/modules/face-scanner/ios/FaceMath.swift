import Foundation

// The model maths, kept identical to the Kotlin copy and to tools/reference.py.

struct Pixels {
  let width: Int
  let height: Int
  var rgba: [UInt8]
}

struct Face {
  let score: Float
  var box: [Float]      // x0, y0, x1, y1 in pixels of the image it was found on
  var marks: [Float]    // eyes, nose, mouth corners: x0, y0 ... x4, y4
}

enum FaceMath {
  static let conf: Float = 0.6
  static let nmsIoU: Float = 0.4
  // Where the eyes, nose and mouth corners sit in a standard 112x112 face crop.
  static let template: [Double] = [38.2946, 51.6963, 73.5318, 51.5014, 56.0252, 71.7366, 41.5493, 92.3655, 70.7299, 92.2041]

  private static var priorCache: [Int: [Float]] = [:]
  private static let priorLock = NSLock()

  static func priors(h: Int, w: Int) -> [Float] {
    priorLock.lock(); defer { priorLock.unlock() }
    let key = h * 100_000 + w
    if let p = priorCache[key] { return p }
    var out: [Float] = []
    for (step, sizes) in [(8, [16, 32]), (16, [64, 128]), (32, [256, 512])] {
      let fh = (h + step - 1) / step, fw = (w + step - 1) / step
      for i in 0..<fh { for j in 0..<fw { for s in sizes {
        out.append((Float(j) + 0.5) * Float(step) / Float(w))
        out.append((Float(i) + 0.5) * Float(step) / Float(h))
        out.append(Float(s) / Float(w))
        out.append(Float(s) / Float(h))
      } } }
    }
    priorCache[key] = out
    return out
  }

  /// BGR minus the training means, channels first, padded with black to W x H.
  static func detectorInput(_ img: Pixels, W: Int, H: Int) -> [Float] {
    let n = W * H
    var input = [Float](repeating: 0, count: 3 * n)
    for i in 0..<n { input[i] = -104; input[n + i] = -117; input[2 * n + i] = -123 }
    img.rgba.withUnsafeBufferPointer { px in
      // Never write past the model input, even if a photo arrives larger than asked for.
      for y in 0..<min(img.height, H) {
        for x in 0..<min(img.width, W) {
          let s = (y * img.width + x) * 4, d = y * W + x
          input[d] = Float(px[s + 2]) - 104
          input[n + d] = Float(px[s + 1]) - 117
          input[2 * n + d] = Float(px[s]) - 123
        }
      }
    }
    return input
  }

  static func decode(loc: [Float], conf: [Float], landmarks lm: [Float], W: Int, H: Int) -> [Face] {
    let p = priors(h: H, w: W)
    var found: [Face] = []
    let count = conf.count / 2
    for a in 0..<count {
      let score = conf[a * 2 + 1]
      if score < Self.conf { continue }
      let px = p[a * 4], py = p[a * 4 + 1], pw = p[a * 4 + 2], ph = p[a * 4 + 3]
      let cx = px + loc[a * 4] * 0.1 * pw, cy = py + loc[a * 4 + 1] * 0.1 * ph
      let bw = pw * exp(loc[a * 4 + 2] * 0.2), bh = ph * exp(loc[a * 4 + 3] * 0.2)
      let box = [(cx - bw / 2) * Float(W), (cy - bh / 2) * Float(H), (cx + bw / 2) * Float(W), (cy + bh / 2) * Float(H)]
      var marks: [Float] = []
      for m in 0..<5 {
        marks.append((px + lm[a * 10 + m * 2] * 0.1 * pw) * Float(W))
        marks.append((py + lm[a * 10 + m * 2 + 1] * 0.1 * ph) * Float(H))
      }
      found.append(Face(score: score, box: box, marks: marks))
    }
    found.sort { $0.score > $1.score }
    var kept: [Face] = []
    for f in found where kept.allSatisfy({ iou($0.box, f.box) <= nmsIoU }) { kept.append(f) }
    return kept
  }

  static func iou(_ a: [Float], _ b: [Float]) -> Float {
    let w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    let h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    let inter = w * h
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)
  }

  /// The 112x112 face crop as model input: RGB scaled to [-1, 1], channels first.
  /// Each crop pixel averages k*k bilinear samples, so big faces shrink smoothly.
  static func alignedCrop(_ src: Pixels, marks: [Float], scale k0: Double) -> [Float] {
    var sx = 0.0, sy = 0.0, dx = 0.0, dy = 0.0
    for i in 0..<5 {
      sx += Double(marks[i * 2]) * k0 / 5; sy += Double(marks[i * 2 + 1]) * k0 / 5
      dx += template[i * 2] / 5; dy += template[i * 2 + 1] / 5
    }
    var num1 = 0.0, num2 = 0.0, den = 0.0
    for i in 0..<5 {
      let ax = Double(marks[i * 2]) * k0 - sx, ay = Double(marks[i * 2 + 1]) * k0 - sy
      let bx = template[i * 2] - dx, by = template[i * 2 + 1] - dy
      num1 += ax * bx + ay * by
      num2 += ax * by - ay * bx
      den += ax * ax + ay * ay
    }
    let a = num1 / den, b = num2 / den
    let tx = dx - (a * sx - b * sy), ty = dy - (b * sx + a * sy)
    let s2 = a * a + b * b
    let ia = a / s2, ib = -b / s2
    let k = min(8, max(1, Int(ceil(1 / sqrt(s2)))))
    let w = src.width, h = src.height
    var out = [Float](repeating: 0, count: 3 * 112 * 112)
    src.rgba.withUnsafeBufferPointer { px in
      func sample(_ X: Double, _ Y: Double, _ acc: inout (Double, Double, Double)) {
        let x0 = Int(floor(X)), y0 = Int(floor(Y))
        let fx = X - Double(x0), fy = Y - Double(y0)
        for (xx, yy, wt) in [(x0, y0, (1 - fx) * (1 - fy)), (x0 + 1, y0, fx * (1 - fy)),
                             (x0, y0 + 1, (1 - fx) * fy), (x0 + 1, y0 + 1, fx * fy)] {
          if xx < 0 || yy < 0 || xx >= w || yy >= h { continue }
          let o = (yy * w + xx) * 4
          acc.0 += Double(px[o]) * wt; acc.1 += Double(px[o + 1]) * wt; acc.2 += Double(px[o + 2]) * wt
        }
      }
      let inv = 1 / Double(k * k)
      for oy in 0..<112 {
        for ox in 0..<112 {
          var acc = (0.0, 0.0, 0.0)
          for jy in 0..<k {
            for jx in 0..<k {
              let u = Double(ox) + (Double(jx) + 0.5) / Double(k) - tx
              let v = Double(oy) + (Double(jy) + 0.5) / Double(k) - ty
              sample(ia * u - ib * v - 0.5, ib * u + ia * v - 0.5, &acc)
            }
          }
          let d = oy * 112 + ox
          out[d] = Float((acc.0 * inv - 127.5) / 127.5)
          out[12544 + d] = Float((acc.1 * inv - 127.5) / 127.5)
          out[25088 + d] = Float((acc.2 * inv - 127.5) / 127.5)
        }
      }
    }
    return out
  }

  static func normalized(_ v: [Float]) -> [Float] {
    var s: Float = 0
    for x in v { s += x * x }
    let n = sqrt(s)
    return v.map { $0 / n }
  }
}
